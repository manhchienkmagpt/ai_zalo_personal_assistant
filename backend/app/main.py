import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.voice import session
from app.auth import COOKIE_NAME, AuthManager
from app.config import settings
from app.db.models import Fact, Message, stamp
from app.demo import reset, seed
from app.ingestion.parsers import MAX, check
from app.memory.consolidator import digest
from app.memory.extractor import local_fact
from app.memory.graph_store import snapshot
from app.memory.pii_guard import clean
from app.memory.retriever import retrieve
from app.scheduler import jobs
from app.service import Brain
from app.telegram_bot import bot
from app.voice.stt import transcribe
from app.voice.tts import speak
from app.zalo import bridge
from app.zalo.api import router as zalo_router
from app.zalo.api import setup as setup_zalo

ORIGINS = {
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
}
PUBLIC_API_PATHS = {"/api/health", "/api/auth/status", "/api/auth/login", "/api/auth/logout"}


class LoginPayload(BaseModel):
    password: str = Field(min_length=1, max_length=256)


def _same_origin(conn, origin: str) -> bool:
    host = conn.headers.get("host", "")
    if not host:
        return False
    proto = conn.headers.get("x-forwarded-proto") or conn.url.scheme
    if proto in ("ws", "wss"):
        proto = "https" if proto == "wss" else "http"
    return origin == f"{proto}://{host}"


def create_app(cfg=settings):
    origins = cfg.origins
    hosts = cfg.hosts
    auth = AuthManager(cfg)

    @asynccontextmanager
    async def lifespan(app):
        brain = Brain(cfg)
        app.state.brain = brain
        app.state.cfg = cfg
        app.state.auth = auth
        scheduler = jobs.start(brain)
        setup_zalo(app, cfg, scheduler)
        try:
            brain.bot = await bot.start(brain)
        except Exception as e:
            logging.warning("Telegram offline: %s", type(e).__name__)
        try:
            yield
        finally:
            scheduler.shutdown(wait=False)
            if brain.bot:
                await brain.bot.updater.stop()
                await brain.bot.stop()
                await brain.bot.shutdown()
            tasks = list(brain.tasks)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(title="Tấm", lifespan=lifespan)
    app.state.cfg = cfg
    app.state.auth = auth
    app.include_router(zalo_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_credentials=True,
        allow_headers=["Content-Type", "X-Tam-Session"],
        allow_methods=["*"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            origin
            and origin not in origins
            and not _same_origin(request, origin)
            and not bridge.allowed(request)
        ):
            return Response(status_code=403)
        if (
            auth.enabled
            and request.method != "OPTIONS"
            and request.url.path.startswith("/api/")
            and request.url.path not in PUBLIC_API_PATHS
            and request.url.path not in bridge.PATHS
            and not auth.is_authenticated(request.cookies)
        ):
            return JSONResponse({"detail": "Vui lòng đăng nhập để sử dụng Tấm."}, 401)
        limit = 64 * 1024 * 1024 if request.url.path == "/api/zalo/import" else MAX
        if int(request.headers.get("content-length", "0")) > limit + 65536:
            return Response(status_code=413)
        result = await call_next(request)
        result.headers["Cache-Control"] = "no-store"
        return result

    def brain():
        return app.state.brain

    @app.exception_handler(ValueError)
    async def invalid(req, exc):
        return JSONResponse({"detail": str(exc)[:180]}, 400)

    @app.exception_handler(KeyError)
    async def missing(req, exc):
        return JSONResponse({"detail": "Không tìm thấy."}, 404)

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/auth/status")
    def auth_status(request: Request):
        return {
            "enabled": auth.enabled,
            "authenticated": auth.is_authenticated(request.cookies),
        }

    @app.post("/api/auth/login")
    def auth_login(payload: LoginPayload, request: Request):
        if not auth.enabled:
            return {"ok": True}
        if not auth.verify_password(request, payload.password):
            raise HTTPException(401, "Mật khẩu không đúng.")
        response = JSONResponse({"ok": True})
        response.set_cookie(value=auth.issue_token(), **auth.cookie_kwargs(request))
        return response

    @app.post("/api/auth/logout")
    def auth_logout(request: Request):
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    @app.get("/api/status")
    def status():
        return brain().status()

    @app.get("/api/messages")
    def messages():
        store = brain().store
        messages = store.rows("SELECT * FROM messages ORDER BY id DESC LIMIT 40")[::-1]
        sources = store.rows("""SELECT c.message_id,m.* FROM citations c JOIN memories m
            ON m.id=c.memory_id WHERE c.message_id IN (SELECT id FROM messages ORDER BY id DESC LIMIT 40)""")
        for msg in messages:
            msg["citations"] = [r for r in sources if r["message_id"] == msg["id"]]
        return messages

    @app.post("/api/chat")
    async def chat(msg: Message, turn: str = ""):
        async def stream(chunk):
            await brain().hub.emit("chat_delta", turn=turn, text=chunk)

        return await brain().chat(msg.text, delta=stream if turn else None)

    @app.get("/api/memories/timeline")
    def timeline(
        q: str = "",
        kind: str = "",
        status: str = "",
        start: date | None = None,
        end: date | None = None,
    ):
        store = brain().store
        rows = (
            retrieve(store, q, k=500, history=True, reinforce=False)
            if q.strip()
            else store.timeline()
        )
        return [
            r
            for r in rows
            if (not kind or r["memory_type"] == kind)
            and (not status or status == ("superseded" if r["valid_until"] else "active"))
            and (not start or r["occurred_at"] >= stamp(start))
            and (not end or r["occurred_at"] <= stamp(end, end=True))
        ]

    @app.post("/api/memories")
    async def add(fact: Fact):
        result = await asyncio.to_thread(brain().store.save, fact)
        await brain().hub.emit("memory_created", count=1)
        return result

    @app.patch("/api/memories/{mid:int}")
    async def edit(mid: int, msg: Message):
        result = await asyncio.to_thread(brain().store.save, local_fact(msg.text), edit=mid)
        await brain().hub.emit("changed")
        return result

    @app.delete("/api/memories/{mid:int}")
    async def delete(mid: int):
        brain().store.delete(mid)
        await brain().hub.emit("changed")
        return {"id": mid}

    @app.post("/api/memories/consolidate")
    async def consolidate():
        return {"text": await digest(brain().store, brain().client, True)}

    @app.get("/api/graph")
    def graph(as_of: date | datetime | None = None):
        return snapshot(brain().store, as_of)

    @app.get("/api/documents")
    def documents():
        return brain().store.documents()

    @app.post("/api/ingest/file")
    async def upload(file: UploadFile):
        try:
            return await brain().ingest(
                name=file.filename or "", data=check(await file.read(MAX + 1))
            )
        except ValueError:
            raise
        except Exception as e:
            raise HTTPException(400, "Tệp không đọc được hoặc bị hỏng.") from e

    @app.post("/api/ingest/url")
    async def url(msg: Message):
        try:
            async with asyncio.timeout(240):
                return await brain().ingest(url=msg.text)
        except Exception as e:
            raise HTTPException(400, "Không đọc được bài viết. Kiểm tra URL công khai.") from e

    @app.post("/api/demo/{action}")
    async def demo(action: str):
        if action not in ("seed", "reset"):
            raise HTTPException(404)
        result = await asyncio.to_thread(seed if action == "seed" else reset, brain().store)
        await brain().hub.emit("changed")
        return result

    @app.post("/api/voice/tts")
    async def tts(msg: Message):
        try:
            return Response(await speak(clean(msg.text)), media_type="audio/mpeg")
        except Exception as e:
            raise HTTPException(503, "Edge TTS chưa khả dụng.") from e

    @app.post("/api/voice/stt")
    async def stt(file: UploadFile):
        return {"text": await asyncio.to_thread(transcribe, check(await file.read(MAX + 1)))}

    @app.websocket("/ws/events")
    async def events(ws: WebSocket):
        origin = ws.headers.get("origin")
        if origin and origin not in origins and not _same_origin(ws, origin):
            return await ws.close(code=1008)
        if auth.enabled and not auth.is_authenticated(ws.cookies):
            return await ws.close(code=4401)
        await ws.accept()
        brain().hub.clients.add(ws)
        try:
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            brain().hub.clients.discard(ws)

    @app.websocket("/ws/voice")
    async def voice(ws: WebSocket):
        origin = ws.headers.get("origin")
        if origin and origin not in origins and not _same_origin(ws, origin):
            return await ws.close(code=1008)
        if auth.enabled and not auth.is_authenticated(ws.cookies):
            return await ws.close(code=4401)
        await session(ws, brain())

    return app


app = create_app()

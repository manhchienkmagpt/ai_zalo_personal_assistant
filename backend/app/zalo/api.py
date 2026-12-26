import csv
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import bridge, graph
from .importer import LIMIT, sync, upload
from .qa import PrivateClient, ask, ask_stream
from .store import Vault


def schedule_sync(scheduler, store, seconds: int):
    if scheduler is None:
        return
    if scheduler.get_job("zalo_sync"):
        scheduler.remove_job("zalo_sync")
    if seconds:
        scheduler.add_job(
            sync,
            "interval",
            id="zalo_sync",
            seconds=seconds,
            args=[store],
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )


def setup(app, cfg, scheduler):
    app.state.zalo = None
    app.state.zalo_scheduler = scheduler
    try:
        store = Vault(cfg)
    except OSError, RuntimeError:
        return
    app.state.zalo = store
    app.state.zalo_client = PrivateClient(cfg) if cfg.zalo_ai and cfg.agy_enabled else None
    scheduler.add_job(
        store.status, "interval", id="zalo_trim", minutes=15, max_instances=1, replace_existing=True
    )
    schedule_sync(scheduler, store, store.get_sync_seconds())


def access(req: Request):
    cfg = getattr(req.app.state, "cfg", None)
    auth_enabled = bool(cfg and cfg.auth_enabled)
    remote_ok = bool(cfg and (cfg.allow_remote_zalo or cfg.auth_enabled))
    if not remote_ok and (
        not req.client or req.client.host not in ("127.0.0.1", "::1", "testclient")
    ):
        raise HTTPException(403)
    store = req.app.state.zalo
    if store is None:
        raise HTTPException(503, "Không mở được kho Zalo. Kiểm tra khóa mã hóa hoặc quyền truy cập.")
    if auth_enabled:
        return store, store.digest("owner", "authenticated-user")
    session = req.headers.get("x-tam-session", "")
    if not re.fullmatch(r"[a-f0-9]{64}", session):
        raise HTTPException(403)
    owner = store.digest("session", session)
    if not store.owns_browser(owner):
        raise HTTPException(
            403, "Kho đã ghép với trình duyệt khác. Hãy dùng lại hồ sơ và địa chỉ mở Tấm ban đầu."
        )
    return store, owner


router = APIRouter(prefix="/api/zalo")
Session = Annotated[tuple, Depends(access)]


@router.get("/status")
def status(ctx: Session):
    return {**ctx[0].status(), "extension_path": str(bridge.EXTENSION)}


@router.get("/graph")
def knowledge_graph(ctx: Session, as_of: date | datetime | None = None):
    return graph.snapshot(ctx[0], as_of)


@router.post("/bridge/code")
def begin_pair(ctx: Session):
    return bridge.begin(ctx[0])


@router.post("/bridge/revoke")
def revoke(ctx: Session):
    return bridge.disconnect(ctx[0])


router.add_api_route("/bridge/check", bridge.check, methods=["POST"])
router.add_api_route("/bridge/pair", bridge.pair, methods=["POST"])
router.add_api_route("/bridge/quick-pair", bridge.quick_pair, methods=["POST"])
router.add_api_route("/bridge/push", bridge.push, methods=["POST"])


@router.post("/sync")
def scan(ctx: Session):
    return sync(ctx[0])


class FilesDir(BaseModel):
    path: str = Field(default="", max_length=512)


@router.post("/files-dir")
def set_files_dir(body: FilesDir, ctx: Session):
    saved = ctx[0].set_files_dir(body.path)
    report = sync(ctx[0]) if saved else {}
    return {"files_dir": saved, "report": report}


class SyncInterval(BaseModel):
    seconds: int = Field(ge=0, le=604800)


@router.post("/sync-interval")
def set_sync_interval(body: SyncInterval, req: Request, ctx: Session):
    saved = ctx[0].set_sync_seconds(body.seconds)
    schedule_sync(getattr(req.app.state, "zalo_scheduler", None), ctx[0], saved)
    return {"interval": saved}


@router.post("/import")
def manual(file: UploadFile, ctx: Session):
    try:
        return upload(ctx[0], file.file.read(LIMIT + 1), Path(file.filename or "").suffix.lower())
    except csv.Error, ValueError, RecursionError, OSError, IndexError:
        raise HTTPException(
            400, "Bản xuất chưa đọc được. Kiểm tra định dạng, mã tin, mã hội thoại và ngày gửi."
        ) from None


@router.get("/threads")
def threads(ctx: Session):
    return ctx[0].threads(ctx[1])


@router.post("/threads")
def start(ctx: Session):
    return {"id": ctx[0].create(ctx[1])}


class ThreadTitle(BaseModel):
    title: str = Field(default="", max_length=120)


@router.patch("/threads/{tid}")
def rename_thread(tid: str, body: ThreadTitle, ctx: Session):
    saved = ctx[0].rename(ctx[1], tid, body.title)
    return {"id": tid, "title": saved}


@router.delete("/threads/{tid}")
def delete_thread(tid: str, ctx: Session):
    ctx[0].delete_thread(ctx[1], tid)
    return {"id": tid, "deleted": True}


@router.get("/threads/{tid}")
def history(tid: str, ctx: Session):
    return ctx[0].log(ctx[1], tid)


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=3000)


@router.post("/threads/{tid}")
async def chat(tid: str, question: Question, req: Request, ctx: Session):
    if not question.text.strip():
        raise HTTPException(400, "Câu hỏi đang trống.")
    return await ask(ctx[0], req.app.state.zalo_client, ctx[1], tid, question.text)


@router.post("/threads/{tid}/stream")
async def chat_stream(tid: str, question: Question, req: Request, ctx: Session):
    if not question.text.strip():
        raise HTTPException(400, "Câu hỏi đang trống.")

    async def events():
        async for ev in ask_stream(
            ctx[0], req.app.state.zalo_client, ctx[1], tid, question.text
        ):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

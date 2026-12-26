import csv
import re
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from . import bridge, graph
from .importer import LIMIT, sync, upload
from .qa import PrivateClient, ask
from .store import Vault


def setup(app, cfg, scheduler):
    app.state.zalo = None
    try:
        store = Vault(cfg)
    except OSError, RuntimeError:
        return
    app.state.zalo = store
    app.state.zalo_client = PrivateClient(cfg) if cfg.zalo_ai and cfg.agy_enabled else None
    if cfg.zalo_sync_seconds:
        scheduler.add_job(
            sync,
            "interval",
            seconds=cfg.zalo_sync_seconds,
            args=[store],
            max_instances=1,
            coalesce=True,
            next_run_time=store.clock(),
        )
    else:
        scheduler.add_job(store.status, "interval", minutes=5, max_instances=1)


def access(req: Request):
    if not req.client or req.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403)
    session = req.headers.get("x-tam-session", "")
    if not re.fullmatch(r"[a-f0-9]{64}", session):
        raise HTTPException(403)
    store = req.app.state.zalo
    if store is None:
        raise HTTPException(503, "Cần mở kho bằng tài khoản Windows đã tạo dữ liệu.")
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

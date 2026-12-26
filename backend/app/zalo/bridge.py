"""One paired browser extension may append displayed messages, never read the vault."""

import hmac
import json
import re
import secrets
from datetime import timedelta
from pathlib import Path

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.db.models import stamp

from .importer import ingest

PATHS = {
    "/api/zalo/bridge/pair",
    "/api/zalo/bridge/quick-pair",
    "/api/zalo/bridge/push",
    "/api/zalo/bridge/check",
}
EXTENSION = Path(__file__).resolve().parents[3] / "zalo-extension"


def allowed(req: Request):
    return (
        req.method == "POST"
        and req.url.path in PATHS
        and re.fullmatch(r"chrome-extension://[a-p]{32}", req.headers.get("origin", ""))
    )


def begin(store):
    code = secrets.token_urlsafe(18)
    expires = stamp(store.clock() + timedelta(minutes=5))
    with store.sync_lock, store.db(True) as db:
        db.execute(
            "INSERT OR REPLACE INTO bridge(id,challenge,expires) VALUES(1,?,?)",
            (store.digest("pair", code), expires),
        )
    return {"code": code, "expires": expires}


def disconnect(store):
    with store.sync_lock, store.db(True) as db:
        db.execute("DELETE FROM bridge")
    return {"paired": False}


def extension(req: Request):
    cfg = getattr(req.app.state, "cfg", None)
    remote_ok = bool(cfg and (cfg.allow_remote_zalo or cfg.auth_enabled))
    if not remote_ok and (
        not req.client or req.client.host not in ("127.0.0.1", "::1", "testclient")
    ):
        raise HTTPException(403)
    origin = req.headers.get("origin")
    ident = req.headers.get("x-tam-extension", "")
    if not re.fullmatch("[a-p]{32}", ident) or (origin and origin != "chrome-extension://" + ident):
        raise HTTPException(403)
    store = req.app.state.zalo
    if store is None:
        raise HTTPException(503)
    return store, ident


def quick_pair(req: Request):
    """One-click pairing for the local browser extension on loopback (127.0.0.1 / ::1)."""
    if not req.client or req.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Ghép nối nhanh chỉ hỗ trợ trực tiếp trên máy cục bộ.")
    store, ident = extension(req)
    with store.sync_lock, store.db(True) as db:
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT OR REPLACE INTO bridge(id,challenge,expires,credential) VALUES(1,NULL,NULL,?)",
            (store.digest("push", ident, token),),
        )
    return {"token": token}


def pair(req: Request):
    store, ident = extension(req)
    with store.sync_lock, store.db(True) as db:
        row = db.execute("SELECT * FROM bridge WHERE id=1").fetchone()
        code = req.headers.get("x-tam-code", "")
        if (
            not row
            or not row["challenge"]
            or row["expires"] <= stamp(store.clock())
            or not hmac.compare_digest(store.digest("pair", code), row["challenge"])
        ):
            raise HTTPException(403)
        token = secrets.token_urlsafe(32)
        db.execute(
            "UPDATE bridge SET challenge=NULL,expires=NULL,credential=? WHERE id=1",
            (store.digest("push", ident, token),),
        )
    return {"token": token}


class Displayed(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    conversation_id: str = Field(min_length=1, max_length=256)
    conversation: str = Field(max_length=256)
    id: str = Field(min_length=1, max_length=256)
    sender: str = Field(default="", max_length=256)
    sender_id: str = Field(default="", max_length=256)
    text: str = Field(default="", max_length=16000)
    sent_at: str = Field(default="", max_length=48)
    recalled: bool = False
    edited: bool = False


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: list[Displayed] = Field(min_length=1, max_length=40)


def authorize(req, store, ident):
    token = req.headers.get("x-tam-token", "")
    with store.db() as db:
        row = db.execute("SELECT credential FROM bridge WHERE id=1").fetchone()
        if (
            not row
            or not row[0]
            or not hmac.compare_digest(store.digest("push", ident, token), row[0])
        ):
            raise HTTPException(403)


def check(req: Request):
    store, ident = extension(req)
    authorize(req, store, ident)
    return {"enabled": True}


def push(req: Request, batch: Batch):
    store, ident = extension(req)
    with store.sync_lock:
        authorize(req, store, ident)
        observed = stamp(store.clock())
        messages = []
        for msg in batch.messages:
            if not msg.text and not msg.recalled:
                raise HTTPException(400)
            item = msg.model_dump(exclude={"edited"})
            # DOM ids can differ from export ids. A web edit cannot replace a file import.
            item["conversation_id"] = "web:" + msg.conversation_id
            if msg.sender_id:
                item["sender_id"] = "web:" + msg.sender_id
            if msg.edited or msg.recalled:
                item["updated_at"] = observed
            messages.append(item)
        raw = json.dumps({"exported_at": observed, "messages": messages}).encode()
        try:
            stats = ingest(store, raw, ".json", source="web")
        except ValueError:
            raise HTTPException(400) from None
        return dict(stats)

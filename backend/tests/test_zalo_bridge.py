import os
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.db.models import now, stamp
from app.main import create_app

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Requires Windows user DPAPI")
BASE = "/api/zalo/bridge/"
OWNER = {"X-Tam-Session": "1" * 64}
EXT_ID = "b" * 32
EXT = {"origin": "chrome-extension://" + EXT_ID, "x-tam-extension": EXT_ID}


def test_pairing_scope_and_expiry(cfg):
    cfg.zalo_sync_seconds = 0
    with TestClient(create_app(cfg)) as client:
        vault = client.app.state.zalo
        t = now()
        vault.clock = lambda: t

        def issue():
            code = client.post(BASE + "code", headers=OWNER).json()["code"]
            assert code.encode() not in vault.path.read_bytes()
            return {**EXT, "x-tam-code": code}

        headers = issue()
        assert (
            client.post(
                BASE + "pair", headers={**headers, "origin": "https://chat.zalo.me"}
            ).status_code
            == 403
        )
        vault.clock = lambda: t + timedelta(minutes=6)
        assert client.post(BASE + "pair", headers=headers).status_code == 403
        headers = issue()
        token = client.post(BASE + "pair", headers=headers).json()["token"]
        assert client.post(BASE + "pair", headers=headers).status_code == 403
        auth = {**EXT, "x-tam-token": token}
        assert client.get("/api/zalo/status", headers={**auth, **OWNER}).status_code == 403
        assert client.post(BASE + "code", headers=auth).status_code == 403
        assert client.post(BASE + "revoke", headers=auth).status_code == 403
        record = {
            "conversation_id": "room",
            "conversation": "Lớp",
            "id": "one",
            "sent_at": stamp(t),
            "text": "Buổi chiều",
        }

        def send(head=auth, **kwargs):
            return client.post(
                BASE + "push", headers=head, json={"messages": [{**record, **kwargs}]}
            )

        assert send({**auth, "x-tam-token": "other"}).status_code == 403
        assert send({**auth, "x-tam-extension": "a" * 32}).status_code == 403
        assert send(attachments=["private.txt"]).status_code == 422
        assert send(sent_at="").json()["undated"] == 1
        assert send(sent_at=stamp(t - timedelta(days=100))).json()["outside"] == 1
        assert send().json()["added"] == 1
        assert send().json()["unchanged"] == 1
        assert send(edited=True, text="Buổi sáng").json()["updated"] == 1
        vault.clock = lambda: t + timedelta(minutes=7)
        assert send(edited=True, text="Buổi sáng").json()["unchanged"] == 1
        assert send(recalled=True, text="", sent_at="").json()["recalled"] == 1
        assert send().json()["unchanged"] == 1
        assert vault.status()["count"] == 0
        assert token.encode() not in vault.path.read_bytes()
        client.post(BASE + "revoke", headers=OWNER)
        assert send().status_code == 403


def test_quick_pair_on_loopback(cfg):
    cfg.zalo_sync_seconds = 0
    with TestClient(create_app(cfg)) as client:
        assert (
            client.post(
                BASE + "quick-pair", headers={**EXT, "origin": "https://chat.zalo.me"}
            ).status_code
            == 403
        )
        token = client.post(BASE + "quick-pair", headers=EXT).json()["token"]
        auth = {**EXT, "x-tam-token": token}
        assert client.post(BASE + "check", headers=auth).json() == {"enabled": True}

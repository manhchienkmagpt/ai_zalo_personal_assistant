import os

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from starlette.websockets import WebSocketDisconnect

from app.main import create_app


def test_health_and_auth_disabled_by_default(cfg):
    with TestClient(create_app(cfg)) as client:
        assert client.get("/api/health").json() == {"ok": True}
        assert client.get("/api/auth/status").json() == {
            "enabled": False,
            "authenticated": True,
        }


def test_single_user_password_auth_flow(cfg):
    cfg.app_password = SecretStr("secret-tam-2026")
    cfg.allowed_hosts = "*"
    with TestClient(create_app(cfg)) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/auth/status").json() == {
            "enabled": True,
            "authenticated": False,
        }
        assert client.get("/api/status").status_code == 401
        assert client.post("/api/chat", json={"text": "Chào Tấm"}).status_code == 401

        with pytest.raises(WebSocketDisconnect) as exc_info, client.websocket_connect("/ws/events"):
            pass
        assert exc_info.value.code == 4401

        bad = client.post("/api/auth/login", json={"password": "wrong"})
        assert bad.status_code == 401

        ok = client.post("/api/auth/login", json={"password": "secret-tam-2026"})
        assert ok.status_code == 200
        assert "tam_auth=" in ok.headers.get("set-cookie", "")
        assert client.get("/api/auth/status").json() == {
            "enabled": True,
            "authenticated": True,
        }
        assert client.get("/api/status").status_code == 200

        with client.websocket_connect("/ws/events") as ws:
            assert client.post("/api/memories", json={"content": "Họp 9h"}).status_code == 200
            assert ws.receive_json()["event"] == "memory_created"

        if os.name == "nt":
            # Authenticated single-user mode allows Zalo access without browser-lock header.
            assert client.get("/api/zalo/status").status_code == 200

        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/status").status_code == 401


def test_same_origin_and_custom_origin_checks(cfg):
    cfg.allowed_hosts = "tam.example.com"
    cfg.allowed_origins = "https://panel.example.com"
    with TestClient(create_app(cfg)) as client:
        assert (
            client.get(
                "/api/health",
                headers={
                    "host": "tam.example.com",
                    "x-forwarded-proto": "https",
                    "origin": "https://tam.example.com",
                },
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/health",
                headers={
                    "host": "tam.example.com",
                    "origin": "https://panel.example.com",
                },
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/health",
                headers={
                    "host": "tam.example.com",
                    "origin": "https://evil.example.com",
                },
            ).status_code
            == 403
        )

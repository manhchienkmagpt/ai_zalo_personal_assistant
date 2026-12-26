from fastapi.testclient import TestClient
from app.main import create_app
from app.api import voice
from unittest.mock import AsyncMock


def test_web(cfg):
    with TestClient(create_app(cfg)) as client:
        assert (
            client.post("/api/demo/seed", headers={"origin": "https://invalid.example"}).status_code
            == 403
        )
        with client.websocket_connect("/ws/events") as ws:
            assert client.post("/api/demo/seed").json()["count"] == 38
            assert ws.receive_json()["event"] == "changed"
            first = client.get("/api/status").json()["earliest"][:10]
            assert len(client.get("/api/graph", params={"as_of": first}).json()["nodes"]) < len(
                client.get("/api/graph").json()["nodes"]
            )
            assert (
                client.post(
                    "/api/ingest/file", files={"file": ("test.md", "ghi chú".encode())}
                ).json()["count"]
                == 1
            )
            assert ws.receive_json()["event"] == "memory_created"
            client.post("/api/demo/reset")
            assert len(client.get("/api/memories/timeline").json()) == 1
            mid = client.post("/api/memories", json={"content": "Lịch học"}).json()["id"]
            assert (
                client.patch(f"/api/memories/{mid}", json={"text": "Lịch tập"}).json()["content"]
                == "Lịch tập"
            )
            assert client.delete(f"/api/memories/{mid}").status_code == 200
            assert client.delete(f"/api/memories/{mid}").status_code == 404
            assert client.post("/api/memories/consolidate").json()["text"]


def test_voice(cfg, monkeypatch):
    monkeypatch.setattr(voice, "speak", AsyncMock(return_value=b"mp3"))
    with TestClient(create_app(cfg)) as client, client.websocket_connect("/ws/voice") as ws:
        ws.send_json({"event": "transcript", "text": "Lịch hẹn?", "turn": 2})
        events = []
        while "done" not in events:
            events.append(ws.receive_json()["event"])
        assert {"sentence", "audio", "reply"} <= set(events)
        ws.send_json({"event": "interrupt"})
        assert ws.receive_json()["event"] == "interrupted"


def test_chat_redact(cfg):
    with TestClient(create_app(cfg)) as client:
        assert client.post("/api/chat", json={"text": "OTP 123456"}).json()["redacted"]
        assert "123456" not in client.get("/api/messages").text

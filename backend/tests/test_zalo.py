import json
import os
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.db.models import ZONE, stamp
from app.main import create_app
from app.zalo.importer import ingest, sync
from app.zalo.privacy import outbound, redact
from app.zalo.qa import Answer, PrivateClient, ask, commit, prepare
from app.zalo.store import Vault, cutoff

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Requires Windows user DPAPI")
DATE = datetime(2026, 5, 31, 11, tzinfo=ZONE)


@pytest.fixture
def vault(cfg):
    return Vault(cfg, lambda: DATE)


def item(**fields):
    return {
        "conversation_id": "c",
        "conversation": "Nhóm đồ án",
        "sender": "Nguyễn Văn Minh",
        "sender_id": "u",
        "id": "i",
        "sent_at": stamp(DATE - timedelta(days=3)),
        "text": "Hạn nộp đồ án trước 17h thứ Sáu.",
        **fields,
    }


def export(*rows):
    return json.dumps(list(rows), ensure_ascii=False).encode()


def test_calendar_and_missing_date(vault):
    assert cutoff(DATE).startswith("2026-02-28T11:00")
    r = ingest(
        vault,
        export(item(sent_at=""), item(id="o", sent_at=cutoff(DATE)), item(id="a"), item(id="b")),
        ".json",
    )
    assert (r["added"], r["outside"], r["undated"]) == (2, 1, 1)
    assert ingest(vault, export(item(id="b")), ".json")["unchanged"] == 1
    assert vault.status()["count"] == 2
    assert b"Minh" not in vault.path.read_bytes()
    vault.clock = lambda: DATE + timedelta(days=100)
    assert vault.status()["count"] == 0
    with vault.db() as db:
        for t in ["people", "terms", "evidence"]:
            assert not db.execute("SELECT * FROM " + t).fetchall()


async def test_monitor_and_file_safety(vault):
    base = vault.inbox
    folder = base / "attachments"
    folder.mkdir()
    (base / "private.txt").write_text("outside")
    src = base / "one.json"
    src.write_bytes(export(item(attachments=["report.txt", "../private.txt"])))
    result = sync(vault)
    assert result["missing"] == 2
    (folder / "report.txt").write_text("Quy trình ghi danh mẫu", encoding="utf8")
    assert sync(vault)["updated"] == 1
    assert vault.status()["files"] == 1
    tid = vault.create("a")
    assert (await ask(vault, None, "a", tid, "ghi danh"))["sources"][0]["file"] == "report.txt"
    assert not (await ask(vault, None, "a", tid, "outside"))["sources"]
    assert (folder / "report.txt").exists()


def test_skip_snapshot_retry_and_edit(vault):
    src = vault.inbox / "one.json"
    src.write_bytes(export(item()))
    assert sync(vault)["added"] == 1
    assert sync(vault) == {"skipped_inputs": 1}
    src.write_text("{")
    assert sync(vault)["failed_inputs"] == 1
    before = prepare(vault, "a", vault.create("a"), "Hạn nộp")
    tid = vault.create("a")
    src.write_bytes(export(item(text="Hạn nộp đồ án thứ Hai", updated_at=stamp(DATE))))
    assert sync(vault)["updated"] == 1
    assert "thay đổi" in commit(vault, "a", tid, before)["answer"]
    assert "thứ Hai" in prepare(vault, "a", tid, "Hạn nộp")["sources"][0]["text"]
    src.write_bytes(export(item(recalled=True)))
    assert sync(vault)["recalled"] == 1
    assert not vault.status()["count"]
    assert not ingest(vault, export(item()), ".json")["added"]


async def test_alias_and_disclosure(vault):
    tid = vault.create("a")
    row = item(text="Minh đã chuyển 5 triệu học phí. Liên hệ 0912345678. OTP 883100")
    ingest(vault, export(row), ".json")
    model = AsyncMock()
    model.generate_structured.return_value = Answer(answer="Đã chuyển học phí.", citations=[1])
    reply = await ask(vault, model, "a", tid, "Minh đã chuyển học phí chưa?")
    prompt = model.generate_structured.await_args.args[0]
    for token in ("Minh", "0912345678", "883100", "5 triệu"):
        assert token not in prompt and token not in str(reply["sources"])
    assert "PERSON_" in prompt and "học phí" in prompt
    assert (await ask(vault, model, "a", tid, "Minh đã chuyển bao nhiêu?"))["private"] == "5 triệu"
    assert (await ask(vault, model, "a", tid, "SĐT của Minh?"))["private"] == "0912345678"
    assert not (await ask(vault, model, "a", tid, "OTP của Minh?"))["private"]
    assert model.generate_structured.await_count == 1
    history = str(vault.log("a", tid))
    assert not any(x in history for x in ["5 triệu", "0912345678", "883100"])
    with pytest.raises(KeyError):
        vault.log("other", tid)
    ingest(vault, export(item(recalled=True)), ".json")
    assert not vault.log("a", tid)[0]["sources"]


async def test_names_and_followup(vault):
    ingest(
        vault,
        export(
            item(),
            item(
                id="i2",
                conversation_id="c2",
                conversation="Lớp Anh",
                sender_id="b",
                sender="Lê Minh",
                text="Nộp bài tiếng Anh.",
            ),
        ),
        ".json",
    )
    tid = vault.create("a")
    assert "nhóm nào" in (await ask(vault, None, "a", tid, "Minh gửi gì?"))["answer"]
    assert len((await ask(vault, None, "a", tid, "Minh trong nhóm đồ án gửi gì?"))["sources"]) == 1
    assert "nhóm nào" in (await ask(vault, None, "a", vault.create("a"), "Minh gửi gì?"))["answer"]


async def test_history_rolling(vault):
    t = vault.create("a")
    await ask(vault, None, "a", t, "xin chào")
    vault.clock = lambda: DATE + timedelta(days=65)
    await ask(vault, None, "a", t, "cảm ơn")
    vault.clock = lambda: DATE + timedelta(days=100)
    assert len(vault.log("a", t)) == 1
    vault.clock = lambda: DATE + timedelta(days=170)
    assert not vault.threads("a")


def test_private_api(cfg):
    cfg.zalo_sync_seconds = 0
    a = {"X-Tam-Session": "a" * 64}
    b = {"X-Tam-Session": "b" * 64}
    with TestClient(create_app(cfg)) as c:
        base = "/api/zalo/"
        assert c.get(base + "status").status_code == 403
        assert (
            c.get(base + "status", headers={**a, "origin": "https://example.invalid"}).status_code
            == 403
        )
        res = c.post(
            base + "import", headers=a, files={"file": ("test.json", export(item(sent_at=stamp())))}
        )
        assert res.json()["added"] == 1
        tid = c.post(base + "threads", headers=a).json()["id"]
        url = base + "threads/" + tid
        r = c.post(url, headers=a, json={"text": "Hạn nộp đồ án?"}).json()
        assert "17h" in r["answer"] and r["sources"]
        assert c.get(url, headers=b).status_code == 403
        assert c.get(base + "threads", headers=b).status_code == 403
        assert c.post(base + "threads", json={}, headers=b).status_code == 403
        assert c.get("/api/messages").json() == []
        assert c.get("/api/graph").status_code == 200


def test_private_command_and_filter(cfg):
    cmd = PrivateClient(cfg).command(25)
    assert "read_file(*)" in cmd[-1] and "mcp(*)" in cmd[-1]
    masked = outbound(redact("Hạn nộp báo cáo 17h thứ Sáu. Email abc@uni.edu.vn, số 0987654321."))
    assert "17h" in masked and "0987654321" not in masked and "uni" not in masked

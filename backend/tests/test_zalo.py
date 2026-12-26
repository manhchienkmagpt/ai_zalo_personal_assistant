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
    vault.cfg.zalo_mask_names = True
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
    assert "[ẨN]" not in masked and "báo cáo" in masked


async def test_overview_and_acronym_group_qa(vault):
    ingest(
        vault,
        export(
            item(
                id="m1",
                conversation_id="g1",
                conversation="TUPMDD team 3",
                sender="Trần Lan",
                sender_id="u1",
                text="Tuần sau nhóm mình báo cáo slide tối ưu phần mềm di động tối thứ Năm nhé.",
            ),
            item(
                id="m2",
                conversation_id="g2",
                conversation="CT7 Công nghệ thông tin KMA",
                sender="Lê Hùng",
                sender_id="u2",
                text="Thông báo đăng ký thực tập tốt nghiệp trước 20/06/2026.",
            ),
        ),
        ".json",
    )
    tid = vault.create("a")
    greet = await ask(vault, None, "a", tid, "hello cậu")
    assert "2 tin nhắn" in greet["answer"] and "2 hội thoại" in greet["answer"]

    model = AsyncMock()
    model.generate_structured.return_value = Answer(
        answer="Cậu đang có nhóm TUPMDD team 3 và CT7 Công nghệ thông tin KMA.",
        citations=[1, 2],
    )
    overview = await ask(vault, model, "a", tid, "Tớ đang tham gia các nhóm học tập nào vậy?")
    sent_payload = json.loads(model.generate_structured.await_args.args[0])
    assert any(g["group"] == "TUPMDD team 3" for g in sent_payload["groups"])
    assert any(g["group"] == "CT7 Công nghệ thông tin KMA" for g in sent_payload["groups"])
    assert "TUPMDD team 3" in overview["answer"]

    model.generate_structured.reset_mock()
    model.generate_structured.return_value = Answer(
        answer="Trong nhóm TUPMDD team 3, tuần sau báo cáo slide vào tối thứ Năm.",
        citations=[1],
    )
    reply = await ask(
        vault,
        model,
        "a",
        tid,
        "Thì trong nhóm tối ưu phần mềm di động ấy, sắp tới bọn tớ phải báo cáo mà đúng không?",
    )
    sent_payload = json.loads(model.generate_structured.await_args.args[0])
    assert sent_payload["evidence"][0]["group"] == "TUPMDD team 3"
    assert sent_payload["evidence"][0]["sender"] == "Trần Lan"
    assert "slide" in sent_payload["evidence"][0]["text"]
    assert "[ẨN]" not in sent_payload["evidence"][0]["text"]
    assert "[TÊN]" not in sent_payload["evidence"][0]["text"]
    assert "TUPMDD team 3" in reply["answer"]


async def test_conversational_followup_preserves_context(vault):
    ingest(
        vault,
        export(
            item(
                id="f1",
                conversation_id="g_team3",
                conversation="TUPMDD team 3",
                sender="Chiến",
                sender_id="u0",
                text="Phân công: Phạm Tú làm Word 30 trang, Phan Trọng Hoàn làm Slide, Huy Hoàng làm Demo.",
            ),
            item(
                id="f2",
                conversation_id="g_ct7",
                conversation="CT7 Công nghệ thông tin KMA",
                sender="Thầy Thuận",
                sender_id="u9",
                text="Thầy phân công thầy Tiến phụ trách thực tập tốt nghiệp.",
            ),
        ),
        ".json",
    )
    tid = vault.create("a")
    model = AsyncMock()
    model.generate_structured.return_value = Answer(
        answer="Trong TUPMDD team 3: Phạm Tú làm Word, Hoàn làm Slide, Hoàng làm Demo.",
        citations=[1],
    )
    await ask(vault, model, "a", tid, "check nhóm TUPMDD team 3 xem phân công công việc như nào?")

    model.generate_structured.reset_mock()
    model.generate_structured.return_value = Answer(
        answer="Cách phân công trên khá hợp lý, nhưng nên cho Tú và Hoàn rà soát chung phần nội dung.",
        citations=[1],
    )
    followup = await ask(vault, model, "a", tid, "Cậu thấy tớ phân công như trên là hợp lí chưa?")
    sent_payload = json.loads(model.generate_structured.await_args.args[0])
    assert len(sent_payload["history"]) == 1
    assert "Phạm Tú làm Word" in sent_payload["history"][0]["answer"]
    assert sent_payload["evidence"][0]["group"] == "TUPMDD team 3"
    assert "hợp lý" in followup["answer"]


async def test_ask_stream_emits_deltas_and_hides_citation_marker(vault):
    from app.zalo.qa import ask_stream

    ingest(
        vault,
        export(
            item(
                id="s1",
                conversation_id="g_stream",
                conversation="TUPMDD team 3",
                sender="Chiến",
                sender_id="u0",
                text="Tối nay 20h họp online chốt 10 phương pháp tối ưu.",
            )
        ),
        ".json",
    )
    tid = vault.create("a")

    class FakeStreamClient:
        async def generate_text(self, prompt, system_prompt="", timeout=90, on_delta=None):
            chunks = ["Tối nay **20h** ", "nhóm họp online ", "chốt bài.\n[[CITATIONS:1]]"]
            for c in chunks:
                if on_delta:
                    await on_delta(c)
            return "".join(chunks)

    events = [
        ev async for ev in ask_stream(vault, FakeStreamClient(), "a", tid, "Tối nay mấy giờ họp?")
    ]
    deltas = "".join(ev["text"] for ev in events if ev["event"] == "delta")
    done = next(ev["turn"] for ev in events if ev["event"] == "done")
    assert "20h" in deltas and "[[CITATIONS" not in deltas
    assert "[[CITATIONS" not in done["answer"]
    assert len(done["sources"]) == 1


def test_rename_and_delete_thread(cfg):
    cfg.zalo_sync_seconds = 0
    owner = {"X-Tam-Session": "c" * 64}
    with TestClient(create_app(cfg)) as c:
        tid = c.post("/api/zalo/threads", headers=owner).json()["id"]
        assert c.patch(
            f"/api/zalo/threads/{tid}", headers=owner, json={"title": "Nhóm TUPMDD"}
        ).json() == {"id": tid, "title": "Nhóm TUPMDD"}
        listed = c.get("/api/zalo/threads", headers=owner).json()
        assert listed[0]["title"] == "Nhóm TUPMDD"
        assert c.delete(f"/api/zalo/threads/{tid}", headers=owner).json() == {
            "id": tid,
            "deleted": True,
        }
        assert c.get("/api/zalo/threads", headers=owner).json() == []
        assert c.delete(f"/api/zalo/threads/{tid}", headers=owner).status_code == 404

import pytest
from io import BytesIO
from app.demo import pdf
from app.ingestion.parsers import parse, chunks
from app.ingestion.web import article
from app.memory.pii_guard import clean
from app.service import Brain


@pytest.mark.parametrize(
    "name,data,expect",
    [
        ("a.md", b"---\ndate: 2025-09-01\n---\nABC", "ABC"),
        ("a.txt", "Tấm".encode(), "Tấm"),
        ("a.pdf", pdf(), "AI Personal Memory"),
        ("a.csv", b"x,y\n1,2", "1 | 2"),
        ("a.json", b'{"messages":[{"from":"An","text":"Hey"}]}', "An: Hey"),
    ],
)
def test_files(name, data, expect):
    text, at = parse(name, data)
    assert expect in text
    if name.endswith(".md"):
        assert at.month == 9


def test_office():
    from openpyxl import Workbook
    from docx import Document

    for suffix, obj in [("xlsx", Workbook()), ("docx", Document())]:
        if suffix == "xlsx":
            obj.active.append(["nội dung"])
        else:
            obj.add_paragraph("nội dung")
        out = BytesIO()
        obj.save(out)
        assert "nội dung" in parse("a." + suffix, out.getvalue())[0]


def test_blocks():
    for v in ["mật khẩu: admin123", "otp 123456", "4111 1111 1111 1111", "sk-123456789012"]:
        assert clean(v) == "[đã che]"
    for url in ["file:///test", "http://127.0.0.1", "http://[::1]"]:
        with pytest.raises(ValueError):
            article(url)
    pieces = list(chunks("a" * 7800))
    assert len(pieces) == 3 and pieces[0][-180:] == pieces[1][:180]


async def test_document(cfg):
    b = Brain(cfg)
    args = {"name": "ghi.md", "data": "Hôm nay\nmật khẩu: demo123".encode()}
    assert (await b.ingest(**args))["count"] == 1
    assert (await b.ingest(**args))["duplicate"]
    assert "demo123" not in str(b.store.timeline()) + str(b.store.documents())

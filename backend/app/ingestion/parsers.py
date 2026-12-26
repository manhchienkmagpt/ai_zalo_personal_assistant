import csv
import json
import re
import zipfile
from datetime import datetime
from io import BytesIO, StringIO
from pathlib import Path

from app.memory.pii_guard import clean
from app.voice.stt import transcribe

MAX = 10 * 1024 * 1024
TEXT = {".txt", ".md", ".pdf", ".docx", ".csv", ".xlsx", ".json"}
IMAGES = {".png", ".jpeg", ".jpg", ".webp"}
AUDIO = {".ogg", ".oga", ".mp3", ".wav", ".m4a", ".webm"}


def check(data):
    if not data or len(data) > MAX:
        raise ValueError("Tệp rỗng hoặc lớn hơn 10 MB.")
    return data


def table(rows):
    lines = []
    for i, row in enumerate(rows):
        if i >= 5000:
            raise ValueError("Bảng vượt 5.000 dòng.")
        lines.append(" | ".join(str(x) if x is not None else "" for x in row))
    return f"Bảng {max(0, len(lines) - 1)} dòng dữ liệu\n" + "\n".join(lines)


def chat_export(raw):
    obj = json.loads(raw)
    messages = obj.get("messages", obj.get("data")) if isinstance(obj, dict) else obj
    if not isinstance(messages, list) or not all(isinstance(x, dict) for x in messages):
        return json.dumps(obj, ensure_ascii=False, indent=1)
    lines = []
    for item in messages:
        body = item.get("text", item.get("content", item.get("message")))
        if body is None:
            lines.append(json.dumps(item, ensure_ascii=False))
            continue
        if isinstance(body, list):
            body = "".join(str(v.get("text", "")) if isinstance(v, dict) else str(v) for v in body)
        lines.append(
            f"{item.get('date', item.get('timestamp', ''))} {item.get('from', item.get('sender', ''))}: {body}"
        )
    return "\n".join(lines)


def parse(name, data):
    ext = Path(name).suffix.lower()
    buf = BytesIO(check(data))
    at = None
    if ext in {".docx", ".xlsx"}:
        with zipfile.ZipFile(buf) as z:
            if len(z.infolist()) > 1500 or sum(x.file_size for x in z.infolist()) > 40 * 1024**2:
                raise ValueError("Tệp nén quá lớn.")
        buf.seek(0)
    if ext == ".pdf":
        from pypdf import PdfReader

        pdf = PdfReader(buf)
        if len(pdf.pages) > 150:
            raise ValueError("PDF vượt 150 trang.")
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    elif ext == ".docx":
        from docx import Document

        doc = Document(buf)
        text = "\n".join(
            [p.text for p in doc.paragraphs]
            + [table([[c.text for c in row.cells] for row in t.rows]) for t in doc.tables]
        )
    elif ext == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(buf, read_only=True, data_only=True)
        try:
            text = "\n".join(s.title + "\n" + table(s.values) for s in book.worksheets)
        finally:
            book.close()
    elif ext in IMAGES:
        import pytesseract
        from PIL import Image

        with Image.open(buf) as img:
            if img.width * img.height > 20000000:
                raise ValueError("Ảnh vượt 20 megapixel.")
            try:
                from app.config import settings

                trained = settings.data_dir / "models" / "tessdata"
                if all((trained / (lang + ".traineddata")).exists() for lang in ("vie", "eng")):
                    import tesserocr

                    text = tesserocr.image_to_text(
                        img.convert("RGB"), lang="vie+eng", path=str(trained)
                    )
                else:
                    languages = pytesseract.get_languages()
                    text = pytesseract.image_to_string(
                        img, lang="vie+eng" if "vie" in languages else "eng", timeout=40
                    )
            except OSError as exc:
                raise ValueError("Cần cài Tesseract OCR (vie, eng) và thêm vào PATH.") from exc
    elif ext in AUDIO:
        text = transcribe(data)
    elif ext in TEXT:
        text = data.decode("utf-8-sig")
        if ext == ".csv":
            text = table(
                csv.reader(
                    StringIO(text),
                    delimiter=";"
                    if text.partition("\n")[0].count(";") > text.partition("\n")[0].count(",")
                    else ",",
                )
            )
        elif ext == ".json":
            text = chat_export(text)
        elif text.startswith("---"):
            m = re.match(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
            if m:
                date = re.search(r"(?:date|created|created_at):\s*['\"]?(\d{4}-\d\d-\d\d)", m[1])
                if date:
                    at = datetime.fromisoformat(date[1])
                text = text[m.end() :]
    else:
        raise ValueError("Định dạng chưa hỗ trợ.")
    if len(text) > 120000:
        raise ValueError("Hãy chia tài liệu thành các phần dưới 120.000 ký tự.")
    if not clean(text):
        raise ValueError("Không tìm thấy văn bản trong tệp.")
    return clean(text), at


def chunks(text, size=3800, overlap=180):
    while len(text) > size:
        split = text.rfind("\n", size // 2, size)
        if split < 0:
            split = text.rfind(" ", size // 2, size)
        if split < 0:
            split = size
        yield text[:split]
        text = text[split - overlap :]
    if text.strip():
        yield text

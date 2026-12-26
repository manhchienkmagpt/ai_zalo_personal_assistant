import re

from app.db.models import Entity, Extraction, Fact, stamp
from app.llm.agy_client import AgyError
from app.memory.embeddings import fold
from app.memory.pii_guard import clean


def local_fact(text, at=None, document=False):
    content = clean(text)
    simple = fold(content)
    topic = ""
    kind = "semantic" if document else "episodic"
    if not document:
        if "gym" in simple or "lich tap" in simple:
            topic, kind = "lich tap gym", "preference"
        elif any(x in simple for x in ["postgresql", "sqlite", "neo4j", "co so du lieu"]):
            topic, kind = "co so du lieu do an", "decision"
        elif "quyet dinh" in simple:
            kind = "decision"
        elif "muc tieu" in simple:
            kind = "goal"
        elif "thich" in simple:
            kind = "preference"
    names = re.findall(r"\b[A-ZĐÀ-Ỹ][\w.+#-]*", content)
    names = [
        x
        for x in names
        if x not in ("Hôm", "Tôi", "Mình", "Ngày", "Đã", "Sau", "Chọn", "Tháng", "Từ", "Và", "Lúc")
    ]
    names.extend(
        x
        for x in [
            "Gym",
            "AI Personal Memory",
            "Python",
            "SQLite",
            "NetworkX",
            "PostgreSQL",
            "Next.js",
            "Neo4j",
        ]
        if x.lower() in content.lower()
    )
    if not names:
        names = [" ".join(content.split()[:4])[:75]]
    entities = [Entity(name="Mình", kind="person")] if not document else []
    entities.extend(
        Entity(name=n[:90], kind="project" if n == "AI Personal Memory" else "topic")
        for n in dict.fromkeys(names)
        if n.strip()
    )
    return Fact(
        content=content, memory_type=kind, topic=topic, occurred_at=at, entities=entities[:25]
    )


async def extract(client, text, at=None, document=False):
    text = clean(text)
    if not text:
        return []
    try:
        prompt = f"""Mốc mặc định {stamp(at)}. Trích xuất các sự kiện độc lập, giữ nguyên ngôn ngữ, lý do và tên riêng.
        Chỉ dùng thông tin được nêu rõ. occurred_at phải là ISO datetime, để null nếu không có ngày rõ ràng.
        Mỗi thực thể cần name, kind. Quan hệ nối đúng các tên đó. Dùng Mình cho chủ nhân.
        Chỉ đặt topic cho lựa chọn có thể thay thế nhau, dùng cùng khóa bất kể giá trị.
        Bắt buộc dùng 'lich tap gym' cho giờ tập, 'co so du lieu do an' cho DB đồ án,
        'gio ngu' cho giờ đi ngủ. Tách các quyết định về công nghệ khác nhau.
        """ + (
            "Tóm lược các ý chính của tài liệu, loại semantic."
            if document
            else "Bỏ qua câu hỏi, xã giao, không suy diễn."
        )
        facts = (await client.generate_structured(text, Extraction, prompt)).facts
        for f in facts:
            if not f.occurred_at:
                f.occurred_at = at
        if facts or not document:
            return facts
    except AgyError:
        pass
    if not document and (
        text.endswith("?")
        or fold(text) in ["chao", "xin chao", "hello", "cam on", "hi", "chao tam"]
    ):
        return []
    parts = [text] if document else re.split(r"\s+và (?:sẽ |mình )|(?<=[.!])\s+", text)
    return [local_fact(p, at, document) for p in parts if p.strip()]

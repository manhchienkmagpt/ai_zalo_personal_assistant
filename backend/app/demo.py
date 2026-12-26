from datetime import timedelta
from io import BytesIO

from app.db.models import Entity, Fact, now
from app.ingestion.parsers import parse
from app.ingestion.pipeline import insert_document

EVENTS = [
    ("Bắt đầu đồ án AI Personal Memory cùng Minh.", "Tấm|Minh|AI Personal Memory"),
    (
        "Mình quyết định dùng PostgreSQL và Neo4j làm cơ sở dữ liệu cho đồ án Tấm.",
        "Tấm|PostgreSQL|Neo4j",
        "co so du lieu do an",
        "decision",
    ),
    ("Mình thường tập gym lúc 19 giờ.", "Gym|Sức khỏe", "lich tap gym", "preference"),
    ("Hẹn Lan ở thư viện để đọc về RAG.", "Lan|Thư viện|RAG"),
    ("Mục tiêu đọc 6 bài báo về trí nhớ dài hạn.", "RAG|Nghiên cứu", "", "goal"),
    ("Minh giới thiệu mình với An, kỹ sư ở FPT.", "Minh|An|FPT"),
    (
        "An gợi ý đọc Designing Data-Intensive Applications.",
        "An|Designing Data-Intensive Applications",
    ),
    ("Mình có thói quen ngủ lúc 1 giờ sáng.", "Giấc ngủ|Sức khỏe", "gio ngu", "preference"),
    ("Đã phác thảo giao diện của Tấm trong Figma.", "Tấm|Figma"),
    ("Thử nghiệm FastAPI để xây API truy xuất.", "FastAPI|Tấm"),
    ("Đặt ngân sách ăn uống mỗi tháng 2 triệu đồng.", "Chi tiêu|Ăn uống", "", "goal"),
    ("Nghiên cứu cách kết hợp BM25 với embedding.", "RAG|BM25|Embedding"),
    ("Chạy 3 km cùng Lan ở công viên.", "Lan|Chạy bộ|Sức khỏe"),
    ("Minh đo bộ nhớ của hai dịch vụ cơ sở dữ liệu trên laptop.", "Minh|Neo4j|PostgreSQL"),
    (
        "Quyết định đổi cơ sở dữ liệu đồ án Tấm sang SQLite và NetworkX vì nhẹ hơn, dễ demo trên laptop và không cần Docker.",
        "Tấm|SQLite|NetworkX",
        "co so du lieu do an",
        "decision",
    ),
    ("Thêm chỉ mục FTS5 cho tìm kiếm tiếng Việt.", "SQLite|FTS5|Tiếng Việt"),
    (
        "Đổi giờ tập gym sang 7 giờ sáng để tối làm đồ án.",
        "Gym|Sức khỏe",
        "lich tap gym",
        "preference",
    ),
    ("Hoàn thành bản thử nghiệm đồ thị liên kết với NetworkX.", "Tấm|NetworkX"),
    ("Thuyết trình giữa kỳ với Minh và Lan.", "Minh|Lan|Tấm"),
    ("Thử giọng Hoài My cho trợ lý Tấm.", "Tấm|Giọng nói|Tiếng Việt"),
    ("Đã đọc 4 bài báo về truy xuất theo thời gian.", "Nghiên cứu|RAG"),
    ("Chọn Next.js cho giao diện web của Tấm.", "Tấm|Next.js", "giao dien", "decision"),
    ("Đi bộ buổi tối giúp mình dễ ngủ hơn.", "Giấc ngủ|Đi bộ"),
    ("Mình đã chuyển giờ ngủ sang 23 giờ.", "Giấc ngủ|Sức khỏe", "gio ngu", "preference"),
    ("Tích hợp Telegram để lưu ghi chú nhanh.", "Tấm|Telegram"),
    ("Minh giúp kiểm tra lỗi khi nạp PDF.", "Minh|PDF|Tấm"),
    ("Thử tìm kiếm bằng vector đa ngôn ngữ.", "Embedding|Tiếng Việt"),
    ("Viết kịch bản demo thanh trượt lịch sử.", "Tấm|NetworkX"),
    ("Lan gợi ý thêm chế độ gọi thoại rảnh tay.", "Lan|Giọng nói|Tấm"),
    ("Cuối tuần leo núi cùng An ở Ba Vì.", "An|Ba Vì|Sức khỏe"),
    ("Đã tiết kiệm 500 nghìn đồng nhờ tự nấu ăn.", "Chi tiêu|Ăn uống"),
    ("Đã hoàn thành mục tiêu đọc 6 bài báo.", "Nghiên cứu|RAG"),
    ("Minh và mình thử truy vấn lịch sử thay đổi công nghệ.", "Minh|Tấm|SQLite"),
    ("Tập thuyết trình đồ án với Lan tại thư viện.", "Lan|Thư viện|Tấm"),
    ("Mục tiêu tuần tới là hoàn thiện demo Tấm trong 5 phút.", "Tấm|Thuyết trình", "", "goal"),
]


def pdf():
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 14 Tf 50 750 Td (AI Personal Memory - Project outline: Retrieval, Graph, Voice) Tj ET"
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def seed(store):
    start = now().replace(hour=8, minute=0, second=0) - timedelta(days=89)
    with store.connect(True) as db:
        if db.execute("SELECT 1 FROM memories WHERE demo=1").fetchone():
            return {"count": 0, "duplicate": True}
        for i, (text, names, *info) in enumerate(EVENTS):
            entities = [
                Entity(
                    name=n,
                    kind="person"
                    if n in ["Minh", "Lan", "An"]
                    else "project"
                    if n == "Tấm"
                    else "org"
                    if n == "FPT"
                    else "topic",
                )
                for n in names.split("|")
            ]
            f = Fact(
                content=text,
                entities=entities,
                occurred_at=start + timedelta(days=round(i * 88 / 34)),
                topic=info[0] if info else "",
                memory_type=info[1] if info else "episodic",
                importance=0.9 if info else 0.6,
            )
            store.save(f, "demo", demo=True, db=db)
        docs = [
            ("Ý tưởng.md", "# Tấm\nKết hợp RAG, đồ thị và giọng nói tiếng Việt.".encode(), "RAG"),
            ("Đề cương.pdf", pdf(), "PDF"),
            (
                "Chi tiêu.csv",
                "Tháng,Ăn uống,Sách\n1,1800000,200000\n2,1650000,150000\n3,1500000,100000".encode(),
                "Chi tiêu",
            ),
        ]
        for i, (name, data, tag) in enumerate(docs):
            text, _ = parse(name, data)
            fact = Fact(
                content=text,
                memory_type="semantic",
                occurred_at=start + timedelta(days=10 + i * 30),
                entities=[Entity(name="Tấm", kind="project"), Entity(name=tag)],
            )
            insert_document(store, db, name, name.split(".")[-1], data, text, [fact], True, True)
    return {"count": len(EVENTS) + len(docs)}


def reset(store):
    with store.connect(True) as db:
        paths = db.execute("SELECT raw_path FROM documents WHERE demo=1").fetchall()
        count = db.execute("DELETE FROM memories WHERE demo=1").rowcount
        db.execute("DELETE FROM documents WHERE demo=1")
        store.prune(db)
    for row in paths:
        if row[0]:
            (store.vault / row[0]).unlink(missing_ok=True)
    return {"count": count}

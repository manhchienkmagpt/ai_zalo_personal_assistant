from datetime import timedelta

from app.db.models import now, stamp
from app.llm.agy_client import AgyError
from app.memory.pii_guard import clean


async def digest(store, client, consolidate=False):
    if consolidate:
        with store.connect(True) as db:
            # Reduce the weight of old, rarely recalled memories once per day.
            db.execute("CREATE TABLE IF NOT EXISTS consolidation(day TEXT PRIMARY KEY)")
            if db.execute(
                "INSERT OR IGNORE INTO consolidation VALUES(?)", (str(now().date()),)
            ).rowcount:
                db.execute(
                    """UPDATE memories SET retention_score=max(.4,retention_score*.96)
                WHERE access_count<2 AND occurred_at<?""",
                    (stamp(now() - timedelta(days=30)),),
                )
    rows = store.rows(
        """SELECT content FROM memories WHERE occurred_at>=? AND occurred_at<=?
     ORDER BY importance DESC,occurred_at DESC LIMIT 30""",
        (stamp(now() - timedelta(days=7)), stamp()),
    )
    if not rows:
        return "Tuần này chưa có ký ức để tổng hợp."
    content = "\n".join("• " + r["content"][:400] for r in rows)
    try:
        return clean(
            await client.generate_text(
                content,
                client.cfg.persona
                + " Tóm tắt tuần qua bằng tiếng Việt. Nêu chủ đề, thay đổi và một gợi ý ngắn.",
            )
        )
    except AgyError:
        return "Những điều đáng nhớ trong tuần\n" + content[:2000]

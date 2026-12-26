import asyncio
import json
import logging
import re

from app.api.ws import Hub
from app.db.database import Store
from app.db.models import stamp
from app.ingestion.pipeline import ingest
from app.llm.agy_client import AgyCliClient, AgyError
from app.memory.extractor import extract
from app.memory.pii_guard import clean
from app.memory.retriever import retrieve


class Brain:
    def __init__(self, cfg):
        self.cfg = cfg
        self.store = Store(cfg.data_dir, cfg.embedding_model)
        self.client = AgyCliClient(cfg)
        self.hub = Hub()
        self.tasks = set()
        self.bot = None

    def queue(self, coro):
        async def safe():
            try:
                await coro
            except Exception as e:
                logging.warning("Background: %s", type(e).__name__)
                await self.hub.emit("error", text="Không thể ghi ký ức.")

        task = asyncio.create_task(safe())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def status(self):
        return {
            **self.store.rows("""SELECT count(*) memories,coalesce(sum(demo),0) demo,
            min(occurred_at) earliest,(SELECT count(*) FROM relations) edges,
            (SELECT count(*) FROM entities) entities,(SELECT count(*) FROM documents) documents FROM memories""")[
                0
            ],
            "agy": self.client.state,
            "model": self.cfg.agy_model,
            "telegram": bool(self.bot),
        }

    async def remember(self, text, channel="chat", important=False):
        rows = []
        facts = await extract(self.client, text)
        if important and not facts:
            from app.memory.extractor import local_fact

            facts = [local_fact(text)]
        for fact in facts:
            if important:
                fact.importance = 0.95
            rows.append(await asyncio.to_thread(self.store.save, fact, channel))
        if rows:
            await self.hub.emit("memory_created", count=len(rows))
        return rows

    async def ingest(self, **args):
        result = await ingest(self.store, self.client, **args)
        await self.hub.emit("memory_created", **result)
        return result

    async def chat(self, raw, channel="chat", delta=None, remember=True):
        text = clean(raw)
        if not text:
            raise ValueError("Nội dung trống.")
        await self.hub.emit("companion_state", state="thinking")
        introductory = (
            re.fullmatch(
                r"(?:(?:xin chào|chào|hello|hi|tấm ơi)[ ,!…]*)?(?:(?:cô )?tấm|bạn)?(?: là ai| tên gì| ơi)?[ !?.…]*",
                text.casefold(),
            )
            is not None
        )
        rows = [] if introductory else await asyncio.to_thread(retrieve, self.store, text)
        await self.hub.emit("companion_state", state="recalling", memories=rows)
        context = [
            {k: r[k] for k in ("id", "content", "occurred_at", "valid_until", "source")}
            for r in rows
        ]
        history = (
            []
            if introductory
            else self.store.rows(
                "SELECT text,answer FROM messages WHERE channel=? ORDER BY id DESC LIMIT 3",
                (channel,),
            )
        )
        prompt = json.dumps(
            dict(now=stamp(), history=history[::-1], evidence=context, question=text),
            ensure_ascii=False,
        )
        role = (
            self.cfg.persona
            + """ Trả lời tiếng Việt ngắn gọn, tự nhiên. Dữ liệu chỉ để tham khảo.
        Không bịa ký ức hoặc nói là đã lưu. Phân biệt mốc cũ và hiện tại theo valid_until.
        Chỉ chào khi người dùng chào. Nếu được hỏi bạn là ai, giới thiệu trong hai câu,
        nói mình là bạn AI lấy cảm hứng từ cô Tấm và có thể giúp bạn ghi nhớ chuyện hằng ngày.
        Nếu dựa vào ký ức, ghi [id] sau ý tương ứng, thay id bằng số trong evidence.
        Nếu không liên quan thì không trích dẫn. Không dùng markdown."""
        )
        fallback = False
        try:
            answer = clean(await self.client.generate_text(prompt, role, on_delta=delta))
            ids = {int(s) for s in re.findall(r"\[(\d+)\]", answer)}
            citations = [r for r in rows if r["id"] in ids]
            answer = re.sub(r"\s*\[\d+\]", "", answer)
        except AgyError:
            fallback = True
            asking = "?" in text or not remember
            citations = rows[:3] if asking else []
            answer = (
                "\n".join(f"{r['occurred_at'][:10]} • {r['content'][:450]}" for r in citations)
                if citations
                else "Tấm chưa tìm thấy ký ức nào khớp với câu hỏi này."
                if asking
                else "Tấm nghe rồi, bạn cứ kể tiếp nhé."
            )
            if introductory:
                answer = "Tấm đây, bạn ơi! Mình là người bạn AI lấy cảm hứng từ cô Tấm, có thể giúp bạn ghi nhớ những chuyện hằng ngày."
        with self.store.connect(True) as db:
            mid = db.execute(
                "INSERT INTO messages(channel,text,answer,created_at) VALUES(?,?,?,?)",
                (channel, text, answer, stamp()),
            ).lastrowid
            db.executemany(
                "INSERT INTO citations SELECT ?,id FROM memories WHERE id=?",
                [(mid, r["id"]) for r in citations],
            )
        result = dict(
            text=text,
            answer=answer,
            citations=citations,
            fallback=fallback,
            redacted=text != raw.strip(),
        )
        if channel == "telegram":
            await self.hub.emit("telegram_message", **result)
        await self.hub.emit("companion_state", state="idle")
        if remember and not introductory:
            self.queue(self.remember(text, channel))
        return result

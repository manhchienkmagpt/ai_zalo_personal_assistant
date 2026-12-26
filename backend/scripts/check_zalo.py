"""Repeatable local verification. Only --gemini sends a fixed, synthetic example."""

import argparse
import asyncio
import json
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Settings
from app.db.models import now, stamp
from app.zalo.importer import sync
from app.zalo.qa import PrivateClient, ask
from app.zalo.store import Vault


async def main(ai):
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Settings(
            _env_file=None,
            data_dir=Path(tmp),
            zalo_inbox="",
            agy_enabled=ai,
            agy_model="gemini-4-hydrogen-medium",
            telegram_bot_token="",
        )
        store = Vault(cfg)
        rows = [
            {
                "id": str(i),
                "sender_id": "a",
                "sender": "Minh",
                "text": "Ghi chú thử nghiệm.",
                "sent_at": stamp(now() - timedelta(minutes=1500 - i)),
            }
            for i in range(1000)
        ]
        path = store.inbox / "sample.json"
        for phase in ("first", "idle", "delta"):
            if phase != "idle":
                path.write_text(
                    json.dumps(
                        {"conversation_id": "fixture", "exported_at": stamp(), "messages": rows}
                    ),
                    encoding="utf-8",
                )
            start = perf_counter()
            result = sync(store)
            print(phase, result, round(perf_counter() - start, 3), "seconds")
            if phase == "idle":
                rows.append(
                    {
                        "id": "new",
                        "sender_id": "b",
                        "sender": "Lan",
                        "sent_at": stamp(),
                        "text": "Hạn nộp đồ án trước 17h thứ Sáu.",
                    }
                )
        if store.status()["count"] != 1001 or result.get("added") != 1:
            raise RuntimeError("Incremental import mismatch")
        res = await ask(
            store,
            PrivateClient(cfg) if ai else None,
            "demo",
            store.create("demo"),
            "Hạn nộp đồ án khi nào?",
        )
        print(res["engine"], res["answer"])
        if (
            not res["sources"]
            or "17" not in res["answer"]
            or (ai and res["engine"] != "Gemini Hydrogen")
        ):
            raise RuntimeError("Verify provider or reference selection")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gemini", action="store_true")
    asyncio.run(main(parser.parse_args().gemini))

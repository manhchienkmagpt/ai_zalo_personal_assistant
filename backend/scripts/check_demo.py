"""Live check with synthetic inputs only. No Telegram or user database."""

import sys
import asyncio
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Settings, settings
from app.demo import seed
from app.service import Brain
from app.voice.tts import speak
from app.voice.stt import transcribe


async def check():
    with tempfile.TemporaryDirectory() as tmp:
        brain = Brain(
            Settings(
                _env_file=None,
                data_dir=Path(tmp),
                telegram_bot_token="",
                agy_enabled=True,
                embedding_model=settings.embedding_model,
            )
        )
        seed(brain.store)
        intro = await brain.chat("Tấm ơi, bạn là ai?", remember=False)
        print(intro["answer"], flush=True)
        assert not intro["fallback"]
        msg = "Trước đây mình từng định dùng cơ sở dữ liệu gì cho đồ án, và sau đó vì sao mình đổi?"
        reply = await brain.chat(msg, remember=False)
        print(reply["answer"], [r["id"] for r in reply["citations"]], flush=True)
        assert not reply["fallback"]
        stored = await brain.remember(
            "Hôm nay mình quyết định đổi lịch tập gym sang 6 giờ sáng và sẽ dùng Next.js cho đồ án AI Personal Memory."
        )
        print([(r["content"], r["topic"]) for r in stored], flush=True)
        assert stored
        reply = await brain.chat("Lịch tập gym của mình là mấy giờ?", "telegram", remember=False)
        print(reply["answer"], [r["id"] for r in reply["citations"]], flush=True)
        assert not reply["fallback"]
        audio = await speak("Xin chào, mình là Tấm. Hôm nay mình sẽ tập thể dục lúc sáu giờ sáng.")
        print("MP3", len(audio), flush=True)
        print(transcribe(audio))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(check())

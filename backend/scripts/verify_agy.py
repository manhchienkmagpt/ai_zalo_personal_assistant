import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db.models import Answer
from app.llm.agy_client import AgyCliClient


async def verify():
    client = AgyCliClient()
    output = await client.generate_structured(
        "Đặt answer đúng bằng Chào Tấm, citations là [7].", Answer
    )
    assert output.answer == "Chào Tấm" and output.citations == [7], output
    print(client.cfg.agy_model, client.cfg.agy_effort, output)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(verify())

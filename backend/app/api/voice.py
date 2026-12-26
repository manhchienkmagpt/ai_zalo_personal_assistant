import asyncio
import base64
import re

from fastapi import WebSocketDisconnect

from app.db.models import Message
from app.memory.pii_guard import clean
from app.voice.tts import speak


async def session(ws, brain):
    await ws.accept()

    async def turn(text, turn_id):
        async def send(event, **kwargs):
            await ws.send_json(dict(event=event, turn=turn_id, **kwargs))

        queue = asyncio.Queue()

        async def player():
            while (sentence := await queue.get()) is not None:
                try:
                    audio = base64.b64encode(await speak(sentence)).decode()
                except Exception:
                    audio = None
                await send("audio", audio=audio, text=sentence)

        buffer = ""
        streamed = False

        async def token(part):
            nonlocal buffer, streamed
            streamed = True
            buffer += part
            while m := re.search(r"[.!?…](?:\s+|$)|\n", buffer):
                sentence = clean(re.sub(r"\[\d+\]", "", buffer[: m.end()]))
                buffer = buffer[m.end() :]
                if sentence:
                    await send("sentence", text=sentence)
                    await queue.put(sentence)

        worker = asyncio.create_task(player())
        try:
            result = await brain.chat(text, "voice", token)
            if not streamed:
                await token(result["answer"])
            await token("\n")
            await send("reply", **result)
            await queue.put(None)
            await worker
            await send("done")
        except Exception:
            await send("error", text="Lỗi đàm thoại.")
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    task = None
    try:
        while True:
            msg = await ws.receive_json()
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                task = None
            if msg.get("event") == "interrupt":
                await ws.send_json({"event": "interrupted", "turn": msg.get("turn")})
            elif msg.get("event") == "transcript":
                task = asyncio.create_task(turn(Message(text=msg["text"]).text, msg.get("turn")))
    except WebSocketDisconnect, ValueError, KeyError:
        pass
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

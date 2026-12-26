import asyncio

import edge_tts

from app.config import settings


async def speak(text):
    async with asyncio.timeout(15):
        audio = bytearray()
        async for item in edge_tts.Communicate(text, settings.tts_voice).stream():
            if item["type"] == "audio":
                audio.extend(item["data"])
        if not audio:
            raise ValueError("Không có âm thanh.")
        return bytes(audio)

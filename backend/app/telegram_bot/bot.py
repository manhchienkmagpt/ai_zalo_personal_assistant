import asyncio
from datetime import timedelta

from telegram.ext import Application, MessageHandler, filters
from app.config import ROOT

from app.db.models import now, stamp
from app.ingestion.parsers import MAX, parse
from app.llm.agy_client import AgyError
from app.memory.consolidator import digest
from app.memory.pii_guard import clean
from app.scheduler.jobs import remind
from app.telegram_bot.local_fs_guard import LocalFiles
from app.voice.stt import transcribe
from app.voice.tts import speak

HELP = """Tấm đây, bạn ơi! 🌾
Bạn cứ kể mình nghe chuyện hôm nay. Tấm có thể ghi nhớ lời nhắn, ảnh, ghi âm, bài viết và tài liệu cho bạn.

Giỏ ký ức
/remember nội dung
/recall câu hỏi
/timeline 7
/remind 20m Ôn bài
/digest
/status

Thư mục bạn đã cho phép
/ls [thư mục]
/find_file từ khóa
/read_doc đường dẫn
/ingest_local đường dẫn
/save_note tên | nội dung"""


def report(r):
    return (
        "Tấm đã có tài liệu này rồi."
        if r.get("duplicate")
        else f"Tấm vừa ghi nhớ {r['count']} điều từ tài liệu của bạn."
    )


async def command(brain, files, user, text):
    cmd, _, arg = text.strip().partition(" ")
    cmd = cmd.split("@")[0].lower()
    arg = arg.strip()
    if cmd in ("/start", "/help"):
        return HELP
    if cmd == "/status":
        s = brain.status()
        return f"{s['memories']} ký ức · {s['entities']} thực thể · {s['edges']} liên kết · agy {s['agy']}"
    if cmd == "/digest":
        return await digest(brain.store, brain.client)
    if cmd == "/timeline":
        days = max(1, min(int(arg or 7), 3650))
        rows = brain.store.rows(
            "SELECT * FROM memories WHERE occurred_at>=? ORDER BY occurred_at DESC LIMIT 30",
            (stamp(now() - timedelta(days=days)),),
        )
        return (
            "\n".join(r["occurred_at"][:10] + " • " + r["content"] for r in rows)
            or "Chưa có ký ức."
        )
    if cmd == "/remind":
        return remind(brain.store, user, arg)
    if cmd == "/remember" and arg:
        rows = await brain.remember(clean(arg), "telegram", True)
        return f"Tấm đã cất {len(rows)} điều vào giỏ ký ức."
    if cmd in ("/ls", "/find_file"):
        return await asyncio.to_thread(files.listing, arg, cmd == "/find_file")
    if cmd == "/save_note":
        return files.save(arg)
    if cmd in ("/ingest_local", "/read_doc"):
        name, data = await asyncio.to_thread(files.read, arg)
        if cmd == "/ingest_local":
            return report(await brain.ingest(name=name, data=data))
        body, _ = await asyncio.to_thread(parse, name, data)
        try:
            return clean(
                await brain.client.generate_text(
                    body[:20000], "Tóm tắt ngắn nội dung tài liệu bằng tiếng Việt."
                )
            )
        except AgyError:
            return "Trích đoạn:\n" + body[:1500]
    if cmd.startswith("/") and (cmd != "/recall" or not arg):
        return HELP
    if text.startswith(("https://", "http://")):
        return report(await brain.ingest(url=text))
    result = await brain.chat(
        arg if cmd == "/recall" else text, "telegram", remember=cmd != "/recall"
    )
    return result["answer"] + "".join(
        f"\n#{m['id']} · {m['occurred_at'][:10]} · {m['source']}" for m in result["citations"]
    )


async def start(brain):
    token = brain.cfg.telegram_bot_token.get_secret_value()
    if not token or not brain.cfg.users:
        return None
    files = LocalFiles(brain.cfg.allowed_local_dirs)
    app = Application.builder().token(token).build()

    async def handle(update, context):
        msg = update.message
        if (
            not msg
            or not msg.from_user
            or msg.chat.type != "private"
            or msg.from_user.id not in brain.cfg.users
        ):
            return
        try:
            content = msg.text or ""
            media = msg.voice or msg.audio or msg.document or (msg.photo[-1] if msg.photo else None)
            if media:
                if not media.file_size or media.file_size > MAX:
                    raise ValueError()
                data = bytes(await (await media.get_file()).download_as_bytearray())
                if msg.voice or msg.audio:
                    content = await asyncio.to_thread(transcribe, data)
                    # Never execute commands inferred from audio.
                    result = (await brain.chat(content, "telegram"))["answer"]
                else:
                    result = report(
                        await brain.ingest(
                            name=getattr(media, "file_name", None) or "anh.jpg", data=data
                        )
                    )
            elif content:
                result = await command(brain, files, msg.from_user.id, content)
            else:
                result = HELP
            if content.split("@")[0].split(" ")[0] == "/start" and not media:
                await msg.reply_photo(
                    photo=ROOT / "frontend" / "public" / "tam-student.png", caption=HELP
                )
            else:
                await msg.reply_text(result[:4000])
            if msg.voice and brain.cfg.telegram_voice_reply:
                await msg.reply_voice(await speak(result[:900]))
        except PermissionError:
            await msg.reply_text("Không được truy cập đường dẫn này.")
        except Exception:
            await msg.reply_text("Chưa xử lý được. Kiểm tra cú pháp /help, tệp và cấu hình.")

    app.add_handler(MessageHandler(filters.ALL, handle))
    await app.initialize()
    await app.start()
    await app.updater.start_polling(allowed_updates=["message"], drop_pending_updates=False)
    return app

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.service import Brain
from app.telegram_bot import bot


async def test_private_welcome(cfg, monkeypatch):
    cfg.telegram_bot_token = "test"
    cfg.telegram_allowed_user_ids = "7"
    app = MagicMock()
    app.initialize = AsyncMock()
    app.start = AsyncMock()
    app.updater.start_polling = AsyncMock()
    builder = MagicMock()
    builder.return_value.token.return_value.build.return_value = app
    monkeypatch.setattr(bot.Application, "builder", builder)
    await bot.start(Brain(cfg))
    handle = app.add_handler.call_args.args[0].callback
    msg = SimpleNamespace(
        from_user=SimpleNamespace(id=6),
        chat=SimpleNamespace(type="private"),
        text="/start",
        voice=None,
        audio=None,
        photo=None,
        document=None,
        reply_text=AsyncMock(),
        reply_photo=AsyncMock(),
    )
    update = SimpleNamespace(message=msg)
    await handle(update, None)
    msg.from_user.id = 7
    msg.chat.type = "group"
    await handle(update, None)
    msg.reply_photo.assert_not_called()
    msg.reply_text.assert_not_called()
    msg.chat.type = "private"
    await handle(update, None)
    args = msg.reply_photo.await_args.kwargs
    assert args["photo"].name == "tam-student.png"
    assert args["photo"].is_file() and "Tấm đây" in args["caption"]


async def test_persona_and_citations(cfg):
    brain = Brain(cfg)
    await brain.remember("Lịch tập gym lúc 6 giờ sáng")
    brain.client.generate_text = AsyncMock(return_value="Tấm nhớ là 6 giờ sáng. [1]")
    result = await brain.chat("Lịch tập gym?", remember=False)
    assert "Tấm Cám" in brain.client.generate_text.await_args.args[1]
    assert "nữ sinh viên" in brain.client.generate_text.await_args.args[1]
    assert result["citations"][0]["id"] == 1
    assert brain.store.rows("SELECT memory_id FROM citations") == [{"memory_id": 1}]
    brain.store.delete(1)
    assert not brain.store.rows("SELECT * FROM citations")


async def test_intro_does_not_share_memory(cfg):
    brain = Brain(cfg)
    await brain.remember("Tấm sử dụng SQLite")
    brain.client.generate_text = AsyncMock(return_value="Tấm đây!")
    result = await brain.chat("Tấm ơi, bạn là ai?")
    assert not result["citations"]
    assert "SQLite" not in brain.client.generate_text.await_args.args[0]
    assert not brain.tasks

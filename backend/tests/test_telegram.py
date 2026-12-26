import pytest
from unittest.mock import AsyncMock, MagicMock
from app.service import Brain
from app.scheduler.jobs import fire
from app.telegram_bot import bot
from app.telegram_bot.local_fs_guard import LocalFiles


def test_scoped(tmp_path):
    folder = tmp_path / "allowed"
    folder.mkdir()
    files = LocalFiles(str(folder))
    files.save("Bài tập | Học máy")
    files.save("Bài tập | Ngày mai")
    assert "Ngày mai" in files.read("Bài tập.md")[1].decode()
    for path in [
        "../outside",
        str(tmp_path / "other.md"),
        ".env",
        "test.txt:secret",
        "foo/../test.md",
    ]:
        with pytest.raises(PermissionError):
            files.resolve(path)
    with pytest.raises(PermissionError):
        LocalFiles("").listing()


async def test_bot(cfg, tmp_path):
    cfg.telegram_bot_token = "fake"
    brain = Brain(cfg)
    assert await bot.start(brain) is None
    files = LocalFiles(str(tmp_path))
    await bot.command(brain, files, 7, "/remember Tập gym 6 giờ")
    assert brain.store.timeline()[0]["importance"] == 0.95
    assert "6 giờ" in await bot.command(brain, files, 7, "/recall tập gym")
    await bot.command(brain, files, 7, "/remind 20m kiểm tra")
    with brain.store.connect(True) as db:
        db.execute("UPDATE reminders SET due='2001'")
    brain.bot = MagicMock()
    brain.bot.bot.send_message = AsyncMock()
    await fire(brain)
    brain.bot.bot.send_message.assert_not_called()
    brain.cfg.telegram_allowed_user_ids = "7"
    await fire(brain)
    brain.bot.bot.send_message.assert_awaited_once_with(7, "kiểm tra")
    assert not brain.store.rows("SELECT * FROM reminders")

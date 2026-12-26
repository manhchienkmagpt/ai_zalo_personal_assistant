import pytest
from app.config import Settings
from app.db.database import Store


@pytest.fixture
def cfg(tmp_path):
    return Settings(
        _env_file=None,
        data_dir=tmp_path,
        agy_enabled=False,
        telegram_bot_token="",
        embedding_model="",
        telegram_allowed_user_ids="",
        allowed_local_dirs="",
    )


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path)

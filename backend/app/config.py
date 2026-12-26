import os
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore", validate_assignment=True
    )
    data_dir: Path = ROOT / "backend" / "data"
    agy_enabled: bool = True
    agy_bin: str = "agy"
    agy_model: str = "gemini-4-hydrogen-medium"
    agy_effort: str = "medium"
    agy_concurrency: int = Field(2, ge=1, le=8)
    persona: str = """Bạn là Tấm, người bạn AI lấy cảm hứng từ cô Tấm trong truyện cổ tích Tấm Cám.
    Hình đại diện của bạn là một nữ sinh viên tóc nâu ngang vai, đeo kính tròn,
    mặc áo khoác đỏ đen, mang ba lô và hay giơ tay chữ V khi chào.
    Xưng mình hoặc Tấm và gọi người trò chuyện là bạn. Nói tiếng Việt đời thường,
    dịu dàng, tinh ý và thực tế. Chào tự nhiên như 'Tấm đây, bạn ơi!' khi phù hợp.
    Khi người dùng tâm sự, lắng nghe trước khi khuyên. Trả lời câu hỏi thẳng vào ý chính.
    Chỉ nhắc chuyện cổ tích khi hợp ngữ cảnh. Phân biệt hình tượng của Tấm với ký ức thật
    của người dùng. Không suy đoán trường học hay thông tin cá nhân từ hình đại diện."""
    embedding_model: str = ""
    whisper_model: str = "base"
    tts_voice: str = "vi-VN-HoaiMyNeural"
    telegram_bot_token: SecretStr = SecretStr("")
    telegram_allowed_user_ids: str = ""
    allowed_local_dirs: str = ""
    zalo_inbox: str = ""
    zalo_files_dir: str = ""
    zalo_sync_seconds: int = Field(3600, ge=0)
    zalo_ai: bool = True
    zalo_mask_names: bool = False
    telegram_voice_reply: bool = False
    store_originals: bool = False
    app_password: SecretStr = SecretStr("")
    auth_secret: SecretStr = SecretStr("")
    auth_session_days: int = Field(30, ge=1, le=365)
    cookie_secure: bool = False
    allowed_origins: str = ""
    allowed_hosts: str = ""
    allow_remote_zalo: bool = False
    zalo_vault_key: SecretStr = SecretStr("")

    @property
    def users(self):
        return {int(v.strip()) for v in self.telegram_allowed_user_ids.split(",") if v.strip()}

    @property
    def auth_enabled(self) -> bool:
        return bool(self.app_password.get_secret_value().strip())

    @property
    def origins(self) -> set[str]:
        base = {
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        }
        extra = {
            item.strip().rstrip("/")
            for item in self.allowed_origins.split(",")
            if item.strip()
        }
        return base | extra

    @property
    def hosts(self) -> list[str]:
        extra = [item.strip() for item in self.allowed_hosts.split(",") if item.strip()]
        if "*" in extra:
            return ["*"]
        base = ["localhost", "127.0.0.1", "testserver"]
        for host in extra:
            if host not in base:
                base.append(host)
        return base


settings = Settings()
if "embedding_model" not in settings.model_fields_set and any(
    (settings.data_dir / "models" / "fastembed").glob(
        "*paraphrase-multilingual-MiniLM-L12-v2*/snapshots/*/*.onnx"
    )
):
    settings.embedding_model = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

os.environ.setdefault("HF_HOME", str(settings.data_dir / "models" / "hf"))

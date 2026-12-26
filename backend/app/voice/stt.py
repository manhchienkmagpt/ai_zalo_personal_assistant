from functools import lru_cache
from io import BytesIO

from app.config import settings
from app.memory.pii_guard import clean


@lru_cache(maxsize=1)
def recognizer(offline=False):
    from faster_whisper import WhisperModel

    try:
        return WhisperModel(
            settings.whisper_model, device="cpu", compute_type="int8", local_files_only=True
        )
    except OSError, ValueError:
        if offline:
            raise
        return WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")


def transcribe(data, *, offline=False):
    try:
        model = recognizer(True) if offline else recognizer()
        segments, _ = model.transcribe(BytesIO(data), language="vi", vad_filter=True)
        result = clean(" ".join(s.text for s in segments))
    except Exception as exc:
        raise ValueError("Không phiên âm được. Kiểm tra faster-whisper và WHISPER_MODEL.") from exc
    if not result:
        raise ValueError("Không nghe thấy giọng nói.")
    return result

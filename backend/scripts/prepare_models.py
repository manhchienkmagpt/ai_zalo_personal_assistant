"""Download local data files for optional ML features."""

import os
import sys
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.config import settings

folder = settings.data_dir / "models"
folder.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("HF_HOME", str(folder / "hf"))
if "ocr" in sys.argv:
    dest = folder / "tessdata"
    dest.mkdir(exist_ok=True)
    for lang in ("vie", "eng"):
        filename = lang + ".traineddata"
        if (dest / filename).exists():
            continue
        url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/" + filename
        with urllib.request.urlopen(url, timeout=45) as response:
            data = response.read()
            if len(data) < 100000:
                raise ValueError("Invalid " + filename)
            (dest / filename).write_bytes(data)
        print(filename, len(data), flush=True)
if "whisper" in sys.argv:
    from app.voice.stt import recognizer

    print(recognizer().model.is_multilingual, flush=True)
if "embedding" in sys.argv:
    from app.memory.embeddings import embed

    name = settings.embedding_model or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    print(name, embed("Xin chào", name).shape, flush=True)

import re
import unicodedata
import zlib
from functools import lru_cache

import numpy as np


def fold(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
        if not unicodedata.combining(c)
    )


def words(text):
    return re.findall(r"[a-z0-9]+", fold(text))


@lru_cache(maxsize=1)
def model(name):
    from fastembed import TextEmbedding
    from app.config import settings

    folder = settings.data_dir / "models" / "fastembed"
    options = dict(model_name=name, threads=2, cache_dir=str(folder))
    if any(folder.glob("*/snapshots/*/*.onnx")):
        try:
            return TextEmbedding(**options, local_files_only=True)
        except ValueError, OSError:
            pass
    return TextEmbedding(**options)


def embed(text, name=""):
    if name:
        v = np.asarray(next(model(name).embed([text])), dtype=np.float32)
    else:
        v = np.zeros(2048, dtype=np.float32)
        terms = words(text)

        def add(token, weight):
            v[zlib.crc32(token.encode()) % len(v)] += weight

        for w in terms:
            add(w, 1.0)
            padded = "_" + w + "_"
            for i in range(len(w)):
                add(padded[i : i + 3], 0.32)
        for a, b in zip(terms, terms[1:]):
            add(a + " " + b, 1.2)
    return v / max(float(np.linalg.norm(v)), 1e-8)

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings
from app.db.database import Store
from app.demo import reset, seed

if __name__ == "__main__":
    print(
        (reset if "--reset" in sys.argv else seed)(
            Store(settings.data_dir, settings.embedding_model)
        )
    )

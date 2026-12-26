"""Start Tấm on loopback only. Run with python run.py."""

import os
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parent


def main():
    backend = ROOT / "backend"
    frontend = ROOT / "frontend"
    python = (
        backend / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    node = shutil.which("node")
    nextjs = frontend / "node_modules/next/dist/bin/next"
    if not python.exists() or not node or not nextjs.exists():
        raise SystemExit("Cần cài các thư viện theo README.md trước khi chạy.")
    os.environ["NEXT_TELEMETRY_DISABLED"] = "1"
    if not (frontend / ".next/BUILD_ID").exists():
        subprocess.run([node, nextjs, "build", "--webpack"], cwd=frontend, check=True)
    children = []
    try:
        children.append(
            subprocess.Popen(
                [
                    python,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                ],
                cwd=backend,
            )
        )
        children.append(
            subprocess.Popen(
                [node, nextjs, "start", "-H", "127.0.0.1", "-p", "3000"], cwd=frontend
            )
        )
        print("Tấm · http://127.0.0.1:3000 · Ctrl+C để dừng", flush=True)
        while all(p.poll() is None for p in children):
            time.sleep(1)
        raise SystemExit("Một dịch vụ đã dừng. Kiểm tra nhật ký và cổng 3000, 8000.")
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
                child.wait()


if __name__ == "__main__":
    main()

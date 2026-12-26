# Tấm · Personal Zalo Assistant

Tấm is a personal assistant that syncs and indexes your recent Zalo messages and received documents (rolling 3-month window), builds a local Knowledge Graph, and lets you ask questions in natural language with source citations.

![Tấm Interface](docs/tam-zalo.png)

## Quick Start (Local)

**Prerequisites:** Python 3.14+, Node.js 24+, and Antigravity CLI (`agy login`) if you want Gemini-powered answers (works in local retrieval mode without it).

```bash
# 1. Backend setup
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt
# Optional ML extras (MiniLM embeddings, Whisper STT, Tesserocr):
# backend/.venv/Scripts/python -m pip install -r backend/requirements-ml.txt

# 2. Frontend setup
npm --prefix frontend ci
npm --prefix frontend run build

# 3. Start both Backend (port 8000) and Frontend (port 3000)
python run.py
```

Open **http://127.0.0.1:3000** in your browser (API docs: `http://127.0.0.1:8000/docs`). Press `Ctrl+C` to stop.

> **Optional configuration:** Copy `.env.example` to `.env` to customize settings (e.g., set `APP_PASSWORD` to enable a login lock screen, `ZALO_MASK_NAMES=true` to mask person names, or configure a Telegram bot).

## Syncing Zalo Data

Click **Dữ liệu** in the top-right corner of the app, or use any of these three options:

1. **Zalo Web Extension (Recommended — 1-click sync):**
   - Open `chrome://extensions` (or `edge://extensions` / `brave://extensions`), enable **Developer mode**, click **Load unpacked**, and select the `zalo-extension` folder.
   - Open [https://chat.zalo.me/](https://chat.zalo.me/) and sign in to Zalo Web.
   - Click the **Tấm** extension icon in your browser toolbar → click **Kết nối & đồng bộ ngay (1 bấm)**, then use **Quét các chat gần đây** or **Quét lịch sử chat đang mở**.
2. **Zalo PC Received Files:**
   - In **Dữ liệu**, enable **Tự động đồng bộ tài liệu Zalo** and select your `Documents\Zalo Received Files` folder to automatically index PDF, DOCX, XLSX, TXT, and image files.
3. **Manual Import:**
   - In **Dữ liệu**, click **Nhập hội thoại** to upload `.json`, `.jsonl`, or `.csv` chat exports (up to 64 MB).

## Using the App

- **Chat & Summaries:** Ask questions about your groups, upcoming reports, deadlines, or files. Answers render in rich Markdown with a collapsible **Source (N)** list at the bottom.
- **Knowledge Graph (Đồ thị):** Visualize connections between people, groups, topics, deadlines, and files.
- **Modes & History:** Switch between **Game** and **Chatbot** views, open **Nhật ký** (current thread log) or **Lịch sử** (past threads), or visit `/memory` for the standalone Personal Memory Vault.

## Deploy on a VPS (Docker Compose)

The repository includes a full Docker Compose stack (Next.js standalone frontend + FastAPI backend + Caddy reverse proxy with automatic HTTPS).

```bash
cp .env.docker.example .env
# Edit .env and set APP_PASSWORD, AUTH_SECRET, ZALO_VAULT_KEY, and SITE_ADDRESS
chmod +x deploy/deploy.sh
./deploy/deploy.sh
```

See [docs/deploy.md](docs/deploy.md) for detailed VPS setup, HTTPS configuration, `agy` CLI mounting, and backups.

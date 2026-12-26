# Hướng dẫn Deploy Tấm lên VPS bằng Docker Compose

Tài liệu này hướng dẫn triển khai toàn bộ hệ thống **Tấm** (Next.js frontend + FastAPI backend + SQLite/Zalo Vault + WebSocket + Caddy reverse proxy) lên VPS Linux với lớp bảo vệ mật khẩu cho 1 người dùng.

## Kiến trúc triển khai

```
Trình duyệt / Điện thoại
        │  HTTP (80) / HTTPS tự động (443)
        ▼
  ┌───────────┐
  │   Caddy   │  (Reverse proxy, TLS Let's Encrypt, WebSocket)
  └─────┬─────┘
        ├── /api/* và /ws/* ──▶ backend:8000 (FastAPI + SQLite + APScheduler + Telegram)
        └── /*              ──▶ frontend:3000 (Next.js standalone)
```

- **Cùng origin (same-origin)**: Caddy phục vụ cả giao diện và API trên cùng một địa chỉ nên cookie đăng nhập `HttpOnly` và WebSocket (`ws://` / `wss://`) hoạt động ổn định, không lỗi CORS.
- **Mã hóa kho Zalo trên Linux**: Thay cho Windows DPAPI, kho Zalo tự động dùng **AES-256-GCM** với khóa `ZALO_VAULT_KEY` trong `.env`.
- **Bảo mật 1 người dùng**: Khi đặt `APP_PASSWORD`, mọi API và WebSocket đều yêu cầu đăng nhập (có giới hạn số lần thử sai).

## Yêu cầu VPS

- Ubuntu 22.04 / 24.04 hoặc Debian 12 (x86_64 hoặc arm64)
- **Tối thiểu**: 1 vCPU, 1–2 GB RAM, 10 GB ổ cứng (khi để `INSTALL_ML=false`, dùng tìm kiếm vector n-gram + Edge TTS + nhận giọng nói trình duyệt)
- **Đề xuất nếu bật ML đầy đủ** (`INSTALL_ML=true` cho MiniLM + faster-whisper): 2 vCPU, 4 GB RAM trở lên
- Mở cổng `80` và `443` trên tường lửa (`ufw allow 80,443/tcp`)

## Bước 1: Cài Docker trên VPS

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"
# Đăng xuất rồi SSH lại để nhóm docker có hiệu lực
docker compose version
```

## Bước 2: Tải mã nguồn và tạo tệp `.env`

```bash
git clone https://github.com/manhchienkmagpt/ai_zalo_personal_assistant.git tam
cd tam
chmod +x deploy/deploy.sh
./deploy/deploy.sh
```

Lần chạy đầu tiên sẽ tự tạo `.env` từ `.env.docker.example` kèm `AUTH_SECRET` và `ZALO_VAULT_KEY` ngẫu nhiên. Mở `.env` để chỉnh các mục quan trọng:

```bash
nano .env
```

- `APP_PASSWORD`: Đặt mật khẩu mạnh để bảo vệ toàn bộ ứng dụng web.
- `SITE_ADDRESS`:
  - Nếu **có tên miền** (đã trỏ bản ghi `A` về IP VPS): đặt `SITE_ADDRESS=tam.yourdomain.com` và `COOKIE_SECURE=true`. Caddy sẽ tự động cấp và gia hạn HTTPS Let's Encrypt.
  - Nếu **chỉ dùng IP VPS** (chưa có tên miền): giữ `SITE_ADDRESS=:80` và `COOKIE_SECURE=false`. *(Lưu ý: tính năng micro / Gọi Tấm trên trình duyệt yêu cầu HTTPS hoặc `localhost`.)*

## Bước 3: Kết nối `agy` CLI (giữ nguyên nguồn AI cục bộ)

Vì ứng dụng gọi AI qua `agy` CLI:

1. Cài đặt Antigravity CLI (`agy`) trên VPS và đăng nhập:
   ```bash
   agy login
   which agy
   ```
2. Mở [docker-compose.yml](../docker-compose.yml), bỏ dấu `#` ở 2 dòng mount trong phần `backend -> volumes` và trỏ đúng đường dẫn `agy` cùng thư mục cấu hình đã đăng nhập trên VPS:
   ```yaml
   volumes:
     - tam_data:/app/data
     - /usr/local/bin/agy:/usr/local/bin/agy:ro
     - ${AGY_CONFIG_DIR:-/root/.gemini}:/root/.gemini
   ```
3. Đảm bảo trong `.env` có `AGY_ENABLED=true`. Nếu chưa đăng nhập `agy` trên VPS, đặt `AGY_ENABLED=false` để Tấm chạy ở chế độ tra cứu cục bộ.

## Bước 4: Khởi chạy

```bash
./deploy/deploy.sh
```

Kiểm tra trạng thái và nhật ký:

```bash
docker compose ps
docker compose logs -f backend
```

Mở trình duyệt vào `https://tam.yourdomain.com` (hoặc `http://<IP_VPS>`), nhập `APP_PASSWORD` để bắt đầu sử dụng.

## Bước 5: Cập nhật và sao lưu

### Cập nhật mã nguồn mới

```bash
git pull
./deploy/deploy.sh
```

### Sao lưu toàn bộ dữ liệu (SQLite + Zalo Vault + tài liệu)

Dữ liệu nằm trong Docker volume `tam_data` (`/app/data` trong container `backend`). Sao lưu nhanh:

```bash
docker run --rm -v tam_tam_data:/data -v "$(pwd)":/backup alpine \
  tar czf "/backup/tam-data-$(date +%F).tar.gz" -C /data .
```

> **Quan trọng:** Lưu giữ an toàn giá trị `ZALO_VAULT_KEY` trong `.env`. Nếu mất khóa này, dữ liệu đã mã hóa trong kho Zalo sẽ không giải mã được.

## Ghi chú về Zalo Web Extension

Extension trong thư mục `zalo-extension/` mặc định gửi tin nhắn tới `http://127.0.0.1:8000`. Nếu muốn đồng bộ trực tiếp từ trình duyệt trên máy cá nhân lên VPS:

1. Cập nhật URL đích trong `zalo-extension/worker.js`, `zalo-extension/popup.html` và `host_permissions` trong `zalo-extension/manifest.json` sang tên miền HTTPS của VPS (vd: `https://tam.yourdomain.com/*`).
2. Tải lại extension trong `chrome://extensions` và ghép nối lại bằng mã ghép nối từ mục **Dữ liệu Zalo**.

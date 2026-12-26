#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v docker >/dev/null 2>&1; then
  echo "Lỗi: Chưa cài Docker. Cài đặt tại https://docs.docker.com/engine/install/" >&2
  exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "Lỗi: Chưa có plugin 'docker compose' (Docker Compose v2)." >&2
  exit 1
fi

gen_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c "import secrets; print(secrets.token_hex(32))"
  else
    head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

if [ ! -f .env ]; then
  cp .env.docker.example .env
  AUTH_SECRET_VAL="$(gen_secret)"
  VAULT_KEY_VAL="$(gen_secret)"
  sed -i.bak "s|^AUTH_SECRET=.*|AUTH_SECRET=${AUTH_SECRET_VAL}|" .env
  sed -i.bak "s|^ZALO_VAULT_KEY=.*|ZALO_VAULT_KEY=${VAULT_KEY_VAL}|" .env
  rm -f .env.bak
  chmod 600 .env
  echo "Đã tạo .env mới với AUTH_SECRET và ZALO_VAULT_KEY ngẫu nhiên."
  echo "Hãy mở .env để đặt APP_PASSWORD (và SITE_ADDRESS nếu có tên miền), rồi chạy lại ./deploy/deploy.sh"
  exit 0
fi

if grep -q '^APP_PASSWORD=change-me-to-a-strong-password$' .env; then
  echo "Lỗi: Bạn chưa đổi APP_PASSWORD mặc định trong .env." >&2
  exit 1
fi

if grep -q '^ZALO_VAULT_KEY=$' .env; then
  VAULT_KEY_VAL="$(gen_secret)"
  sed -i.bak "s|^ZALO_VAULT_KEY=.*|ZALO_VAULT_KEY=${VAULT_KEY_VAL}|" .env
  rm -f .env.bak
  echo "Đã tự sinh ZALO_VAULT_KEY trong .env."
fi

if grep -q '^AUTH_SECRET=$' .env; then
  AUTH_SECRET_VAL="$(gen_secret)"
  sed -i.bak "s|^AUTH_SECRET=.*|AUTH_SECRET=${AUTH_SECRET_VAL}|" .env
  rm -f .env.bak
  echo "Đã tự sinh AUTH_SECRET trong .env."
fi

echo "Đang build và khởi chạy Tấm bằng Docker Compose..."
docker compose up -d --build --remove-orphans

echo "Đang kiểm tra trạng thái backend..."
for i in $(seq 1 30); do
  if docker compose exec -T backend curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    echo "Triển khai thành công!"
    docker compose ps
    exit 0
  fi
  sleep 2
done

echo "Cảnh báo: Backend khởi động lâu hơn dự kiến. Xem log bằng: docker compose logs -f backend" >&2
docker compose ps
exit 1

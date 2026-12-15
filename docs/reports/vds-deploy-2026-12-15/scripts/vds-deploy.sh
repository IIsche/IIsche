#!/usr/bin/env bash
# Деплой IIsche (ветка PR #37) на VDS: Agent API :8001, Shop API :8000, Frontend :5173
# Запуск: sudo bash deploy-vds.sh   (ключ Cloud.ru предварительно положить в /etc/iische/agent.env)
set -euo pipefail

REPO_URL="https://github.com/IIsche/IIsche.git"
APP_DIR="/opt/iische"
PR_REF="26ccb8d7c73e77c686a97acccf994e46ef0a2935"  # head PR #37
PY="python3.12"

echo "==> OS:"
head -3 /etc/os-release || true

# --- базовые пакеты ---
if command -v apt-get >/dev/null; then
  apt-get update -y
  apt-get install -y git curl ca-certificates
elif command -v dnf >/dev/null; then
  dnf install -y git curl ca-certificates
else
  echo "Неподдерживаемый пакетный менеджер"; exit 1
fi

# --- Python 3.12 ---
if ! command -v "$PY" >/dev/null; then
  echo "==> Ставлю Python 3.12"
  if command -v apt-get >/dev/null; then
    apt-get install -y "$PY" "${PY}-venv" || {
      apt-get install -y software-properties-common
      add-apt-repository -y ppa:deadsnakes/ppa
      apt-get update -y
      apt-get install -y "$PY" "${PY}-venv"
    }
  else
    dnf install -y python3.12 || { echo "Нужен Python 3.12"; exit 1; }
  fi
fi
"$PY" --version

# --- Node.js 22 ---
need_node=1
if command -v node >/dev/null; then
  major=$(node -v | sed 's/v\([0-9]*\).*/\1/')
  [ "$major" -ge 20 ] && need_node=0
fi
if [ "$need_node" -eq 1 ]; then
  echo "==> Ставлю Node.js 22"
  if command -v apt-get >/dev/null; then
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
    apt-get install -y nodejs
  else
    dnf install -y nodejs
  fi
fi
node -v; npm -v

# --- репозиторий ---
echo "==> Клонирую репозиторий"
[ -d "$APP_DIR/.git" ] || git clone "$REPO_URL" "$APP_DIR"
cd "$APP_DIR"
git fetch origin pull/37/head:pr-37 || true
git checkout "$PR_REF"
git log --oneline -3

# --- Python-окружение ---
echo "==> Python venv + зависимости"
"$PY" -m venv .venv
./.venv/bin/pip install -q --upgrade pip
./.venv/bin/pip install -q -r requirements.txt

# --- frontend ---
echo "==> npm ci (site)"
( cd site && npm ci --no-audit --no-fund )

mkdir -p "$APP_DIR/data" /etc/iische

# --- systemd: Agent API ---
cat >/etc/systemd/system/iische-agent.service <<EOF
[Unit]
Description=IIsche Agent API (LLM Agent)
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR
EnvironmentFile=/etc/iische/agent.env
ExecStart=$APP_DIR/.venv/bin/python -m uvicorn backend.agent.service:app --host 127.0.0.1 --port 8001
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

# --- systemd: Shop API ---
cat >/etc/systemd/system/iische-shop.service <<EOF
[Unit]
Description=IIsche Shop API (FastAPI)
After=network.target iische-agent.service

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR
Environment=AGENT_BASE_URL=http://127.0.0.1:8001
Environment=AGENT_TIMEOUT_SECONDS=30
Environment=SHOP_DATABASE_URL=sqlite:///$APP_DIR/data/shop.db
Environment=CLAIMS_DB_PATH=$APP_DIR/data/claims.sqlite3
Environment=AGENT_DB_PATH=$APP_DIR/data/agent.sqlite
ExecStart=$APP_DIR/.venv/bin/python -m uvicorn backend.shop.main:create_app --factory --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

# --- systemd: Frontend (vite dev с прокси /api/v1 -> 8000) ---
cat >/etc/systemd/system/iische-frontend.service <<EOF
[Unit]
Description=IIsche Frontend (vite dev)
After=network.target iische-shop.service

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR/site
Environment=SHOP_API_ORIGIN=http://127.0.0.1:8000
ExecStart=/usr/bin/npm run dev -- --host 0.0.0.0 --port 5173
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now iische-agent iische-shop iische-frontend

# --- firewall ---
if command -v ufw >/dev/null; then
  ufw allow 8000/tcp || true
  ufw allow 5173/tcp || true
  ufw status || true
elif command -v firewall-cmd >/dev/null; then
  firewall-cmd --permanent --add-port=8000/tcp || true
  firewall-cmd --permanent --add-port=5173/tcp || true
  firewall-cmd --reload || true
fi

echo "==> Сервисы:"
systemctl --no-pager --full status iische-agent iische-shop iische-frontend | grep -E 'Active:|●' || true

echo "==> Smoke-check:"
sleep 3
curl -fsS http://127.0.0.1:8001/health && echo
curl -fsS http://127.0.0.1:8000/api/v1/health && echo
curl -fsS -o /dev/null -w 'frontend HTTP %{http_code}\n' http://127.0.0.1:5173/
echo "DEPLOY OK"

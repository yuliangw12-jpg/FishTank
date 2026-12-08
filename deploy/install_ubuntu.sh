#!/usr/bin/env bash
# FishTank (鱼缸) Cloud Relay & Admin Console - Ubuntu 22.04/24.04 & Alibaba Cloud Linux 3 Deploy Script
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${APP_DIR}/data"
TOKEN_FILE="${DATA_DIR}/admin_token.txt"
SERVICE_NAME="cyberpond-server"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

echo "=== [1/6] Checking OS and installing base dependencies ==="
if [[ $EUID -ne 0 ]]; then
  echo "Please run this script with sudo: sudo bash deploy/install_ubuntu.sh"
  exit 1
fi

if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]] && id -u "${SUDO_USER}" >/dev/null 2>&1; then
  RUN_USER="${SUDO_USER}"
elif id -u cyberpond >/dev/null 2>&1; then
  RUN_USER="cyberpond"
elif command -v useradd >/dev/null 2>&1; then
  mkdir -p "${DATA_DIR}"
  useradd --system --create-home --home-dir "${DATA_DIR}/.home" --shell /usr/sbin/nologin cyberpond || true
  if id -u cyberpond >/dev/null 2>&1; then
    RUN_USER="cyberpond"
  else
    RUN_USER="$(id -un)"
  fi
else
  RUN_USER="$(id -un)"
fi
RUN_GROUP="$(id -gn "${RUN_USER}")"

if command -v apt-get >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y curl ca-certificates tar gzip python3 python3-venv python3-pip ufw
elif command -v dnf >/dev/null 2>&1; then
  dnf install -y curl ca-certificates tar gzip python3
elif command -v yum >/dev/null 2>&1; then
  yum install -y curl ca-certificates tar gzip python3
else
  echo "Unsupported package manager (expected apt-get, dnf, or yum)."
  exit 1
fi

echo "=== [2/6] Configuring 2 GiB swap guard (if none active) ==="
if [[ -z "$(swapon --show --noheadings 2>/dev/null || true)" ]] && [[ ! -f /swapfile ]]; then
  fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  if ! grep -q '^/swapfile ' /etc/fstab 2>/dev/null; then
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
  fi
fi
swapon --show || true

echo "=== [3/6] Creating Python virtual environment in ${APP_DIR}/.venv ==="
mkdir -p "${DATA_DIR}"
chown -R "${RUN_USER}:${RUN_GROUP}" "${APP_DIR}"

if [[ ! -s "${TOKEN_FILE}" ]]; then
  TOKEN_GEN="$(python3 -c 'import secrets; print("adm_" + secrets.token_urlsafe(24))')"
  printf '%s\n' "${TOKEN_GEN}" > "${TOKEN_FILE}"
fi
chown "${RUN_USER}:${RUN_GROUP}" "${TOKEN_FILE}"
chmod 600 "${TOKEN_FILE}"

cd "${APP_DIR}"
PY_OK="$(python3 -c 'import sys; print(1 if sys.version_info >= (3, 10) else 0)' 2>/dev/null || echo 0)"
if [[ "${PY_OK}" == "1" ]]; then
  rm -rf "${APP_DIR}/.venv"
  sudo -H -u "${RUN_USER}" python3 -m venv "${APP_DIR}/.venv"
  sudo -H -u "${RUN_USER}" "${APP_DIR}/.venv/bin/pip" install --upgrade pip \
    -i https://mirrors.aliyun.com/pypi/simple/ || sudo -H -u "${RUN_USER}" "${APP_DIR}/.venv/bin/pip" install --upgrade pip
  sudo -H -u "${RUN_USER}" "${APP_DIR}/.venv/bin/pip" install \
    "fastapi>=0.115.0" \
    "uvicorn[standard]>=0.32.0" \
    "websockets>=13.0" \
    "httpx>=0.27.0" \
    "pydantic>=2.9.0" \
    -i https://mirrors.aliyun.com/pypi/simple/ || sudo -H -u "${RUN_USER}" "${APP_DIR}/.venv/bin/pip" install \
    "fastapi>=0.115.0" \
    "uvicorn[standard]>=0.32.0" \
    "websockets>=13.0" \
    "httpx>=0.27.0" \
    "pydantic>=2.9.0"
else
  if ! command -v uv >/dev/null 2>&1 && [[ ! -x /usr/local/bin/uv ]]; then
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="/usr/local/bin" sh
  fi
  UV_BIN="$(command -v uv || echo /usr/local/bin/uv)"
  sudo -H -u "${RUN_USER}" "${UV_BIN}" sync --python 3.12 --no-dev || sudo -H -u "${RUN_USER}" "${UV_BIN}" sync --python 3.12
fi

UVICORN_BIN="${APP_DIR}/.venv/bin/uvicorn"
if [[ ! -x "${UVICORN_BIN}" ]]; then
  echo "Failed to find uvicorn at ${UVICORN_BIN}"
  exit 1
fi
EXEC_CMD="${UVICORN_BIN} server.app:app --host 0.0.0.0 --port 8765"

echo "=== [4/6] Configuring Ubuntu UFW host firewall ==="
if command -v ufw >/dev/null 2>&1; then
  ufw allow 22/tcp
  ufw allow 8765/tcp
  ufw allow 80/tcp
  ufw allow 443/tcp
  ufw --force enable
  ufw status verbose
fi

echo "=== [5/6] Creating systemd unit ${SERVICE_FILE} ==="
cat > "${SERVICE_FILE}" <<EOF
[Unit]
Description=FishTank Cloud Relay & Admin Server (FastAPI + WebSocket)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${RUN_USER}
WorkingDirectory=${APP_DIR}
Environment=PYTHONUNBUFFERED=1
Environment=CYBERPOND_HOST=0.0.0.0
Environment=CYBERPOND_PORT=8765
Environment=CYBERPOND_DB_PATH=${DATA_DIR}/cyberpond.db
ExecStart=${EXEC_CMD}
Restart=always
RestartSec=3
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
EOF

echo "=== [6/6] Enabling and starting ${SERVICE_NAME} ==="
systemctl daemon-reload
systemctl enable "${SERVICE_NAME}"
systemctl restart "${SERVICE_NAME}"

for _ in $(seq 1 30); do
  if curl -fsSL http://127.0.0.1:8765/api/server/health >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

systemctl status "${SERVICE_NAME}" --no-pager || true
curl -fsSL http://127.0.0.1:8765/api/server/health || true

PUBLIC_IP="$(curl -fsSL --max-time 2 https://checkip.amazonaws.com 2>/dev/null || hostname -I | awk '{print $1}' || echo '<YOUR_SERVER_IP>')"

echo ""
echo "=========================================="
echo " FishTank Cloud Relay & Admin Console Up!"
echo "=========================================="
echo "WebSocket endpoint : ws://${PUBLIC_IP}:8765/ws/pond"
echo "Health check       : http://${PUBLIC_IP}:8765/api/server/health"
echo "Admin Console URL  : http://${PUBLIC_IP}:8765/admin"
echo "Admin Token file   : ${TOKEN_FILE}"
echo "Read Admin Token   : sudo cat ${TOKEN_FILE}"
echo "Logs               : journalctl -u ${SERVICE_NAME} -f"

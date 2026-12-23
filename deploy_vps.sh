#!/usr/bin/env bash
# AetherWeave Public VPS One-Click Genesis Seed Node Installer (Ubuntu / Debian)
# Usage:
#   curl -sSL https://raw.githubusercontent.com/pq-mesh/aetherweave/main/deploy_vps.sh | bash -s -- <YOUR_PUBLIC_ATN_ADDRESS>

set -euo pipefail

REWARD_ADDR="${1:-}"
INSTALL_DIR="/opt/aetherweave"

echo "========================================================================"
echo " AetherWeave & Aetheron (ATN) — Public Genesis Seed Node Auto-Deploy"
echo "========================================================================"

if ! command -v git >/dev/null 2>&1; then
  echo "[1/5] Installing git & curl..."
  apt-get update -y && apt-get install -y git curl ca-certificates
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "[2/5] Installing Docker..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable docker || true
  systemctl start docker || true
else
  echo "[2/5] Docker already installed."
fi

echo "[3/5] Cloning / updating pq-mesh/aetherweave into ${INSTALL_DIR}..."
if [ -d "${INSTALL_DIR}/.git" ]; then
  cd "${INSTALL_DIR}" && git pull origin main
else
  git clone https://github.com/pq-mesh/aetherweave.git "${INSTALL_DIR}"
  cd "${INSTALL_DIR}"
fi

if [ -n "${REWARD_ADDR}" ]; then
  echo "AETHERWEAVE_REWARD_ADDRESS=${REWARD_ADDR}" > "${INSTALL_DIR}/.env"
  echo "[4/5] Bound Public Cold-Wallet Reward Address: ${REWARD_ADDR}"
else
  echo "[4/5] No reward address passed; nodes will use default node IDs."
fi

if command -v ufw >/dev/null 2>&1; then
  ufw allow 19001/tcp || true
  ufw allow 19002/tcp || true
  ufw allow 19003/tcp || true
fi

echo "[5/5] Building & starting 3-node Genesis Seed Cluster (Docker Compose)..."
docker compose up -d --build

PUB_IP=$(curl -s --max-time 4 https://api.ipify.org || hostname -I | awk '{print $1}')
echo "========================================================================"
echo " SUCCESS! AetherWeave Genesis Seed Nodes are LIVE!"
echo "   Seed Node 0 : tcp://${PUB_IP}:19001"
echo "   Seed Node 1 : tcp://${PUB_IP}:19002"
echo "   Seed Node 2 : tcp://${PUB_IP}:19003"
echo "   Reward Addr : ${REWARD_ADDR:-default}"
echo " Check logs with: cd ${INSTALL_DIR} && docker compose logs -f"
echo "========================================================================"

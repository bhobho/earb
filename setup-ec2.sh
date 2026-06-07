#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# EARB EC2 Setup Script
# Run once after cloning on EC2:  bash setup-ec2.sh
# ─────────────────────────────────────────────────────────────────────────────
set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log()  { echo -e "${GREEN}✓ $1${NC}"; }
warn() { echo -e "${YELLOW}⚠ $1${NC}"; }
err()  { echo -e "${RED}✗ $1${NC}"; exit 1; }

echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║     EARB — EC2 Setup                        ║"
echo "╚══════════════════════════════════════════════╝"
echo ""

# ── Detect EC2 public IP ──────────────────────────────────────────────────────
PUBLIC_IP=$(curl -s --max-time 5 http://checkip.amazonaws.com 2>/dev/null || \
            curl -s --max-time 5 http://ifconfig.me 2>/dev/null || \
            echo "")

if [ -z "$PUBLIC_IP" ]; then
  warn "Could not auto-detect public IP."
  read -p "Enter your EC2 public IP: " PUBLIC_IP
fi

log "EC2 Public IP: $PUBLIC_IP"

# ── Set up .env ───────────────────────────────────────────────────────────────
if [ ! -f ".env" ]; then
  cp .env.ec2 .env
  log "Created .env from .env.ec2"
else
  warn ".env already exists — updating PUBLIC_BASE_URL only"
fi

sed -i "s|PUBLIC_BASE_URL=.*|PUBLIC_BASE_URL=http://$PUBLIC_IP:8100|" .env
log "Set PUBLIC_BASE_URL=http://$PUBLIC_IP:8100"

# ── Inject EC2 IP into docker-compose.ec2.yml ─────────────────────────────────
sed -i "s/YOUR_EC2_IP/$PUBLIC_IP/g" docker-compose.ec2.yml
log "Updated docker-compose.ec2.yml with EC2 IP"

# ── Ollama: bind to all interfaces ───────────────────────────────────────────
if command -v ollama &>/dev/null; then
  sudo mkdir -p /etc/systemd/system/ollama.service.d
  sudo tee /etc/systemd/system/ollama.service.d/override.conf > /dev/null <<EOF
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
EOF
  sudo systemctl daemon-reload
  sudo systemctl restart ollama
  sleep 3

  # Verify
  if ss -tlnp | grep -q "0.0.0.0:11434"; then
    log "Ollama binding to 0.0.0.0:11434"
  else
    warn "Ollama may not be bound to 0.0.0.0 — check: ss -tlnp | grep 11434"
  fi
else
  warn "Ollama not found. Install with: curl -fsSL https://ollama.com/install.sh | sh"
fi

# ── Python venv ───────────────────────────────────────────────────────────────
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
  log "Created Python venv"
fi

source .venv/bin/activate
pip install -e . -q
log "Python dependencies installed"

# ── Initialise database ───────────────────────────────────────────────────────
python -c "
from app.db.session import engine
from app.db.models import Base
Base.metadata.create_all(bind=engine)
" && log "Database initialised"

# ── systemd service for EARB ──────────────────────────────────────────────────
EARB_DIR=$(pwd)

sudo tee /etc/systemd/system/earb.service > /dev/null <<EOF
[Unit]
Description=EARB Multi-Agent Architecture Review Board
After=network.target ollama.service

[Service]
Type=simple
User=$USER
WorkingDirectory=$EARB_DIR
Environment="PATH=$EARB_DIR/.venv/bin:/usr/local/bin:/usr/bin:/bin"
EnvironmentFile=$EARB_DIR/.env
ExecStart=$EARB_DIR/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8100
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable earb
sudo systemctl restart earb
sleep 3

if sudo systemctl is-active --quiet earb; then
  log "EARB systemd service started"
else
  warn "EARB service may have failed — check: sudo journalctl -u earb -n 20"
fi

# ── Docker services ───────────────────────────────────────────────────────────
if command -v docker &>/dev/null; then
  docker compose up -d wiki-db
  sleep 10
  docker compose -f docker-compose.yml -f docker-compose.ec2.yml up -d wiki n8n
  sleep 10
  log "Docker services started (n8n + Wiki.js)"
else
  warn "Docker not found — skipping n8n and Wiki.js"
fi

# ── Summary ───────────────────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║     Setup Complete!                         ║"
echo "╚══════════════════════════════════════════════╝"
echo ""
echo "  EARB Dashboard   → http://$PUBLIC_IP:8100"
echo "  n8n Workflows    → http://$PUBLIC_IP:5678"
echo "  Wiki.js          → http://$PUBLIC_IP:3090"
echo ""
echo "  Verify health:   curl http://localhost:8100/health"
echo "  EARB logs:       sudo journalctl -u earb -f"
echo "  Docker logs:     docker compose logs -f"
echo ""
echo "  Ollama models still needed:"
echo "    ollama pull qwen2.5:7b"
echo "    ollama pull qwen2.5:3b"
echo ""

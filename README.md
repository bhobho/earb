# EARB — Enterprise Architecture Review Board

> **AI-powered architecture governance. Four specialist agents. One decision. Minutes, not weeks.**

EARB is a production-ready multi-agent system that automatically reviews architecture proposals through parallel AI specialist agents (Security, Cost, Platform, Compliance), produces weighted verdicts, and triggers post-decision integrations via n8n.

---

## What It Does

A proposing team submits an architecture change — e.g. "Migrate from RabbitMQ to Kafka". Within minutes, four AI agents analyse it in parallel, each from their specialist perspective. A coordinator agent synthesises their outputs into a final decision:

| Decision | Trigger |
|---|---|
| ✅ **APPROVE** | Weighted score ≥ 0.6, no hard rejects |
| ⚠️ **CONDITIONAL_APPROVAL** | Score 0.3–0.6, or conditions needed |
| ❌ **REJECT** | Security/Compliance hard reject, or score < 0.3 |

**Hard rules override everything:** if the Security or Compliance agent returns REJECT, the proposal is always rejected — the LLM cannot override it.

---

## Architecture

```
User Browser
    │  POST /api/proposals
    ▼
FastAPI → Workflow Engine (State Machine)
    │  asyncio.create_task()
    ▼
Coordinator Agent  ← asyncio.gather() dispatches all 4 in parallel
    ├── Security Agent      (35% weight) → search_confluence → Ollama LLM
    ├── Cost Agent          (20% weight) → Ollama LLM
    ├── Platform Agent      (15% weight) → search_confluence → Ollama LLM
    └── Compliance Agent    (30% weight) → search_confluence → Ollama LLM
    │
    ▼  Weighted scoring + LLM synthesis + hard rules
    ▼
Tool Registry (MCP-style)
    ├── store_decision   → SQLite
    └── n8n_fanout       → POST /webhook/earb-decision
                              ├── Wiki.js page (decision record)
                              └── Issue tracking stub (pluggable)
    │
    ▼  SSE stream pushes progress to browser in real time
```

### Key Design Principles

- **Tool abstraction** — Agents never call APIs directly. All integrations go through the Tool Registry (logged, timed, auditable)
- **n8n as integration layer** — Post-decision fan-out handled by n8n workflows, not Python code. Swap integrations without redeployment
- **Fault-tolerant parallel execution** — `asyncio.gather(return_exceptions=True)` means one failing agent doesn't cancel the review
- **Budget-aware model degradation** — At 95% budget, silently switches to fallback model. Agents don't know or care
- **Full audit trail** — Every agent output, tool call, and A2A message is persisted to SQLite

---

## Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI + Uvicorn |
| LLM | Ollama (qwen2.5:7b local) |
| Database | SQLite (default) / PostgreSQL |
| Agent coordination | Python asyncio |
| Integration workflows | n8n (self-hosted) |
| Documentation | Wiki.js (self-hosted) |
| Frontend | Alpine.js + Tailwind CSS (CDN, no build step) |

---

## Running Locally

### Prerequisites

- Python 3.11+
- [Ollama](https://ollama.com) installed
- Docker (optional, for n8n + Wiki.js)

### Step 1 — Install dependencies

```bash
git clone https://github.com/YOUR_USERNAME/earb.git
cd earb

python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### Step 2 — Configure environment

```bash
cp .env.example .env
# Default settings work for local dev — no changes needed to start
```

### Step 3 — Start Ollama

```bash
# Terminal 1
ollama serve

# Pull models (one-time, ~6GB total)
ollama pull qwen2.5:7b    # primary model
ollama pull qwen2.5:3b    # fallback model
```

### Step 4 — Initialise database

```bash
python -c "
from app.db.session import engine
from app.db.models import Base
Base.metadata.create_all(bind=engine)
print('Database ready')
"
```

### Step 5 — Start EARB

```bash
# Terminal 2
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8100 --reload
```

### Step 6 — (Optional) Start n8n + Wiki.js

```bash
# Terminal 3
docker compose up -d n8n wiki wiki-db

# Import the workflow
# 1. Open http://localhost:5678
# 2. Sign up / log in
# 3. Workflows → Import from file → n8n/earb_workflow.json
# 4. Activate the workflow

# Enable n8n in .env
# N8N_ENABLED=true
```

### Open in browser

| URL | Page |
|---|---|
| `http://localhost:8100` | Dashboard |
| `http://localhost:8100/ui/submit` | Submit a proposal |
| `http://localhost:8100/ui/proposals` | All proposals |
| `http://localhost:8100/ui/analytics` | Analytics + geolocation |
| `http://localhost:8100/ui/architecture` | System architecture |
| `http://localhost:8100/ui/api-docs` | API documentation |
| `http://localhost:5678` | n8n workflow editor |
| `http://localhost:3090` | Wiki.js |

### Quick test (API)

```bash
# Submit a proposal
PROPOSAL=$(curl -s -X POST http://localhost:8100/api/proposals \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Kafka Migration — Replace RabbitMQ with Apache Kafka",
    "description": "Migrate event streaming from RabbitMQ 3.12 to Apache Kafka 3.6 on Kubernetes. Targets 50,000 TPS with Schema Registry, Kafka Connect for CDC pipelines, and mTLS between brokers.",
    "proposer": "platform-team",
    "tags": ["kafka", "messaging", "kubernetes", "migration"]
  }')

echo $PROPOSAL | python3 -m json.tool

# Extract proposal ID
ID=$(echo $PROPOSAL | python3 -c "import sys,json; print(json.load(sys.stdin)['proposal_id'])")

# Stream live progress
curl -N http://localhost:8100/api/proposals/$ID/stream
```

---

## Running on EC2 (Ubuntu)

### Step 1 — Provision EC2

- **Instance type**: t3.medium minimum (t3.large recommended for Ollama)
- **OS**: Ubuntu 22.04 LTS
- **Storage**: 30GB+ (Ollama models ~6GB)
- **Security Group**: Open ports 8100, 5678, 3090

### Step 2 — Install Docker

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y ca-certificates curl gnupg

sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

sudo usermod -aG docker ubuntu
newgrp docker
sudo systemctl enable docker
```

### Step 3 — Install Ollama

```bash
curl -fsSL https://ollama.com/install.sh | sh

# Bind to all interfaces (required for Docker containers to reach it)
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo tee /etc/systemd/system/ollama.service.d/override.conf <<EOF
[Service]
Environment="OLLAMA_HOST=0.0.0.0:11434"
EOF

sudo systemctl daemon-reload
sudo systemctl enable ollama
sudo systemctl restart ollama

# Verify
ss -tlnp | grep 11434   # must show 0.0.0.0:11434

# Pull models
ollama pull qwen2.5:7b
ollama pull qwen2.5:3b
```

### Step 4 — Deploy EARB

```bash
git clone https://github.com/YOUR_USERNAME/earb.git
cd earb

# Configure for EC2
cp .env.ec2 .env

# Replace YOUR_EC2_IP automatically
PUBLIC_IP=$(curl -s http://checkip.amazonaws.com)
sed -i "s/YOUR_EC2_IP/$PUBLIC_IP/g" .env

# Verify
cat .env | grep PUBLIC_BASE_URL
```

### Step 5 — Start services

```bash
cd ~/earb

# Databases first
docker compose up -d wiki-db n8n
sleep 15

# EARB (builds from Dockerfile)
docker compose up -d earb

# Optional: Wiki.js
docker compose up -d wiki
sleep 20

# Check everything
docker compose ps
curl http://localhost:8100/health
```

### Step 6 — Access from browser

Replace `YOUR_EC2_IP` with your instance's public IP:

```
http://YOUR_EC2_IP:8100       ← EARB dashboard
http://YOUR_EC2_IP:5678       ← n8n
http://YOUR_EC2_IP:3090       ← Wiki.js
```

### Key EC2 vs Local differences

| Setting | Local | EC2 |
|---|---|---|
| Ollama URL | `localhost:11434` | `host.docker.internal:11434` |
| n8n webhook | `localhost:5678` | `http://n8n:5678` (Docker DNS) |
| Service URLs | `localhost` | Docker service names |
| Public URL | `http://localhost:8100` | `http://YOUR_EC2_IP:8100` |

> Docker containers on EC2 communicate via Docker service names (`n8n`, `wiki`) — not `localhost`. The `extra_hosts: host.docker.internal:host-gateway` in `docker-compose.yml` maps `host.docker.internal` to the EC2 host so containers can reach Ollama.

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/proposals` | Submit a proposal for review |
| `GET` | `/api/proposals` | List all proposals |
| `GET` | `/api/proposals/{id}` | Full detail — decision, agent outputs, tool calls |
| `GET` | `/api/proposals/{id}/stream` | SSE real-time agent progress |
| `GET` | `/api/proposals/{id}/issues` | Action items linked to proposal |
| `GET` | `/api/analytics/summary` | Decision distribution, agent stats |
| `GET` | `/api/analytics/geo` | Geolocation breakdown of submissions |
| `GET` | `/health` | Service health check |

---

## n8n Workflow

EARB ships with a pre-built n8n workflow (`n8n/earb_workflow.json`) that:

1. Receives the EARB decision via webhook (`POST /webhook/earb-decision`)
2. Creates a Wiki.js documentation page for every decision
3. Returns a stubbed issue tracking response (ready to swap for Jira, Linear, GitHub Issues, etc.)

**Import steps:**
1. Open `http://localhost:5678`
2. Create account → Workflows → Import from file
3. Select `n8n/earb_workflow.json`
4. Activate the workflow

**To connect a real issue tracker**, replace the `Issue Tracking Stub` node in n8n with an HTTP Request node pointing to your tracker's API — no Python code changes needed.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint |
| `PRIMARY_MODEL` | `qwen2.5:7b` | Main LLM model |
| `FALLBACK_MODEL` | `qwen2.5:3b` | Budget-degraded fallback |
| `N8N_ENABLED` | `false` | Enable n8n integration |
| `N8N_WEBHOOK_URL` | `http://localhost:5678/webhook/earb-decision` | n8n webhook |
| `WIKI_BASE_URL` | `http://localhost:3090` | Wiki.js URL |
| `WIKI_API_TOKEN` | _(empty)_ | Wiki.js API token |
| `PUBLIC_BASE_URL` | `http://localhost:8100` | Used in links sent to external systems |
| `DATABASE_URL` | `sqlite:///./earb.db` | SQLite default, PostgreSQL supported |
| `USE_STUB_INTEGRATIONS` | `true` | Use stub responses for external APIs |

---

## Project Structure

```
earb/
├── app/
│   ├── agents/          # Coordinator + 4 specialist agents
│   │   ├── coordinator.py
│   │   ├── security.py
│   │   ├── cost_agent.py
│   │   ├── platform.py
│   │   └── compliance.py
│   ├── api/             # FastAPI routers
│   │   ├── proposals.py
│   │   ├── analytics.py
│   │   └── web.py       # Jinja2 UI routes
│   ├── db/              # SQLAlchemy models + session
│   ├── llm/             # Ollama JSON-RPC client
│   ├── messaging/       # A2A message bus
│   ├── tools/           # Tool registry + implementations
│   │   ├── registry.py
│   │   ├── confluence.py  # search_confluence (standards lookup)
│   │   ├── storage.py     # store_decision (SQLite)
│   │   └── n8n.py         # n8n_fanout + n8n_fetch_issues
│   ├── tracking/        # Cost tracker + budget enforcement
│   ├── workflow/        # State machine + schemas
│   ├── templates/       # Jinja2 HTML templates
│   └── main.py          # FastAPI app factory
├── n8n/
│   └── earb_workflow.json   # Importable n8n workflow
├── docker-compose.yml
├── .env.example
├── .env.ec2
└── pyproject.toml
```

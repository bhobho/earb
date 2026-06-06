# EARB Setup Guide

## Option A — Local Python (fastest)

```bash
# 1. Clone / enter directory
cd /Users/neerajpandey/Dev/cc/earb

# 2. Create venv and install
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 3. Copy env file
cp .env.example .env

# 4. Start Ollama (separate terminal)
ollama serve
ollama pull qwen2.5:7b        # primary model (~4GB)
ollama pull qwen2.5:3b        # fallback model (~2GB)

# 5. Start EARB
uvicorn app.main:app --host 0.0.0.0 --port 8100 --reload

# 6. Open docs
open http://localhost:8100/docs
```

## Option B — Docker

```bash
# 1. Start all services
docker compose up -d

# 2. Check logs
docker compose logs -f earb

# 3. Open docs
open http://localhost:8100/docs
```

## Demo: Kafka Migration Review

```bash
curl -s -X POST http://localhost:8100/api/proposals \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Kafka Migration — Replace RabbitMQ with Apache Kafka",
    "description": "Migrate event streaming from RabbitMQ to Apache Kafka to support 10x throughput. Stack: Kafka 3.6 on Kubernetes, Schema Registry, Kafka Connect for CDC pipelines.",
    "proposer": "platform-team",
    "tags": ["kafka", "messaging", "kubernetes", "migration"],
    "metadata": {"current_system": "RabbitMQ 3.12", "target_tps": 50000},
    "budget_usd": 0.50
  }' | python3 -m json.tool
```

Copy the `proposal_id` from the response, then stream progress:

```bash
curl -N http://localhost:8100/api/proposals/{proposal_id}/stream
```

Or poll for status:

```bash
curl -s http://localhost:8100/api/proposals/{proposal_id} | python3 -m json.tool
```

## API Endpoints

| Method | Endpoint                          | Description                  |
|--------|-----------------------------------|------------------------------|
| POST   | /api/proposals                    | Submit proposal               |
| GET    | /api/proposals                    | List all proposals            |
| GET    | /api/proposals/{id}               | Full proposal + agent outputs |
| GET    | /api/proposals/{id}/stream        | SSE real-time progress        |
| GET    | /api/analytics/summary            | Platform-wide analytics       |
| GET    | /api/analytics/proposals/{id}/cost| Cost breakdown per proposal   |
| GET    | /api/analytics/budget-health      | Budget health overview        |
| GET    | /health                           | Health check                  |
| GET    | /docs                             | Swagger UI                    |

"""EARB Platform — settings loaded from environment / .env file."""
from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Core
    env: str = "development"
    database_url: str = "sqlite:///./earb.db"
    log_level: str = "INFO"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    primary_model: str = "qwen2.5:7b"
    fallback_model: str = "qwen2.5:3b"

    # Budget
    default_budget_usd: float = 0.50
    budget_warning_threshold: float = 0.80   # fraction — 80% of budget

    # Integrations
    use_stub_integrations: bool = True
    jira_base_url: str = "http://localhost:8080"
    jira_project_key: str = "EARB"
    jira_token: str = "stub"
    confluence_base_url: str = "http://localhost:8090"
    confluence_space_key: str = "EARB"
    confluence_token: str = "stub"
    slack_webhook_url: str = "stub"
    slack_channel: str = "#architecture-reviews"

    # Public base URL — used in links sent to Slack, Jira, Plane, Wiki
    public_base_url: str = "http://localhost:8100"

    # n8n fanout
    n8n_enabled: bool = False
    n8n_webhook_url: str = "http://localhost:5678/webhook/earb-decision"
    n8n_timeout_seconds: int = 30

    # Plane (via n8n)
    plane_base_url: str = "http://localhost:8083"
    plane_api_key: str = "stub"
    plane_workspace_slug: str = "earb"
    plane_project_id: str = "stub"

    # Wiki.js (via n8n)
    wiki_base_url: str = "http://localhost:3090"
    wiki_api_token: str = "stub"

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()

# ── Simulated per-model pricing (USD per 1K tokens) ───────────────────────────
# Local models have near-zero compute cost; we simulate small values so budget
# enforcement logic is meaningful during development.
MODEL_PRICING: dict[str, dict[str, float]] = {
    "qwen2.5:7b":   {"input": 0.0002, "output": 0.0004},
    "qwen2.5:3b":   {"input": 0.0001, "output": 0.0002},
    "qwen2.5:14b":  {"input": 0.0004, "output": 0.0008},
    "llama3.1:8b":  {"input": 0.0002, "output": 0.0004},
    "llama3.2:3b":  {"input": 0.0001, "output": 0.0002},
    "default":      {"input": 0.0002, "output": 0.0004},
}

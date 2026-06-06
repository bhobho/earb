"""
n8n Fanout Tool — sends EARB decision to n8n webhook.
n8n then fans out to Plane (issue tracking) + Wiki.js (documentation).

Payload sent to n8n:
{
  "proposal_id":   "uuid",
  "title":         "Kafka Migration...",
  "decision":      "APPROVE|REJECT|CONDITIONAL_APPROVAL",
  "confidence":    0.85,
  "rationale":     "...",
  "risk_summary":  "HIGH|MEDIUM|LOW",
  "conditions":    ["..."],
  "action_items":  [{"owner":"...", "action":"...", "priority":"..."}],
  "proposer":      "platform-team",
  "tags":          ["kafka", "kubernetes"],
  "specialist_verdicts": {
    "security_agent":    "CONDITIONAL",
    "cost_agent":        "APPROVE",
    "platform_agent":    "APPROVE",
    "compliance_agent":  "CONDITIONAL"
  },
  "cost_summary":  {"total_cost_usd": 0.0034, "total_tokens": 8200},
  "earb_url":      "http://localhost:8100/ui/proposals/uuid"
}
"""
from __future__ import annotations

import json
from typing import Any

import httpx
import structlog

from app.config import settings
from app.tools.registry import ToolSpec, tool_registry

log = structlog.get_logger(__name__)


async def _n8n_fanout(input_data: dict[str, Any]) -> dict[str, Any]:
    """
    POST decision payload to n8n webhook.
    n8n workflow handles Plane + Wiki.js fan-out.

    input: full decision payload (see module docstring)
    """
    if not settings.n8n_enabled:
        log.info("n8n.disabled", msg="n8n_enabled=false — skipping fanout")
        return {"success": True, "skipped": True, "reason": "n8n not enabled"}

    webhook_url = settings.n8n_webhook_url

    # Add EARB portal link — uses PUBLIC_BASE_URL so links work from EC2
    proposal_id = input_data.get("proposal_id", "")
    input_data.setdefault(
        "earb_url",
        f"{settings.public_base_url}/ui/proposals/{proposal_id}"
    )

    log.info("n8n.fanout_start",
             proposal_id=proposal_id,
             decision=input_data.get("decision"),
             webhook=webhook_url)

    try:
        async with httpx.AsyncClient(timeout=settings.n8n_timeout_seconds) as client:
            resp = await client.post(
                webhook_url,
                json=input_data,
                headers={"Content-Type": "application/json"},
            )
            resp.raise_for_status()

            try:
                result = resp.json()
            except Exception:
                result = {"raw": resp.text}

            log.info("n8n.fanout_success",
                     proposal_id=proposal_id,
                     status_code=resp.status_code,
                     result=str(result)[:200])

            return {
                "success":     True,
                "status_code": resp.status_code,
                "n8n_result":  result,
                "plane_issue": result.get("plane_issue", {}),
                "wiki_page":   result.get("wiki_page", {}),
            }

    except httpx.ConnectError:
        log.warning("n8n.connect_error",
                    url=webhook_url,
                    hint="Is n8n running? docker compose up n8n")
        return {"success": False, "error": f"Cannot connect to n8n at {webhook_url}"}

    except httpx.HTTPStatusError as exc:
        log.error("n8n.http_error", status=exc.response.status_code,
                  body=exc.response.text[:300])
        return {"success": False, "error": f"n8n returned {exc.response.status_code}",
                "body": exc.response.text[:300]}

    except Exception as exc:
        log.error("n8n.unexpected_error", error=str(exc))
        return {"success": False, "error": str(exc)}


N8N_FANOUT = ToolSpec(
    name="n8n_fanout",
    description=(
        "Fan out EARB decision to n8n, which creates a Plane issue "
        "and Wiki.js documentation page."
    ),
    handler=_n8n_fanout,
    cost_usd=0.0,
)

tool_registry.register(N8N_FANOUT)

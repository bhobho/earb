"""
n8n Fanout Tool — sends EARB decision to n8n webhook.
n8n fans out to Wiki.js (documentation).
Issue tracking is stubbed — placeholder for future integration.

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
  "specialist_verdicts": {...},
  "earb_url":      "http://localhost:8100/ui/proposals/uuid"
}
"""
from __future__ import annotations

from typing import Any
from datetime import datetime, timezone

import httpx
import structlog

from app.config import settings
from app.tools.registry import ToolSpec, tool_registry

log = structlog.get_logger(__name__)


# ── Decision Fanout ───────────────────────────────────────────────────────────

async def _n8n_fanout(input_data: dict[str, Any]) -> dict[str, Any]:
    """POST decision payload to n8n → Wiki.js documentation page."""
    if not settings.n8n_enabled:
        log.info("n8n.disabled", msg="n8n_enabled=false — skipping fanout")
        return {"success": True, "skipped": True, "reason": "n8n not enabled"}

    proposal_id = input_data.get("proposal_id", "")
    input_data.setdefault(
        "earb_url",
        f"{settings.public_base_url}/ui/proposals/{proposal_id}"
    )

    log.info("n8n.fanout_start", proposal_id=proposal_id,
             decision=input_data.get("decision"))

    try:
        async with httpx.AsyncClient(timeout=settings.n8n_timeout_seconds) as client:
            resp = await client.post(
                settings.n8n_webhook_url,
                json=input_data,
                headers={"Content-Type": "application/json"},
            )
            resp.raise_for_status()
            try:
                result = resp.json()
            except Exception:
                result = {"raw": resp.text}

            log.info("n8n.fanout_success", proposal_id=proposal_id,
                     status_code=resp.status_code)
            return {
                "success":    True,
                "wiki_page":  result.get("wiki_page", {}),
                "issue_stub": result.get("issue_stub", {}),
            }

    except httpx.ConnectError:
        log.warning("n8n.connect_error", url=settings.n8n_webhook_url)
        return {"success": False, "error": f"Cannot connect to n8n at {settings.n8n_webhook_url}"}
    except httpx.HTTPStatusError as exc:
        log.error("n8n.http_error", status=exc.response.status_code)
        return {"success": False, "error": f"n8n returned {exc.response.status_code}"}
    except Exception as exc:
        log.error("n8n.unexpected_error", error=str(exc))
        return {"success": False, "error": str(exc)}


tool_registry.register(ToolSpec(
    name="n8n_fanout",
    description="Fan out EARB decision to n8n — creates Wiki.js page, stubs issue tracking.",
    handler=_n8n_fanout,
    cost_usd=0.0,
))


# ── Fetch Issues (stub — Plane removed) ──────────────────────────────────────

async def _n8n_fetch_issues(input_data: dict[str, Any]) -> dict[str, Any]:
    """
    Returns stubbed issues. Plane has been removed — this is a placeholder
    for future issue tracker integration.
    """
    proposal_id = input_data.get("proposal_id", "")
    decision    = input_data.get("decision", "")

    # Only REJECT and CONDITIONAL decisions generate issues
    if decision == "APPROVE":
        return {"success": True, "stub": True, "issues": []}

    return {
        "success": True,
        "stub": True,
        "issues": [
            {
                "id":          "stub-001",
                "sequence_id": "EARB-1",
                "title":       f"[EARB Action] Review findings — {proposal_id[:8]}",
                "priority":    "high" if decision == "REJECT" else "medium",
                "state":       "Open",
                "state_color": "#ef4444" if decision == "REJECT" else "#f59e0b",
                "assignees":   ["architecture-team"],
                "url":         "#",
                "created_at":  datetime.now(timezone.utc).isoformat(),
            },
        ],
    }


tool_registry.register(ToolSpec(
    name="n8n_fetch_issues",
    description="Fetch action items for a proposal (stubbed — no live issue tracker).",
    handler=_n8n_fetch_issues,
    cost_usd=0.0,
))

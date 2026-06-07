"""Storage tool — persists final decisions and updates proposal records."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import structlog

from app.db.models import ProposalModel, Decision
from app.db.session import SessionLocal
from app.tools.registry import ToolSpec, tool_registry

log = structlog.get_logger(__name__)


async def _store_decision(input_data: dict[str, Any]) -> dict[str, Any]:
    """
    input: { proposal_id, decision, rationale, conditions, action_items,
             confluence_page_id, confluence_page_url }
    """
    proposal_id = input_data.get("proposal_id")
    db = SessionLocal()
    try:
        proposal = db.query(ProposalModel).filter_by(id=proposal_id).first()
        if not proposal:
            return {"success": False, "error": f"Proposal {proposal_id} not found"}

        proposal.decision             = input_data.get("decision", Decision.PENDING)
        proposal.decision_rationale   = input_data.get("rationale", "")
        proposal.conditions           = json.dumps(input_data.get("conditions", []))
        proposal.action_items         = json.dumps(input_data.get("action_items", []))
        proposal.completed_at         = datetime.now(timezone.utc)
        proposal.confluence_page_id   = input_data.get("confluence_page_id") or None
        proposal.confluence_page_url  = input_data.get("confluence_page_url") or None

        db.commit()
        log.info("storage.decision_stored", proposal_id=proposal_id,
                 decision=proposal.decision)
        return {"success": True, "proposal_id": proposal_id,
                "decision": proposal.decision}
    except Exception as exc:
        log.error("storage.store_failed", error=str(exc))
        return {"success": False, "error": str(exc)}
    finally:
        db.close()


STORE_DECISION = ToolSpec(
    name="store_decision",
    description="Persist the final EARB decision for a proposal.",
    handler=_store_decision,
)

tool_registry.register(STORE_DECISION)

"""
EARB Workflow Engine — state machine with retry, failure handling, persistence.

States:
  PENDING → VALIDATING → ANALYZING → AGGREGATING → ACTIONING → COMPLETED
                                                              └→ FAILED

Progress is pushed to an asyncio.Queue for SSE streaming.
"""
from __future__ import annotations

import asyncio
import json
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import structlog

from app.agents.coordinator import coordinator_agent
from app.db.models import ProposalModel, ProposalStatus, Decision
from app.db.session import SessionLocal
from app.messaging.bus import message_bus
from app.tracking.cost_tracker import cost_tracker
from app.workflow.schemas import ProposalInput

log = structlog.get_logger(__name__)

MAX_RETRIES   = 2
RETRY_BACKOFF = 2.0  # seconds


@dataclass
class ProgressEvent:
    proposal_id: str
    status:      str
    step:        str
    message:     str
    progress_pct: int = 0
    data:        dict = field(default_factory=dict)
    timestamp:   str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_sse(self) -> str:
        return f"data: {json.dumps(self.__dict__)}\n\n"


class WorkflowEngine:
    def __init__(self) -> None:
        self._queues: dict[str, asyncio.Queue] = {}

    def get_queue(self, proposal_id: str) -> asyncio.Queue:
        if proposal_id not in self._queues:
            self._queues[proposal_id] = asyncio.Queue()
        return self._queues[proposal_id]

    def release_queue(self, proposal_id: str) -> None:
        self._queues.pop(proposal_id, None)

    async def run(self, proposal_input: ProposalInput) -> str:
        """
        Create proposal record and start workflow.
        Returns proposal_id immediately; processing is background.
        """
        proposal_id = str(uuid4())
        self._create_proposal(proposal_id, proposal_input)
        asyncio.create_task(self._execute(proposal_id, proposal_input))
        return proposal_id

    async def _execute(self, proposal_id: str, proposal_input: ProposalInput) -> None:
        queue = self.get_queue(proposal_id)

        async def emit(status: str, step: str, msg: str, pct: int, data: dict = {}):
            evt = ProgressEvent(proposal_id, status, step, msg, pct, data)
            await queue.put(evt)
            self._update_status(proposal_id, status)
            log.info("workflow.step", proposal_id=proposal_id, step=step, pct=pct)

        try:
            # ── VALIDATING ────────────────────────────────────────────────
            await emit("validating", "validate", "Validating proposal...", 5)
            payload = {
                "title":       proposal_input.title,
                "description": proposal_input.description,
                "proposer":    proposal_input.proposer,
                "tags":        proposal_input.tags,
                "metadata":    proposal_input.metadata,
                "budget_usd":  proposal_input.budget_usd,
            }

            # ── ANALYZING ─────────────────────────────────────────────────
            await emit("analyzing", "dispatch_agents",
                       "Dispatching to specialist agents (parallel)...", 15)

            result = None
            for attempt in range(MAX_RETRIES + 1):
                try:
                    await emit("analyzing", "agents_running",
                               f"Agents analyzing... (attempt {attempt+1})", 20 + attempt * 5)
                    result = await coordinator_agent.run(proposal_id, payload)
                    break
                except Exception as exc:
                    if attempt < MAX_RETRIES:
                        log.warning("workflow.retry", attempt=attempt + 1, error=str(exc))
                        await emit("analyzing", "retry",
                                   f"Retrying after error: {exc}", 20)
                        await asyncio.sleep(RETRY_BACKOFF * (2 ** attempt))
                    else:
                        raise

            if result is None:
                raise RuntimeError("Coordinator returned no result")

            # ── AGGREGATING ───────────────────────────────────────────────
            await emit("aggregating", "synthesize",
                       "Synthesizing specialist results...", 75)

            # ── ACTIONING ─────────────────────────────────────────────────
            await emit("actioning", "post_actions",
                       "Creating Jira issues, updating Confluence, sending Slack...", 85)

            # ── COMPLETED ─────────────────────────────────────────────────
            budget  = cost_tracker.get_or_init(proposal_id)
            await emit("completed", "done",
                       f"Review complete — Decision: {result.verdict}", 100,
                       data={
                           "decision":       result.verdict,
                           "confidence":     result.output.get("confidence"),
                           "rationale":      result.output.get("rationale", ""),
                           "conditions":     result.output.get("conditions", []),
                           "action_items":   result.output.get("action_items", []),
                           "jira_url":       result.output.get("jira_url", ""),
                           "confluence_url": result.output.get("confluence_url", ""),
                           "cost_summary":   budget.summary(),
                       })

        except Exception as exc:
            tb = traceback.format_exc()
            log.error("workflow.failed", proposal_id=proposal_id,
                      error=str(exc), traceback=tb)
            await emit("failed", "error", f"Workflow failed: {exc}", 0,
                       data={"error": str(exc)})
            self._update_status(proposal_id, "failed", error=str(exc))
        finally:
            message_bus.release(proposal_id)

    def _create_proposal(self, proposal_id: str, inp: ProposalInput) -> None:
        db = SessionLocal()
        try:
            db.add(ProposalModel(
                id=proposal_id,
                title=inp.title,
                description=inp.description,
                proposer=inp.proposer,
                tags=json.dumps(inp.tags),
                metadata_=json.dumps(inp.metadata),
                budget_usd=inp.budget_usd,
                status=ProposalStatus.PENDING,
                decision=Decision.PENDING,
            ))
            db.commit()
        finally:
            db.close()

    def _update_status(
        self, proposal_id: str, status: str, error: str | None = None
    ) -> None:
        db = SessionLocal()
        try:
            p = db.query(ProposalModel).filter_by(id=proposal_id).first()
            if p:
                p.status = status
                if error:
                    p.decision = Decision.PENDING
                db.commit()
        except Exception as exc:
            log.error("workflow.status_update_failed", error=str(exc))
        finally:
            db.close()


# Module-level singleton
workflow_engine = WorkflowEngine()

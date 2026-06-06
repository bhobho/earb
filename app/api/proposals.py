"""Proposals API — submit, track, and stream workflow progress."""
from __future__ import annotations

import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.orm import Session

from app.db import get_db, ProposalModel, AgentOutputModel, ToolCallModel
from app.messaging.bus import message_bus
from app.workflow.engine import workflow_engine
from app.workflow.schemas import ProposalInput, DecisionOutput
from app.tracking.cost_tracker import cost_tracker

router = APIRouter(prefix="/api/proposals", tags=["proposals"])


@router.post("", status_code=202)
async def submit_proposal(body: ProposalInput):
    """Submit a new architecture proposal for EARB review."""
    proposal_id = await workflow_engine.run(body)
    return {
        "proposal_id": proposal_id,
        "status":      "accepted",
        "message":     "Proposal submitted. Use /stream/{proposal_id} to follow progress.",
        "stream_url":  f"/api/proposals/{proposal_id}/stream",
        "status_url":  f"/api/proposals/{proposal_id}",
    }


@router.get("/{proposal_id}")
def get_proposal(proposal_id: str, db: Session = Depends(get_db)):
    """Get current state of a proposal."""
    p = db.query(ProposalModel).filter_by(id=proposal_id).first()
    if not p:
        raise HTTPException(404, f"Proposal '{proposal_id}' not found.")

    agent_outputs = db.query(AgentOutputModel).filter_by(proposal_id=proposal_id).all()
    tool_calls    = db.query(ToolCallModel).filter_by(proposal_id=proposal_id).all()

    return {
        "id":                proposal_id,
        "title":             p.title,
        "description":       p.description,
        "proposer":          p.proposer,
        "tags":              p.get_tags(),
        "status":            p.status,
        "decision":          p.decision,
        "decision_rationale": p.decision_rationale,
        "conditions":        p.get_conditions(),
        "action_items":      p.get_action_items(),
        "budget_usd":        p.budget_usd,
        "total_cost_usd":    p.total_cost_usd,
        "total_tokens":      p.total_tokens,
        "created_at":        p.created_at.isoformat() if p.created_at else None,
        "completed_at":      p.completed_at.isoformat() if p.completed_at else None,
        "agent_outputs": [
            {
                "agent":         ao.agent_name,
                "model":         ao.model,
                "verdict":       ao.verdict,
                "input_tokens":  ao.input_tokens,
                "output_tokens": ao.output_tokens,
                "cost_usd":      ao.cost_usd,
                "latency_ms":    ao.latency_ms,
                "output":        ao.get_output(),
            }
            for ao in agent_outputs
        ],
        "tool_calls": [
            {
                "tool":       tc.tool_name,
                "agent":      tc.agent_name,
                "success":    tc.success,
                "latency_ms": tc.latency_ms,
                "cost_usd":   tc.cost_usd,
            }
            for tc in tool_calls
        ],
        "cost_summary": cost_tracker.summary(proposal_id),
        "a2a_messages": message_bus.get_all_messages(proposal_id),
    }


@router.get("/{proposal_id}/stream")
async def stream_proposal(proposal_id: str):
    """SSE stream — follow workflow progress in real time."""
    queue = workflow_engine.get_queue(proposal_id)

    async def event_generator():
        yield {"data": json.dumps({"type": "connected", "proposal_id": proposal_id})}
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=120.0)
                yield {"data": json.dumps(event.__dict__)}
                if event.status in ("completed", "failed"):
                    break
            except asyncio.TimeoutError:
                yield {"data": json.dumps({"type": "heartbeat"})}

    return EventSourceResponse(event_generator())


@router.get("")
def list_proposals(
    status: str | None = None,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """List all proposals with optional status filter."""
    query = db.query(ProposalModel)
    if status:
        query = query.filter(ProposalModel.status == status)
    proposals = query.order_by(ProposalModel.created_at.desc()).limit(limit).all()
    return [
        {
            "id":         p.id,
            "title":      p.title,
            "proposer":   p.proposer,
            "status":     p.status,
            "decision":   p.decision,
            "cost_usd":   p.total_cost_usd,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in proposals
    ]

"""Proposals API — submit, track, and stream workflow progress."""
from __future__ import annotations

import asyncio
import json
import structlog
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.orm import Session

from app.db import get_db, ProposalModel, AgentOutputModel, ToolCallModel
from app.messaging.bus import message_bus
from app.workflow.engine import workflow_engine
from app.workflow.schemas import ProposalInput
from app.db.session import SessionLocal

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/proposals", tags=["proposals"])


async def _resolve_geo(ip: str) -> dict:
    """Resolve IP to country/city using ip-api.com (free, no key needed)."""
    if not ip:
        return {}
    # Localhost / dev machine — use machine's actual public IP for geo
    if ip in ("127.0.0.1", "::1", "testclient"):
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get("http://ip-api.com/json/?fields=country,city,lat,lon,status")
                data = resp.json()
                if data.get("status") == "success":
                    return {
                        "country": data.get("country"),
                        "city":    data.get("city"),
                        "lat":     data.get("lat"),
                        "lon":     data.get("lon"),
                    }
        except Exception:
            pass
        return {}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(
                f"http://ip-api.com/json/{ip}?fields=country,city,lat,lon,status"
            )
            data = resp.json()
            if data.get("status") == "success":
                return {
                    "country": data.get("country"),
                    "city":    data.get("city"),
                    "lat":     data.get("lat"),
                    "lon":     data.get("lon"),
                }
    except Exception as exc:
        log.warning("geo.lookup_failed", ip=ip, error=str(exc))
    return {}


def _save_geo(proposal_id: str, ip: str, geo: dict) -> None:
    db = SessionLocal()
    try:
        p = db.query(ProposalModel).filter_by(id=proposal_id).first()
        if p:
            p.proposer_ip      = ip
            p.proposer_country = geo.get("country")
            p.proposer_city    = geo.get("city")
            p.proposer_lat     = geo.get("lat")
            p.proposer_lon     = geo.get("lon")
            db.commit()
    finally:
        db.close()


@router.post("", status_code=202)
async def submit_proposal(request: Request, body: ProposalInput):
    """Submit a new architecture proposal for EARB review."""
    proposal_id = await workflow_engine.run(body)

    # Geo lookup in background
    client_ip = request.client.host if request.client else "unknown"
    asyncio.create_task(_geo_tag(proposal_id, client_ip))

    return {
        "proposal_id": proposal_id,
        "status":      "accepted",
        "message":     "Proposal submitted. Use /stream/{proposal_id} to follow progress.",
        "stream_url":  f"/api/proposals/{proposal_id}/stream",
        "status_url":  f"/api/proposals/{proposal_id}",
    }


async def _geo_tag(proposal_id: str, ip: str) -> None:
    geo = await _resolve_geo(ip)
    _save_geo(proposal_id, ip, geo)
    log.info("geo.tagged", proposal_id=proposal_id, ip=ip,
             country=geo.get("country"), city=geo.get("city"))


@router.get("/{proposal_id}")
def get_proposal(proposal_id: str, db: Session = Depends(get_db)):
    """Get current state of a proposal."""
    p = db.query(ProposalModel).filter_by(id=proposal_id).first()
    if not p:
        raise HTTPException(404, f"Proposal '{proposal_id}' not found.")

    agent_outputs = db.query(AgentOutputModel).filter_by(proposal_id=proposal_id).all()
    tool_calls    = db.query(ToolCallModel).filter_by(proposal_id=proposal_id).all()

    return {
        "id":                 proposal_id,
        "title":              p.title,
        "description":        p.description,
        "proposer":           p.proposer,
        "tags":               p.get_tags(),
        "status":             p.status,
        "decision":           p.decision,
        "decision_rationale": p.decision_rationale,
        "conditions":         p.get_conditions(),
        "action_items":       p.get_action_items(),
        "confluence_page_url": p.confluence_page_url or "",
        "created_at":         p.created_at.isoformat() if p.created_at else None,
        "completed_at":       p.completed_at.isoformat() if p.completed_at else None,
        "agent_outputs": [
            {
                "agent":    ao.agent_name,
                "model":    ao.model,
                "verdict":  ao.verdict,
                "latency_ms": ao.latency_ms,
                "output":   ao.get_output(),
            }
            for ao in agent_outputs
        ],
        "tool_calls": [
            {
                "tool":       tc.tool_name,
                "agent":      tc.agent_name,
                "success":    tc.success,
                "latency_ms": tc.latency_ms,
            }
            for tc in tool_calls
        ],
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


@router.get("/{proposal_id}/issues")
async def get_proposal_issues(proposal_id: str, db: Session = Depends(get_db)):
    """Fetch action items linked to this proposal."""
    proposal = db.query(ProposalModel).filter_by(id=proposal_id).first()
    if not proposal:
        raise HTTPException(404, f"Proposal '{proposal_id}' not found.")

    from app.tools.registry import tool_registry
    result = await tool_registry.execute(
        tool_name="n8n_fetch_issues",
        input_data={
            "proposal_id": proposal_id,
            "decision":    proposal.decision or "",
        },
        proposal_id=proposal_id,
        agent_name="api",
    )
    return {
        "proposal_id":         proposal_id,
        "confluence_page_url": proposal.confluence_page_url or "",
        "issues": result.get("issues", []),
        "stub":   result.get("stub", False),
        "error":  result.get("error"),
    }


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
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in proposals
    ]

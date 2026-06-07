"""Web UI router — server-rendered Jinja2 pages."""
from __future__ import annotations

from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import httpx

from app.db.session import SessionLocal
from app.db.models import ProposalModel, AgentOutputModel, ToolCallModel
from app.messaging.bus import message_bus

TEMPLATES_DIR = Path(__file__).parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
router = APIRouter(include_in_schema=False)


def _db() -> Session:
    return SessionLocal()


@router.get("/ui/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    async with httpx.AsyncClient(base_url="http://localhost:8100") as client:
        try:
            stats = (await client.get("/api/analytics/summary")).json()
        except Exception:
            stats = {"total_proposals": 0, "decisions": {}, "total_cost_usd": 0,
                     "avg_cost_per_proposal": 0, "total_tokens": 0, "by_agent": [], "by_tool": []}

    db = _db()
    try:
        recent = db.query(ProposalModel).order_by(
            ProposalModel.created_at.desc()
        ).limit(10).all()
        return templates.TemplateResponse(request, "dashboard.html", {
            "page": "dashboard", "stats": stats,
            "recent": [{"id": p.id, "title": p.title, "proposer": p.proposer,
                        "status": p.status, "decision": p.decision,
                        "total_cost_usd": p.total_cost_usd,
                        "created_at": p.created_at.isoformat() if p.created_at else ""}
                       for p in recent],
        })
    finally:
        db.close()


@router.get("/ui/submit", response_class=HTMLResponse)
async def submit_page(request: Request):
    return templates.TemplateResponse(request, "submit.html", {"page": "submit"})


@router.get("/ui/proposals", response_class=HTMLResponse)
async def proposals_page(request: Request):
    db = _db()
    try:
        proposals = db.query(ProposalModel).order_by(
            ProposalModel.created_at.desc()
        ).limit(100).all()
        return templates.TemplateResponse(request, "proposals.html",
                                          {"page": "proposals", "proposals": proposals})
    finally:
        db.close()


@router.get("/ui/proposals/{proposal_id}", response_class=HTMLResponse)
async def proposal_detail(request: Request, proposal_id: str):
    db = _db()
    try:
        p = db.query(ProposalModel).filter_by(id=proposal_id).first()
        if not p:
            return RedirectResponse("/ui/proposals")
        agent_outputs = db.query(AgentOutputModel).filter_by(proposal_id=proposal_id).all()
        tool_calls    = db.query(ToolCallModel).filter_by(proposal_id=proposal_id).all()
        a2a_messages  = message_bus.get_all_messages(proposal_id)
        return templates.TemplateResponse(request, "proposal_detail.html", {
            "page":          "proposals",
            "proposal":      p,
            "agent_outputs": agent_outputs,
            "tool_calls":    tool_calls,
            "a2a_messages":  a2a_messages,
        })
    finally:
        db.close()


@router.get("/ui/analytics", response_class=HTMLResponse)
async def analytics_page(request: Request):
    async with httpx.AsyncClient(base_url="http://localhost:8100") as client:
        try:
            stats = (await client.get("/api/analytics/summary")).json()
            geo = (await client.get("/api/analytics/geo")).json()
        except Exception:
            stats = {"total_proposals": 0, "decisions": {}, "total_cost_usd": 0,
                     "avg_cost_per_proposal": 0, "total_tokens": 0, "by_agent": [], "by_tool": []}
            geo = {"by_country": [], "by_city": [], "points": []}
    return templates.TemplateResponse(request, "analytics.html", {
        "page": "analytics", "stats": stats, "geo": geo,
    })


@router.get("/ui/architecture", response_class=HTMLResponse)
async def architecture_page(request: Request):
    return templates.TemplateResponse(request, "architecture.html", {
        "page": "architecture"
    })


@router.get("/ui/api-docs", response_class=HTMLResponse)
async def api_docs_page(request: Request):
    return templates.TemplateResponse(request, "api_docs.html", {
        "page": "api-docs"
    })

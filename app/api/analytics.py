"""Analytics API — cost tracking, token usage, decision statistics."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db, ProposalModel, AgentOutputModel, ToolCallModel, CostLogModel
from app.tracking.cost_tracker import cost_tracker

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/summary")
def analytics_summary(db: Session = Depends(get_db)):
    """Global platform analytics — all-time stats."""
    total_proposals = db.query(ProposalModel).count()
    decisions = (
        db.query(ProposalModel.decision, func.count().label("cnt"))
        .group_by(ProposalModel.decision)
        .all()
    )
    total_cost = db.query(func.sum(CostLogModel.cost_usd)).scalar() or 0.0
    total_tokens = db.query(func.sum(AgentOutputModel.input_tokens + AgentOutputModel.output_tokens)).scalar() or 0
    avg_cost = db.query(func.avg(ProposalModel.total_cost_usd)).scalar() or 0.0

    agent_costs = (
        db.query(AgentOutputModel.agent_name, func.sum(AgentOutputModel.cost_usd).label("total"))
        .group_by(AgentOutputModel.agent_name)
        .all()
    )
    tool_calls = (
        db.query(ToolCallModel.tool_name, func.count().label("cnt"),
                 func.sum(ToolCallModel.cost_usd).label("cost"))
        .group_by(ToolCallModel.tool_name)
        .all()
    )

    return {
        "total_proposals": total_proposals,
        "decisions":       {d: c for d, c in decisions},
        "total_cost_usd":  round(float(total_cost), 6),
        "avg_cost_per_proposal": round(float(avg_cost), 6),
        "total_tokens":    int(total_tokens or 0),
        "by_agent": [
            {"agent": name, "total_cost_usd": round(float(cost), 6)}
            for name, cost in agent_costs
        ],
        "by_tool": [
            {"tool": name, "call_count": cnt, "total_cost_usd": round(float(cost or 0), 6)}
            for name, cnt, cost in tool_calls
        ],
    }


@router.get("/proposals/{proposal_id}/cost")
def proposal_cost(proposal_id: str):
    """Detailed cost breakdown for a single proposal."""
    return cost_tracker.summary(proposal_id)


@router.get("/budget-health")
def budget_health(db: Session = Depends(get_db)):
    proposals = db.query(ProposalModel).filter(ProposalModel.total_cost_usd > 0).all()
    return [
        {
            "proposal_id":   p.id,
            "title":         p.title,
            "budget_usd":    p.budget_usd,
            "spent_usd":     round(p.total_cost_usd, 6),
            "fraction_used": round(p.total_cost_usd / p.budget_usd, 3) if p.budget_usd else 0,
            "status":        "over_budget" if p.total_cost_usd > p.budget_usd else "ok",
        }
        for p in proposals
    ]


@router.get("/geo")
def geo_analytics(db: Session = Depends(get_db)):
    """Geolocation breakdown of proposal submissions."""
    by_country = (
        db.query(ProposalModel.proposer_country, func.count().label("count"))
        .filter(ProposalModel.proposer_country.isnot(None))
        .group_by(ProposalModel.proposer_country)
        .order_by(func.count().desc())
        .all()
    )
    by_city = (
        db.query(ProposalModel.proposer_city, ProposalModel.proposer_country,
                 func.count().label("count"))
        .filter(ProposalModel.proposer_city.isnot(None))
        .group_by(ProposalModel.proposer_city, ProposalModel.proposer_country)
        .order_by(func.count().desc())
        .limit(10)
        .all()
    )
    # Points for map
    points = (
        db.query(ProposalModel.proposer_lat, ProposalModel.proposer_lon,
                 ProposalModel.proposer_city, ProposalModel.proposer_country,
                 ProposalModel.title, ProposalModel.decision)
        .filter(ProposalModel.proposer_lat.isnot(None))
        .all()
    )
    return {
        "by_country": [{"country": c or "Unknown", "count": n} for c, n in by_country],
        "by_city":    [{"city": ci or "Unknown", "country": co or "", "count": n}
                       for ci, co, n in by_city],
        "points":     [
            {"lat": lat, "lon": lon, "city": ci, "country": co,
             "title": t[:40], "decision": d}
            for lat, lon, ci, co, t, d in points
        ],
    }

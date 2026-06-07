"""Workflow input/output schemas (Pydantic)."""
from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field


class ProposalInput(BaseModel):
    title:       str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=20)
    proposer:    str = "anonymous"
    tags:        list[str] = []
    metadata:    dict[str, Any] = {}
    budget_usd:  float = 0.50   # kept for backend tracking, hidden from UI


class WorkflowState(BaseModel):
    proposal_id: str
    status:      str
    step:        str
    error:       str | None = None
    progress_pct: int = 0


class DecisionOutput(BaseModel):
    proposal_id:    str
    title:          str
    decision:       str
    confidence:     float | None = None
    rationale:      str
    risk_summary:   str | None = None
    conditions:     list[str] = []
    action_items:   list[dict] = []
    jira_url:       str = ""
    confluence_url: str = ""
    cost_summary:   dict = {}
    specialist_results: dict = {}

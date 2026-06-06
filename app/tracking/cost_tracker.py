"""
Token + Cost Tracker — tracks spend per proposal with budget enforcement.

Budget control strategies (triggered in order):
  1. WARNING  (>80% budget) → log warning
  2. DEGRADED (>95% budget) → switch to fallback (cheaper) model
  3. MINIMAL  (>100% budget) → reduce max_tokens, summarize context
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import structlog

from app.config import MODEL_PRICING, settings
from app.db.models import CostLogModel
from app.db.session import SessionLocal

log = structlog.get_logger(__name__)


class BudgetMode(StrEnum):
    NORMAL   = "normal"
    WARNING  = "warning"
    DEGRADED = "degraded"  # switch to fallback model
    MINIMAL  = "minimal"   # reduce reasoning depth


@dataclass
class CostRecord:
    """Immutable record of a single LLM or tool cost event."""
    source_type: str   # "agent" | "tool"
    source_name: str
    cost_usd:    float
    tokens:      int   = 0


@dataclass
class ProposalBudget:
    """Tracks running totals for one proposal."""
    proposal_id: str
    budget_usd:  float = field(default_factory=lambda: settings.default_budget_usd)
    records:     list[CostRecord] = field(default_factory=list)

    @property
    def total_cost(self) -> float:
        return sum(r.cost_usd for r in self.records)

    @property
    def total_tokens(self) -> int:
        return sum(r.tokens for r in self.records)

    @property
    def remaining(self) -> float:
        return max(0.0, self.budget_usd - self.total_cost)

    @property
    def fraction_used(self) -> float:
        return self.total_cost / self.budget_usd if self.budget_usd > 0 else 0.0

    @property
    def mode(self) -> BudgetMode:
        f = self.fraction_used
        if f >= 1.0:
            return BudgetMode.MINIMAL
        if f >= 0.95:
            return BudgetMode.DEGRADED
        if f >= settings.budget_warning_threshold:
            return BudgetMode.WARNING
        return BudgetMode.NORMAL

    def cost_by_agent(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for r in self.records:
            if r.source_type == "agent":
                out[r.source_name] = out.get(r.source_name, 0.0) + r.cost_usd
        return out

    def cost_by_tool(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for r in self.records:
            if r.source_type == "tool":
                out[r.source_name] = out.get(r.source_name, 0.0) + r.cost_usd
        return out

    def summary(self) -> dict:
        return {
            "proposal_id":   self.proposal_id,
            "budget_usd":    round(self.budget_usd, 6),
            "total_cost_usd": round(self.total_cost, 6),
            "remaining_usd":  round(self.remaining, 6),
            "total_tokens":   self.total_tokens,
            "fraction_used":  round(self.fraction_used, 4),
            "mode":           self.mode,
            "by_agent":       {k: round(v, 6) for k, v in self.cost_by_agent().items()},
            "by_tool":        {k: round(v, 6) for k, v in self.cost_by_tool().items()},
        }


def _calc_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    pricing = MODEL_PRICING.get(model, MODEL_PRICING["default"])
    return (input_tokens / 1000) * pricing["input"] + (output_tokens / 1000) * pricing["output"]


class CostTracker:
    """
    Central cost tracker. One ProposalBudget per active proposal.
    Thread-safe (GIL) for normal single-worker use; add a lock for multi-worker.
    """

    def __init__(self) -> None:
        self._budgets: dict[str, ProposalBudget] = {}

    def init_proposal(self, proposal_id: str, budget_usd: float | None = None) -> ProposalBudget:
        budget = ProposalBudget(
            proposal_id=proposal_id,
            budget_usd=budget_usd or settings.default_budget_usd,
        )
        self._budgets[proposal_id] = budget
        return budget

    def get(self, proposal_id: str) -> ProposalBudget | None:
        return self._budgets.get(proposal_id)

    def get_or_init(self, proposal_id: str) -> ProposalBudget:
        if proposal_id not in self._budgets:
            return self.init_proposal(proposal_id)
        return self._budgets[proposal_id]

    def record_agent_call(
        self,
        proposal_id: str,
        agent_name: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
    ) -> float:
        """Record an agent LLM call. Returns the cost incurred."""
        cost = _calc_cost(model, input_tokens, output_tokens)
        budget = self.get_or_init(proposal_id)
        record = CostRecord(
            source_type="agent",
            source_name=agent_name,
            cost_usd=cost,
            tokens=input_tokens + output_tokens,
        )
        budget.records.append(record)

        # Persist to DB
        self._persist(proposal_id, record)

        log.info(
            "cost.agent",
            proposal=proposal_id, agent=agent_name, model=model,
            input_tokens=input_tokens, output_tokens=output_tokens,
            cost_usd=round(cost, 6), total_usd=round(budget.total_cost, 6),
            mode=budget.mode,
        )

        if budget.mode != BudgetMode.NORMAL:
            log.warning(
                "cost.budget_pressure",
                proposal=proposal_id, mode=budget.mode,
                fraction=round(budget.fraction_used, 3),
            )

        return cost

    def record_tool_call(
        self,
        proposal_id: str,
        tool_name: str,
        cost_usd: float = 0.0,
    ) -> None:
        """Record a tool call cost (typically 0 for local tools)."""
        budget = self.get_or_init(proposal_id)
        record = CostRecord(source_type="tool", source_name=tool_name, cost_usd=cost_usd)
        budget.records.append(record)
        self._persist(proposal_id, record)

    def select_model(self, proposal_id: str) -> str:
        """Return the appropriate model based on current budget pressure."""
        budget = self.get_or_init(proposal_id)
        if budget.mode in (BudgetMode.DEGRADED, BudgetMode.MINIMAL):
            log.warning("cost.model_downgrade", proposal=proposal_id,
                        fallback=settings.fallback_model)
            return settings.fallback_model
        return settings.primary_model

    def max_tokens(self, proposal_id: str) -> int | None:
        """Return max_tokens cap based on budget mode (None = unlimited)."""
        budget = self.get_or_init(proposal_id)
        if budget.mode == BudgetMode.MINIMAL:
            return 512   # force brief responses
        if budget.mode == BudgetMode.DEGRADED:
            return 1024
        return None     # no cap in normal/warning mode

    def _persist(self, proposal_id: str, record: CostRecord) -> None:
        db = SessionLocal()
        try:
            db.add(CostLogModel(
                proposal_id=proposal_id,
                source_type=record.source_type,
                source_name=record.source_name,
                cost_usd=record.cost_usd,
                tokens=record.tokens,
            ))
            db.commit()
        except Exception as exc:
            log.error("cost.persist_failed", error=str(exc))
        finally:
            db.close()

    def summary(self, proposal_id: str) -> dict:
        budget = self.get(proposal_id)
        return budget.summary() if budget else {"proposal_id": proposal_id, "error": "not found"}


# Module-level singleton
cost_tracker = CostTracker()

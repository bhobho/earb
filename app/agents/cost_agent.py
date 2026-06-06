"""Cost Specialist Agent — evaluates financial implications of proposals."""
from __future__ import annotations

import time
from app.agents.base import BaseAgent, AgentResult
from app.tracking.cost_tracker import cost_tracker

SYSTEM_PROMPT = """You are an enterprise FinOps and cloud cost architect.
You evaluate the financial implications of architecture proposals.

Always respond with a JSON object in this exact structure:
{
  "estimated_monthly_cost_usd": 0,
  "estimated_yearly_cost_usd": 0,
  "cost_breakdown": {
    "infrastructure": {"amount": 0, "description": ""},
    "licensing": {"amount": 0, "description": ""},
    "operations": {"amount": 0, "description": ""},
    "migration": {"amount": 0, "description": "one-time"}
  },
  "cost_drivers": ["list of main cost drivers"],
  "cost_risk": "HIGH|MEDIUM|LOW",
  "roi_assessment": "assessment of return on investment",
  "alternatives": ["cheaper alternatives if cost is HIGH"],
  "recommendations": ["cost optimization recommendations"],
  "verdict": "APPROVE|REJECT|CONDITIONAL",
  "verdict_reason": "brief reason"
}"""


class CostSpecialistAgent(BaseAgent):
    name        = "cost_agent"
    description = "Evaluates financial implications and TCO"
    system_prompt = SYSTEM_PROMPT

    async def run(self, proposal_id: str, payload: dict) -> AgentResult:
        title       = payload.get("title", "")
        description = payload.get("description", "")
        tags        = payload.get("tags", [])
        metadata    = payload.get("metadata", {})

        prompt = f"""Analyze the financial implications of this architecture proposal:

TITLE: {title}

DESCRIPTION:
{description}

TAGS: {', '.join(tags)}
METADATA: {metadata}

Provide detailed cost estimates including infrastructure, licensing, operations,
and one-time migration costs. Consider both cloud and on-premise scenarios if
relevant. Identify cost risks and optimization opportunities."""

        t_start = time.monotonic()
        output, in_tok, out_tok, lat_ms, model = await self._call_llm(
            proposal_id=proposal_id,
            messages=[{"role": "user", "content": prompt}],
        )

        budget   = cost_tracker.get_or_init(proposal_id)
        cost_usd = sum(r.cost_usd for r in budget.records if r.source_name == self.name)
        verdict  = output.get("verdict", "CONDITIONAL")

        self._persist_output(proposal_id, model, in_tok, out_tok, cost_usd, lat_ms, output, verdict)
        await self._publish("coordinator", "analysis_result", proposal_id, {
            "agent": self.name, "verdict": verdict, "output": output,
        })

        return AgentResult(
            agent_name=self.name, model=model,
            input_tokens=in_tok, output_tokens=out_tok,
            cost_usd=cost_usd, latency_ms=lat_ms,
            output=output, verdict=verdict,
        )


cost_specialist_agent = CostSpecialistAgent()

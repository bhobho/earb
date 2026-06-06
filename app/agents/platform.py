"""Platform Specialist Agent — evaluates technical fit and integration complexity."""
from __future__ import annotations

import time
from app.agents.base import BaseAgent, AgentResult
from app.tracking.cost_tracker import cost_tracker

SYSTEM_PROMPT = """You are a senior platform engineer and enterprise architect.
You evaluate whether proposed architectures fit with the existing technology platform.

Always respond with a JSON object in this exact structure:
{
  "compatibility_score": 8,
  "integration_complexity": "HIGH|MEDIUM|LOW",
  "platform_fit": "GOOD|NEUTRAL|POOR",
  "technology_readiness": "READY|NEEDS_UPSKILLING|NOT_READY",
  "existing_capabilities": ["capabilities already available in the platform"],
  "gaps": ["capabilities that need to be built or acquired"],
  "dependencies": ["external dependencies introduced"],
  "operational_impact": "assessment of operational overhead",
  "scalability_assessment": "assessment of scalability characteristics",
  "findings": ["key technical findings"],
  "recommendations": ["technical recommendations"],
  "verdict": "APPROVE|REJECT|CONDITIONAL",
  "verdict_reason": "brief reason"
}"""


class PlatformAgent(BaseAgent):
    name        = "platform_agent"
    description = "Evaluates platform fit, integration complexity, and technical readiness"
    system_prompt = SYSTEM_PROMPT

    async def run(self, proposal_id: str, payload: dict) -> AgentResult:
        title       = payload.get("title", "")
        description = payload.get("description", "")
        tags        = payload.get("tags", [])

        # Search Confluence for platform standards
        standards = await self._use_tool(
            "search_confluence",
            {"query": f"platform standards integration {' '.join(tags)}", "max_results": 3},
            proposal_id,
        )

        standards_context = ""
        if standards.get("results"):
            standards_context = "\n\nRelevant platform standards:\n" + "\n".join(
                f"- {r['title']}: {r['excerpt']}" for r in standards["results"]
            )

        prompt = f"""Evaluate the platform fit of this architecture proposal:

TITLE: {title}

DESCRIPTION:
{description}

TAGS: {', '.join(tags)}
{standards_context}

Assess: integration complexity, technology readiness, operational impact,
scalability, and fit with existing enterprise platform capabilities.
Be specific about what already exists vs. what needs to be built."""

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


platform_agent = PlatformAgent()

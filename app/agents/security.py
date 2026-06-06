"""Security Specialist Agent — evaluates security risks of architecture proposals."""
from __future__ import annotations

import time
from app.agents.base import BaseAgent, AgentResult
from app.tracking.cost_tracker import cost_tracker

SYSTEM_PROMPT = """You are an enterprise security architect with 15+ years of experience.
You evaluate architecture proposals for security risks, vulnerabilities, and compliance gaps.

Always respond with a JSON object in this exact structure:
{
  "risk_level": "HIGH|MEDIUM|LOW",
  "threat_surface": ["list of attack surfaces identified"],
  "findings": [
    {"severity": "HIGH|MEDIUM|LOW", "finding": "description", "recommendation": "fix"}
  ],
  "authentication_review": "assessment of auth mechanisms",
  "data_protection": "assessment of data protection",
  "network_security": "assessment of network exposure",
  "recommendations": ["prioritized list of security recommendations"],
  "verdict": "APPROVE|REJECT|CONDITIONAL",
  "verdict_reason": "brief reason for the verdict"
}"""


class SecurityAgent(BaseAgent):
    name        = "security_agent"
    description = "Evaluates security risks and vulnerabilities"
    system_prompt = SYSTEM_PROMPT

    async def run(self, proposal_id: str, payload: dict) -> AgentResult:
        title       = payload.get("title", "")
        description = payload.get("description", "")
        tags        = payload.get("tags", [])

        # Search Confluence for relevant security standards
        standards = await self._use_tool(
            "search_confluence",
            {"query": f"security standards {' '.join(tags)}", "max_results": 3},
            proposal_id,
        )

        standards_context = ""
        if standards.get("results"):
            standards_context = "\n\nRelevant security standards found:\n" + "\n".join(
                f"- {r['title']}: {r['excerpt']}"
                for r in standards["results"]
            )

        prompt = f"""Analyze this architecture proposal for security risks:

TITLE: {title}

DESCRIPTION:
{description}

TAGS: {', '.join(tags)}
{standards_context}

Provide a thorough security analysis covering authentication, authorization,
data protection, network security, and threat surface. Be specific to the
technology stack mentioned."""

        t_start = time.monotonic()
        output, in_tok, out_tok, lat_ms, model = await self._call_llm(
            proposal_id=proposal_id,
            messages=[{"role": "user", "content": prompt}],
        )
        total_lat = (time.monotonic() - t_start) * 1000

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


security_agent = SecurityAgent()

"""Compliance Specialist Agent — evaluates regulatory and policy compliance."""
from __future__ import annotations

import time
from app.agents.base import BaseAgent, AgentResult
from app.tracking.cost_tracker import cost_tracker

SYSTEM_PROMPT = """You are an enterprise compliance and governance architect.
You evaluate architecture proposals against regulatory requirements and internal policies.

Always respond with a JSON object in this exact structure:
{
  "compliance_status": "COMPLIANT|NON_COMPLIANT|NEEDS_REVIEW",
  "standards_checked": ["ISO 27001", "GDPR", "SOC2", "PCI-DSS", "HIPAA"],
  "applicable_standards": ["standards that apply to this proposal"],
  "violations": [
    {"standard": "", "article": "", "violation": "", "remediation": ""}
  ],
  "data_classification": "PUBLIC|INTERNAL|CONFIDENTIAL|RESTRICTED",
  "data_residency_impact": "assessment of data residency requirements",
  "audit_trail": "assessment of audit logging and compliance tracking",
  "policy_gaps": ["internal policy gaps identified"],
  "recommendations": ["compliance recommendations"],
  "verdict": "APPROVE|REJECT|CONDITIONAL",
  "verdict_reason": "brief reason"
}"""


class ComplianceAgent(BaseAgent):
    name        = "compliance_agent"
    description = "Evaluates regulatory compliance and governance requirements"
    system_prompt = SYSTEM_PROMPT

    async def run(self, proposal_id: str, payload: dict) -> AgentResult:
        title       = payload.get("title", "")
        description = payload.get("description", "")
        tags        = payload.get("tags", [])
        metadata    = payload.get("metadata", {})

        # Search for compliance standards
        standards = await self._use_tool(
            "search_confluence",
            {"query": f"compliance GDPR data governance {' '.join(tags)}", "max_results": 3},
            proposal_id,
        )

        standards_context = ""
        if standards.get("results"):
            standards_context = "\n\nRelevant compliance documents:\n" + "\n".join(
                f"- {r['title']}: {r['excerpt']}" for r in standards["results"]
            )

        prompt = f"""Evaluate this architecture proposal for compliance and governance:

TITLE: {title}

DESCRIPTION:
{description}

TAGS: {', '.join(tags)}
METADATA: {metadata}
{standards_context}

Check for: GDPR/data privacy, data residency, audit trail requirements,
security standards compliance (ISO 27001, SOC2), and internal governance policies.
Identify any violations and required remediations."""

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


compliance_agent = ComplianceAgent()

"""
Coordinator Agent — orchestrates the full EARB review.

Flow:
1. Validate proposal
2. Dispatch to all 4 specialists in parallel (asyncio.gather)
3. Aggregate results with weighted decision logic
4. Generate final decision
5. Trigger post-decision actions (Jira, Confluence, Slack, DB)
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

import structlog

from app.agents.base import BaseAgent, AgentResult
from app.agents.compliance import compliance_agent
from app.agents.cost_agent import cost_specialist_agent
from app.agents.platform import platform_agent
from app.agents.security import security_agent
from app.config import settings
from app.db.models import Decision
from app.tracking.cost_tracker import cost_tracker

log = structlog.get_logger(__name__)

COORDINATOR_SYSTEM = """You are the EARB (Enterprise Architecture Review Board) Coordinator.
Your role is to synthesize analysis from Security, Cost, Platform, and Compliance specialists
and produce a final, well-reasoned architectural decision.

Always respond with a JSON object in this exact structure:
{
  "decision": "APPROVE|REJECT|CONDITIONAL_APPROVAL",
  "confidence": 0.85,
  "rationale": "Detailed rationale synthesizing all specialist inputs",
  "risk_summary": "HIGH|MEDIUM|LOW",
  "key_concerns": ["top concerns from all specialists"],
  "conditions": ["conditions that must be met for CONDITIONAL_APPROVAL"],
  "action_items": [
    {"owner": "team", "action": "description", "priority": "HIGH|MEDIUM|LOW", "due": "2 weeks"}
  ],
  "approved_with_notes": ["notes for the proposing team if APPROVE"],
  "rejection_reasons": ["specific reasons if REJECT"]
}"""

# Verdict weights — security and compliance block more aggressively
VERDICT_WEIGHTS = {
    "security_agent":    0.35,
    "compliance_agent":  0.30,
    "cost_agent":        0.20,
    "platform_agent":    0.15,
}

VERDICT_SCORE = {"APPROVE": 1.0, "CONDITIONAL": 0.5, "REJECT": 0.0}


class CoordinatorAgent(BaseAgent):
    name        = "coordinator"
    description = "Orchestrates the full EARB review and makes the final decision"
    system_prompt = COORDINATOR_SYSTEM

    async def run(self, proposal_id: str, payload: dict) -> AgentResult:
        log.info("coordinator.start", proposal_id=proposal_id,
                 title=payload.get("title"))

        cost_tracker.init_proposal(proposal_id, payload.get("budget_usd"))

        # ── Phase 1: Dispatch all specialists in parallel ──────────────────
        await self._publish("all_specialists", "task_dispatch", proposal_id, {
            "coordinator": self.name,
            "task": "analyze_proposal",
            "payload": payload,
        })

        specialist_tasks = [
            security_agent.run(proposal_id, payload),
            cost_specialist_agent.run(proposal_id, payload),
            platform_agent.run(proposal_id, payload),
            compliance_agent.run(proposal_id, payload),
        ]

        t_start = time.monotonic()
        results: list[AgentResult | Exception] = await asyncio.gather(
            *specialist_tasks, return_exceptions=True
        )
        specialist_duration = (time.monotonic() - t_start) * 1000

        # ── Phase 2: Collect results ───────────────────────────────────────
        agent_outputs: dict[str, AgentResult] = {}
        errors: list[str] = []

        for result in results:
            if isinstance(result, Exception):
                errors.append(str(result))
                log.error("coordinator.specialist_failed", error=str(result))
            else:
                agent_outputs[result.agent_name] = result

        log.info("coordinator.specialists_done",
                 proposal_id=proposal_id,
                 completed=len(agent_outputs),
                 failed=len(errors),
                 duration_ms=round(specialist_duration, 1))

        # ── Phase 3: Weighted verdict calculation ──────────────────────────
        weighted_score = self._calc_weighted_score(agent_outputs)

        # ── Phase 4: LLM-based synthesis ──────────────────────────────────
        synthesis_prompt = self._build_synthesis_prompt(
            payload, agent_outputs, weighted_score, errors
        )

        final_output, in_tok, out_tok, lat_ms, model = await self._call_llm(
            proposal_id=proposal_id,
            messages=[{"role": "user", "content": synthesis_prompt}],
            system=COORDINATOR_SYSTEM,
        )

        # Override with hard rules if any specialist hard-rejected
        final_decision = self._apply_hard_rules(final_output, agent_outputs)

        # ── Phase 5: Post-decision actions ─────────────────────────────────
        action_items = final_output.get("action_items", [])
        conditions   = final_output.get("conditions", [])
        budget       = cost_tracker.get_or_init(proposal_id)

        # Build shared fanout payload (used by both n8n and direct paths)
        fanout_payload = {
            "proposal_id":   proposal_id,
            "title":         payload.get("title", ""),
            "decision":      final_decision,
            "confidence":    final_output.get("confidence"),
            "rationale":     final_output.get("rationale", ""),
            "risk_summary":  final_output.get("risk_summary", ""),
            "conditions":    conditions,
            "action_items":  action_items,
            "proposer":      payload.get("proposer", ""),
            "tags":          payload.get("tags", []),
            "specialist_verdicts": {
                k: v.verdict for k, v in agent_outputs.items()
            },
            "cost_summary": budget.summary(),
            "decision_record": self._format_decision_record(
                payload, final_output, agent_outputs, final_decision
            ),
        }

        wiki_url = ""

        if settings.n8n_enabled:
            # ── Route through n8n for Plane + Wiki.js fanout ──────────────
            log.info("coordinator.n8n_fanout", proposal_id=proposal_id)
            n8n_result = await self._use_tool("n8n_fanout", fanout_payload, proposal_id)

            if n8n_result.get("success"):
                wiki_page   = n8n_result.get("wiki_page", {})
                wiki_url    = wiki_page.get("url", "")
                fanout_payload["confluence_page_id"]  = wiki_page.get("id", "")
                fanout_payload["confluence_page_url"] = wiki_url
                log.info("coordinator.n8n_fanout_done", wiki_url=wiki_url)
            else:
                log.warning("coordinator.n8n_fanout_failed",
                            error=n8n_result.get("error"))

        # Persist final decision to DB
        await self._use_tool("store_decision", {
            "proposal_id":         proposal_id,
            "decision":            final_decision,
            "rationale":           final_output.get("rationale", ""),
            "conditions":          conditions,
            "action_items":        action_items,
            "confluence_page_id":  fanout_payload.get("confluence_page_id", ""),
            "confluence_page_url": fanout_payload.get("confluence_page_url", ""),
        }, proposal_id)

        self._persist_output(proposal_id, model, in_tok, out_tok, 0.0, lat_ms,
                             final_output, final_decision)

        await self._publish("system", "workflow_complete", proposal_id, {
            "decision": final_decision, "proposal_id": proposal_id,
        })

        return AgentResult(
            agent_name=self.name, model=model,
            input_tokens=in_tok, output_tokens=out_tok,
            cost_usd=0.0, latency_ms=lat_ms,
            output={
                **final_output,
                "decision":           final_decision,
                "specialist_results": {k: v.output for k, v in agent_outputs.items()},
                "wiki_url":           wiki_url,
            },
            verdict=final_decision,
        )

    def _calc_weighted_score(self, agent_outputs: dict[str, AgentResult]) -> float:
        total_weight = 0.0
        weighted_sum = 0.0
        for agent_name, result in agent_outputs.items():
            weight = VERDICT_WEIGHTS.get(agent_name, 0.1)
            score  = VERDICT_SCORE.get(result.verdict, 0.5)
            weighted_sum += weight * score
            total_weight  += weight
        return weighted_sum / total_weight if total_weight > 0 else 0.5

    def _apply_hard_rules(
        self, final_output: dict, agent_outputs: dict[str, AgentResult]
    ) -> str:
        """
        Hard rules that override LLM decision:
        - If security OR compliance hard-REJECTs → always REJECT
        - If weighted score < 0.3 → always REJECT
        - If weighted score < 0.6 → always CONDITIONAL_APPROVAL
        """
        for critical in ("security_agent", "compliance_agent"):
            if critical in agent_outputs:
                if agent_outputs[critical].verdict == "REJECT":
                    log.warning("coordinator.hard_reject", agent=critical)
                    return Decision.REJECT

        score = self._calc_weighted_score(agent_outputs)
        llm_decision = final_output.get("decision", "CONDITIONAL_APPROVAL")

        if score < 0.3:
            return Decision.REJECT
        if score < 0.6:
            return Decision.CONDITIONAL_APPROVAL
        return llm_decision

    def _build_synthesis_prompt(
        self,
        payload: dict,
        agent_outputs: dict[str, AgentResult],
        weighted_score: float,
        errors: list[str],
    ) -> str:
        specialist_summaries = []
        for agent_name, result in agent_outputs.items():
            specialist_summaries.append(
                f"\n### {agent_name.upper().replace('_', ' ')}\n"
                f"Verdict: {result.verdict}\n"
                f"Key output: {str(result.output)[:500]}"
            )

        error_section = f"\nFailed agents: {errors}" if errors else ""

        return f"""You are the EARB Coordinator. Synthesize these specialist analyses and produce a final decision.

PROPOSAL: {payload.get('title')}
DESCRIPTION: {payload.get('description', '')[:300]}

WEIGHTED VERDICT SCORE: {round(weighted_score, 2)} (1.0=all APPROVE, 0.0=all REJECT)

SPECIALIST ANALYSES:
{''.join(specialist_summaries)}
{error_section}

Produce a final EARB decision with clear rationale, conditions (if conditional),
and concrete action items for the team."""

    def _format_decision_record(
        self,
        payload: dict,
        final_output: dict,
        agent_outputs: dict[str, AgentResult],
        decision: str,
    ) -> str:
        lines = [
            f"Decision: {decision}",
            f"Confidence: {final_output.get('confidence', 'N/A')}",
            "",
            "Rationale:",
            final_output.get("rationale", ""),
            "",
            "Specialist Verdicts:",
        ]
        for name, result in agent_outputs.items():
            lines.append(f"  {name}: {result.verdict}")
        if final_output.get("conditions"):
            lines += ["", "Conditions:"] + [f"  - {c}" for c in final_output["conditions"]]
        if final_output.get("action_items"):
            lines += ["", "Action Items:"]
            for ai in final_output.get("action_items", []):
                lines.append(f"  - [{ai.get('priority', 'MEDIUM')}] {ai.get('action', '')}")
        return "\n".join(lines)


coordinator_agent = CoordinatorAgent()

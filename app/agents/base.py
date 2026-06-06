"""
Base Agent — all specialist and coordinator agents inherit from this.

Provides:
- Structured LLM call with token tracking
- Tool execution via the tool registry (never direct API calls)
- A2A message publishing
- Automatic cost recording
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

import structlog

from app.db.models import AgentOutputModel
from app.db.session import SessionLocal
from app.llm.ollama import ollama
from app.messaging.bus import message_bus
from app.tools.registry import tool_registry
from app.tracking.cost_tracker import cost_tracker

log = structlog.get_logger(__name__)


@dataclass
class AgentResult:
    agent_name:    str
    model:         str
    input_tokens:  int
    output_tokens: int
    cost_usd:      float
    latency_ms:    float
    output:        dict
    verdict:       str       # APPROVE | REJECT | CONDITIONAL
    error:         str | None = None

    def to_log_dict(self) -> dict:
        return {
            "agent":             self.agent_name,
            "model":             self.model,
            "input_tokens":      self.input_tokens,
            "output_tokens":     self.output_tokens,
            "estimated_cost_usd": round(self.cost_usd, 6),
            "latency_ms":        round(self.latency_ms, 1),
            "verdict":           self.verdict,
        }


class BaseAgent:
    name:         str = "base_agent"
    description:  str = "Base agent"
    system_prompt: str = "You are an expert analyst. Respond only with valid JSON."

    async def run(self, proposal_id: str, payload: dict) -> AgentResult:
        raise NotImplementedError

    async def _call_llm(
        self,
        proposal_id: str,
        messages: list[dict],
        system: str | None = None,
    ) -> tuple[dict, int, int, float, str]:
        """
        Call Ollama with cost-tracker-aware model selection.
        Returns: (parsed_output, input_tokens, output_tokens, latency_ms, model)
        """
        model = cost_tracker.select_model(proposal_id)
        response = await ollama.chat(
            messages=messages,
            model=model,
            system=system or self.system_prompt,
            json_mode=True,
        )
        parsed = ollama.parse_json(response.text)

        # Record cost
        cost_tracker.record_agent_call(
            proposal_id=proposal_id,
            agent_name=self.name,
            model=model,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
        )

        return (parsed, response.input_tokens, response.output_tokens,
                response.latency_ms, model)

    async def _use_tool(
        self,
        tool_name: str,
        input_data: dict,
        proposal_id: str,
    ) -> dict:
        """Execute a tool via the registry (never call APIs directly)."""
        return await tool_registry.execute(
            tool_name=tool_name,
            input_data=input_data,
            proposal_id=proposal_id,
            agent_name=self.name,
        )

    async def _publish(
        self,
        to_agent: str,
        message_type: str,
        proposal_id: str,
        payload: dict,
    ) -> None:
        await message_bus.publish(
            from_agent=self.name,
            to_agent=to_agent,
            message_type=message_type,
            proposal_id=proposal_id,
            payload=payload,
        )

    def _persist_output(
        self,
        proposal_id: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        latency_ms: float,
        output: dict,
        verdict: str,
        error: str | None = None,
    ) -> None:
        db = SessionLocal()
        try:
            db.add(AgentOutputModel(
                proposal_id=proposal_id,
                agent_name=self.name,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=cost_usd,
                latency_ms=latency_ms,
                verdict=verdict,
                output_json=json.dumps(output),
                error=error,
            ))
            db.commit()
        except Exception as exc:
            log.error("agent.persist_failed", agent=self.name, error=str(exc))
        finally:
            db.close()

"""
MCP-style Tool Registry.

Agents NEVER call external APIs directly.
They call: tool_registry.execute(tool_name, input_dict, proposal_id, agent_name)

Every execution is logged with latency, success, and cost.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import structlog

from app.db.models import ToolCallModel
from app.db.session import SessionLocal
from app.tracking.cost_tracker import cost_tracker

log = structlog.get_logger(__name__)

ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass
class ToolSpec:
    name:        str
    description: str
    handler:     ToolHandler
    cost_usd:    float = 0.0    # per-call cost (0 for local tools)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec
        log.info("tool.registered", name=spec.name)

    def names(self) -> list[str]:
        return list(self._tools.keys())

    async def execute(
        self,
        tool_name: str,
        input_data: dict[str, Any],
        proposal_id: str,
        agent_name: str = "system",
    ) -> dict[str, Any]:
        if tool_name not in self._tools:
            return {"success": False, "error": f"Tool '{tool_name}' not found.",
                    "latency_ms": 0}

        spec = self._tools[tool_name]
        t_start = time.monotonic()
        success = True
        error   = None
        output: dict[str, Any] = {}

        try:
            output = await spec.handler(input_data)
        except Exception as exc:
            success = False
            error   = str(exc)
            output  = {"success": False, "error": error}
            log.error("tool.execute_error", tool=tool_name, error=error)

        latency_ms = (time.monotonic() - t_start) * 1000
        output["_meta"] = {
            "tool":       tool_name,
            "latency_ms": round(latency_ms, 1),
            "success":    success,
            "cost_usd":   spec.cost_usd,
        }

        # Persist log
        self._persist_log(
            proposal_id=proposal_id,
            agent_name=agent_name,
            tool_name=tool_name,
            input_data=input_data,
            output=output,
            success=success,
            cost_usd=spec.cost_usd,
            latency_ms=latency_ms,
            error=error,
        )

        # Track cost
        cost_tracker.record_tool_call(proposal_id, tool_name, spec.cost_usd)

        log.info("tool.execute", tool=tool_name, proposal=proposal_id,
                 agent=agent_name, success=success,
                 latency_ms=round(latency_ms, 1))
        return output

    def _persist_log(self, **kwargs) -> None:
        db = SessionLocal()
        try:
            db.add(ToolCallModel(
                proposal_id=kwargs["proposal_id"],
                agent_name=kwargs["agent_name"],
                tool_name=kwargs["tool_name"],
                input_json=json.dumps(kwargs["input_data"]),
                output_json=json.dumps(kwargs["output"]),
                success=kwargs["success"],
                cost_usd=kwargs["cost_usd"],
                latency_ms=round(kwargs["latency_ms"], 2),
                error=kwargs.get("error"),
            ))
            db.commit()
        except Exception as exc:
            log.error("tool.persist_failed", error=str(exc))
        finally:
            db.close()


# Module-level singleton
tool_registry = ToolRegistry()

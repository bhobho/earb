"""
Ollama LLM client — uses Ollama's native /api/chat endpoint.
Returns token counts for cost tracking.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

from app.config import settings

log = structlog.get_logger(__name__)


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    latency_ms: float
    raw: dict


class OllamaClient:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self._http = httpx.AsyncClient(timeout=120.0)

    async def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        system: str | None = None,
        json_mode: bool = True,
        temperature: float = 0.1,
    ) -> LLMResponse:
        model = model or settings.primary_model
        full_messages = []
        if system:
            full_messages.append({"role": "system", "content": system})
        full_messages.extend(messages)

        payload: dict[str, Any] = {
            "model": model,
            "messages": full_messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"

        t_start = time.monotonic()
        try:
            resp = await self._http.post(
                f"{self.base_url}/api/chat",
                json=payload,
            )
            resp.raise_for_status()
            latency_ms = (time.monotonic() - t_start) * 1000
            data = resp.json()

            text = data.get("message", {}).get("content", "")
            input_tokens  = data.get("prompt_eval_count", 0)
            output_tokens = data.get("eval_count", 0)

            log.info("llm.response", model=model,
                     input_tokens=input_tokens, output_tokens=output_tokens,
                     latency_ms=round(latency_ms, 1))
            return LLMResponse(
                text=text,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                model=model,
                latency_ms=round(latency_ms, 1),
                raw=data,
            )
        except httpx.ConnectError:
            log.error("llm.connect_error", base_url=self.base_url)
            raise RuntimeError(
                f"Cannot connect to Ollama at {self.base_url}. "
                "Run: ollama serve"
            )
        except Exception as exc:
            log.error("llm.error", error=str(exc))
            raise

    def parse_json(self, text: str) -> dict:
        """Robustly parse JSON from LLM output (handles markdown fences)."""
        text = text.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1]) if len(lines) > 2 else text
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to extract first JSON object
            start = text.find("{")
            end   = text.rfind("}") + 1
            if start != -1 and end > start:
                try:
                    return json.loads(text[start:end])
                except json.JSONDecodeError:
                    pass
            log.warning("llm.json_parse_failed", text=text[:200])
            return {"raw_response": text, "parse_error": True}

    async def close(self) -> None:
        await self._http.aclose()


# Module-level singleton
ollama = OllamaClient()

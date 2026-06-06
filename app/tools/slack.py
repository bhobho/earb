"""Slack tool — sends decision notifications to a channel."""
from __future__ import annotations

from typing import Any

import httpx
import structlog

from app.config import settings
from app.tools.registry import ToolSpec, tool_registry

log = structlog.get_logger(__name__)

_DECISION_EMOJI = {
    "APPROVE":              ":white_check_mark:",
    "REJECT":               ":x:",
    "CONDITIONAL_APPROVAL": ":warning:",
    "PENDING":              ":hourglass:",
}


async def _send_slack_message(input_data: dict[str, Any]) -> dict[str, Any]:
    """
    input: { proposal_id, title, decision, rationale, conditions, jira_url, confluence_url }
    """
    decision  = input_data.get("decision", "PENDING")
    emoji     = _DECISION_EMOJI.get(decision, ":question:")
    title     = input_data.get("title", "Architecture Proposal")
    rationale = input_data.get("rationale", "")
    conditions= input_data.get("conditions", [])
    jira_url  = input_data.get("jira_url", "")
    conf_url  = input_data.get("confluence_url", "")

    blocks = [
        {"type": "header",
         "text": {"type": "plain_text", "text": f"{emoji} EARB Decision: {decision}"}},
        {"type": "section",
         "fields": [
             {"type": "mrkdwn", "text": f"*Proposal:*\n{title}"},
             {"type": "mrkdwn", "text": f"*Decision:*\n{decision}"},
         ]},
        {"type": "section",
         "text": {"type": "mrkdwn", "text": f"*Rationale:*\n{rationale}"}},
    ]

    if conditions:
        cond_text = "\n".join(f"• {c}" for c in conditions)
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Conditions:*\n{cond_text}"},
        })

    actions = []
    if jira_url:
        actions.append({"type": "button", "text": {"type": "plain_text", "text": "Jira Issue"},
                         "url": jira_url})
    if conf_url:
        actions.append({"type": "button", "text": {"type": "plain_text", "text": "Confluence Page"},
                         "url": conf_url})
    if actions:
        blocks.append({"type": "actions", "elements": actions})

    if settings.use_stub_integrations or settings.slack_webhook_url == "stub":
        log.info("slack.stub_send", decision=decision, title=title)
        return {"success": True, "stub": True, "message": "Slack notification simulated"}

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            settings.slack_webhook_url,
            json={"channel": settings.slack_channel, "blocks": blocks},
        )
        resp.raise_for_status()
        return {"success": True, "status_code": resp.status_code}


SEND_SLACK_MESSAGE = ToolSpec(
    name="send_slack_message",
    description="Send an EARB decision notification to Slack.",
    handler=_send_slack_message,
)

tool_registry.register(SEND_SLACK_MESSAGE)

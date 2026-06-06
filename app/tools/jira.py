"""Jira tool — creates issues, updates tickets. Stub mode by default."""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import httpx
import structlog

from app.config import settings
from app.tools.registry import ToolSpec, tool_registry

log = structlog.get_logger(__name__)


async def _create_jira_issue(input_data: dict[str, Any]) -> dict[str, Any]:
    """
    input: { title, description, issue_type, priority, labels, proposal_id }
    """
    if settings.use_stub_integrations:
        fake_key = f"{settings.jira_project_key}-{str(uuid4())[:4].upper()}"
        log.info("jira.stub_create", key=fake_key, title=input_data.get("title"))
        return {
            "success": True,
            "issue_key": fake_key,
            "issue_url": f"{settings.jira_base_url}/browse/{fake_key}",
            "stub": True,
        }

    # Real Jira REST API (v3)
    payload = {
        "fields": {
            "project":     {"key": settings.jira_project_key},
            "summary":     input_data.get("title", "EARB Action Item"),
            "description": {
                "type": "doc", "version": 1,
                "content": [{"type": "paragraph",
                              "content": [{"type": "text",
                                           "text": input_data.get("description", "")}]}]
            },
            "issuetype":   {"name": input_data.get("issue_type", "Task")},
            "priority":    {"name": input_data.get("priority", "Medium")},
            "labels":      input_data.get("labels", ["earb"]),
        }
    }
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{settings.jira_base_url}/rest/api/3/issue",
            headers={
                "Authorization": f"Bearer {settings.jira_token}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "success":   True,
            "issue_key": data["key"],
            "issue_url": f"{settings.jira_base_url}/browse/{data['key']}",
        }


CREATE_JIRA_ISSUE = ToolSpec(
    name="create_jira_issue",
    description="Create a Jira issue for an EARB action item.",
    handler=_create_jira_issue,
    cost_usd=0.0,
)

tool_registry.register(CREATE_JIRA_ISSUE)

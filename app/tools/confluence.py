"""Confluence tools — search_confluence used by agents for standards lookup.
update_confluence_page removed — Wiki.js page creation handled by n8n workflow.
"""
from __future__ import annotations

from typing import Any

import httpx
import structlog

from app.config import settings
from app.tools.registry import ToolSpec, tool_registry

log = structlog.get_logger(__name__)


async def _search_confluence(input_data: dict[str, Any]) -> dict[str, Any]:
    """
    input: { query, space_key, max_results }
    """
    if settings.use_stub_integrations:
        query = input_data.get("query", "")
        log.info("confluence.stub_search", query=query)
        return {
            "success": True,
            "results": [
                {"title": f"Architecture Standard — {query}",
                 "url": f"{settings.confluence_base_url}/wiki/spaces/EARB/pages/001",
                 "excerpt": f"Stub result for '{query}'. Relevant standards and guidelines..."},
                {"title": "Security Baseline Requirements",
                 "url": f"{settings.confluence_base_url}/wiki/spaces/EARB/pages/002",
                 "excerpt": "All systems must comply with ISO 27001 baseline controls..."},
            ],
            "stub": True,
        }

    cql = f'space="{input_data.get("space_key", settings.confluence_space_key)}" AND text~"{input_data.get("query", "")}"'
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"{settings.confluence_base_url}/rest/api/content/search",
            headers={"Authorization": f"Bearer {settings.confluence_token}"},
            params={"cql": cql, "limit": input_data.get("max_results", 5)},
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "success": True,
            "results": [
                {"title": r["title"],
                 "url": f"{settings.confluence_base_url}{r['_links']['webui']}",
                 "excerpt": r.get("excerpt", "")}
                for r in data.get("results", [])
            ],
        }


tool_registry.register(ToolSpec(
    name="search_confluence",
    description="Search Confluence for architecture standards and prior decisions.",
    handler=_search_confluence,
))

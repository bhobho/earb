"""Confluence tools — search pages and update decision records."""
from __future__ import annotations

from typing import Any
from uuid import uuid4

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


async def _update_confluence_page(input_data: dict[str, Any]) -> dict[str, Any]:
    """
    input: { page_title, content, proposal_id, decision }
    """
    if settings.use_stub_integrations:
        fake_id = str(uuid4())[:8]
        log.info("confluence.stub_update", title=input_data.get("page_title"))
        return {
            "success":  True,
            "page_id":  fake_id,
            "page_url": f"{settings.confluence_base_url}/wiki/spaces/EARB/pages/{fake_id}",
            "stub":     True,
        }

    # Create or update page
    title   = input_data.get("page_title", f"EARB Decision — {input_data.get('proposal_id')}")
    content = input_data.get("content", "")
    storage_content = f"""<h2>EARB Decision Record</h2>
<p><strong>Decision:</strong> {input_data.get('decision', 'PENDING')}</p>
<p><strong>Proposal:</strong> {input_data.get('proposal_id', '')}</p>
<ac:structured-macro ac:name="code"><ac:plain-text-body><![CDATA[{content}]]></ac:plain-text-body></ac:structured-macro>"""

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"{settings.confluence_base_url}/rest/api/content",
            headers={
                "Authorization": f"Bearer {settings.confluence_token}",
                "Content-Type": "application/json",
            },
            json={
                "type": "page",
                "title": title,
                "space": {"key": settings.confluence_space_key},
                "body": {"storage": {"value": storage_content, "representation": "storage"}},
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "success":  True,
            "page_id":  data["id"],
            "page_url": f"{settings.confluence_base_url}{data['_links']['webui']}",
        }


SEARCH_CONFLUENCE = ToolSpec(
    name="search_confluence",
    description="Search Confluence for architecture standards and prior decisions.",
    handler=_search_confluence,
)

UPDATE_CONFLUENCE_PAGE = ToolSpec(
    name="update_confluence_page",
    description="Create or update a Confluence page with the EARB decision record.",
    handler=_update_confluence_page,
)

tool_registry.register(SEARCH_CONFLUENCE)
tool_registry.register(UPDATE_CONFLUENCE_PAGE)

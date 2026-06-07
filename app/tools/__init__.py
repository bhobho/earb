# Import tool modules to trigger registration
# Only tools actively used are registered — jira/slack/confluence removed (n8n handles integrations)
import app.tools.confluence  # noqa: F401  ← search_confluence used by agents for standards lookup
import app.tools.storage     # noqa: F401  ← store_decision persists to local DB
import app.tools.n8n         # noqa: F401  ← n8n_fanout + n8n_fetch_issues

from app.tools.registry import tool_registry

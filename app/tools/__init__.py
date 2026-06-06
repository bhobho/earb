# Import all tool modules to trigger registration
import app.tools.jira        # noqa: F401
import app.tools.confluence  # noqa: F401
import app.tools.slack       # noqa: F401
import app.tools.storage     # noqa: F401
import app.tools.n8n         # noqa: F401

from app.tools.registry import tool_registry

"""
tool_base.py
------------
Base class for all AgentDesk tools. A tool never raises: errors come back in ToolResult.
"""
import logging
from typing import Any, Dict

logger = logging.getLogger("agentdesk.tools")


class NotFound(ValueError):
    """The requested record does not exist. Different from a failed lookup."""


class ToolResult:
    def __init__(self, success: bool, data: Any = None, error: str = None,
                 tool_name: str = "", not_found: bool = False):
        self.success = success
        self.data = data
        self.error = error
        self.tool_name = tool_name
        self.not_found = not_found

    def to_dict(self) -> Dict:
        return {"success": self.success, "data": self.data, "error": self.error, "tool": self.tool_name}


class BaseTool:
    def _call(self, tool_name: str, fn, *args, **kwargs) -> ToolResult:
        try:
            return ToolResult(success=True, data=fn(*args, **kwargs), tool_name=tool_name)
        except NotFound as e:
            return ToolResult(success=False, error=str(e), tool_name=tool_name, not_found=True)
        except Exception as e:
            logger.error(f"[{tool_name}] ERROR: {e}")
            return ToolResult(success=False, error=str(e), tool_name=tool_name)

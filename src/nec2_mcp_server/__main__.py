"""Allow running the NEC2 MCP Server as a module: python -m nec2_mcp_server."""

from .server import mcp

mcp.run()

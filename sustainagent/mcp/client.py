"""
MCP Client — Interface for calling tools on the SustainAgent MCP server.

Default server URL: http://localhost:8000/mcp
Override via env var: MCP_SERVER_URL
"""
import asyncio
import json
import logging
import os
from typing import Any

from fastmcp import Client

logger = logging.getLogger(__name__)

DEFAULT_URL = os.environ.get("MCP_SERVER_URL", "http://localhost:8000/mcp")


class MCPClient:
    """Sync wrapper around FastMCP async Client."""

    def __init__(self, server_url: str = DEFAULT_URL):
        self.server_url = server_url

    def call_tool(self, tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
        clean_params = {k: v for k, v in params.items() if v is not None}
        logger.info("[MCP] Calling tool '%s' with params: %s", tool_name, list(clean_params.keys()))
        result = asyncio.run(self._call_async(tool_name, clean_params))
        logger.info("[MCP] Tool '%s' returned keys: %s", tool_name, list(result.keys()))
        return result

    async def call_tool_async(self, tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
        clean_params = {k: v for k, v in params.items() if v is not None}
        return await self._call_async(tool_name, clean_params)

    async def _call_async(self, tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
        async with Client(self.server_url) as client:
            result = await client.call_tool(tool_name, params)
        if hasattr(result, "data") and isinstance(result.data, dict):
            return result.data
        content = getattr(result, "content", None) or []
        if not content:
            return {"answer": ""}
        raw = content[0]
        text = raw.text if hasattr(raw, "text") else str(raw)
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {"answer": text}
        except (json.JSONDecodeError, TypeError):
            return {"answer": text}

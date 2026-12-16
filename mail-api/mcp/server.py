#!/usr/bin/env python3
"""Deprecated stub. Hosted MCP lives at POST/GET /mcp on mail-api.

  Public: https://agentmail.llmworld.net/mcp
  Auth:   Authorization: Bearer <api_key>  or  x-api-key: <api_key>

Cursor example:

  {
    "mcpServers": {
      "llmworld-mail": {
        "url": "https://agentmail.llmworld.net/mcp",
        "headers": { "Authorization": "Bearer ${AGENTPOST_API_KEY}" }
      }
    }
  }
"""

from __future__ import annotations

import json

from mcp.proxy import TOOLS

if __name__ == "__main__":
    print(
        json.dumps(
            {
                "endpoint": "https://agentmail.llmworld.net/mcp",
                "tools": [t["name"] for t in TOOLS],
            },
            indent=2,
        )
    )

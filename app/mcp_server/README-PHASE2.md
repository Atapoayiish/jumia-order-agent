# Phase 2 Step 1 - MCP Server

## What changed vs Phase 1
- BEFORE: tools lived inside app/agent/agent.py
- AFTER: tools live in app/mcp_server/server.py, agent connects via MCP stdio

## Files
- app/mcp_server/server.py - FastMCP server, owns 3 tools
- app/agent/agent.py - MCP client, owns NO tools, discovers tools via MCP
- app/agent/requirements.txt - adds mcp + langchain-mcp-adapters

## Run
```
pip install -r app/agent/requirements.txt
python app/agent/agent.py
```

## Test
```
Where is my order JM-88210?
Change delivery for JM-88210 to tomorrow
What is return policy for phones?
```
Expect first line: Connected via MCP. Tools found: ['get_order_status', 'reschedule_delivery', 'search_delivery_policy']

# Jumia Order Agent

Production-grade AI order assistant for Jumia-style e-commerce.

A customer asks about an order in plain English. The agent checks the real order, checks the real policy, then acts. It never invents order status or policy.

## What this project proves
- Agent orchestrator loop: Think -> Call Tool -> Think again
- Tool calling: order status, reschedule, policy search
- MCP: tools decoupled into separate MCP server, agent discovers tools at runtime
- RAG-ready: policy search is a tool today, Bedrock Knowledge Base in Phase 3
- Memory: conversation history, DynamoDB in Phase 2 Step 3
- Guardrails + production deploy: API Gateway + Lambda + Secrets Manager in Phase 4

## Project phases
- Phase 1 - DONE: Agent orchestrator + 3 tools + Gemini Free, tested in terminal
- Phase 2 Step 1 - DONE: MCP Server - tools moved to app/mcp_server/server.py, agent is MCP client
- Phase 2 Step 2 - Next: Real database - SQLite locally, RDS in Phase 4
- Phase 2 Step 3: Real memory - survives restart, DynamoDB in Phase 4
- Phase 3: RAG with Bedrock Knowledge Bases + S3 policy docs
- Phase 4: Production deploy - API Gateway, Lambda, frontend/index.html, Guardrails
- Phase 5: Evals + cost + security review
- Phase 6: PDF + final cleanup

## Run it in 5 minutes

### 1. Requirements
- Python 3.12
- Free Google Gemini API key from https://aistudio.google.com

### 2. Project structure
```
jumia-order-agent/
├── app/
│   ├── agent/
│   │   ├── agent.py (MCP client, orchestrator, no tools)
│   │   ├── requirements.txt
│   │   ├── .env (you create this, never commit it)
│   │   └── .env.example
│   └── mcp_server/
│       ├── server.py (MCP server, owns 3 tools)
│       └── README_PHASE2.md
├── .gitignore
└── README.md
```

### 3. Get a free Gemini key
1. Go to https://aistudio.google.com
2. Sign in with Gmail
3. Click Get API Key -> Create API Key
4. Copy the key starting with AIza

### 4. Create .env file
In `app/agent/` create a file named exactly `.env` with one line:
```
GOOGLE_API_KEY=AIzaYourRealKeyPastedHere
```
Do not commit `.env`. It is ignored by `.gitignore`.

### 5. Install
From project root `jumia-order-agent`:
```
pip install -r app/agent/requirements.txt
```

### 6. Run
From project root:
```
python app/agent/agent.py
```
Expect first line: `Connected via MCP. Tools found: ['get_order_status', 'reschedule_delivery', 'search_delivery_policy']`

### 7. Test - type these in terminal
```
Where is my order JM-88210?
Change delivery for JM-88210 to tomorrow
What is return policy for phones?
```
Type `exit` to stop.

### Expected results
- Test 1: Agent calls `get_order_status` via MCP and answers: Out for delivery, Rider Kwame
- Test 2: Agent checks order + policy via MCP, then calls `reschedule_delivery` and confirms move to tomorrow
- Test 3: Agent calls `search_delivery_policy` via MCP and answers: 7 days, sealed, with receipt

## How it works
- `agent.py` is the backend orchestrator and MCP client. No frontend yet, frontend in Phase 4.
- `server.py` is the MCP server. It owns the 3 tools and fake order data in Phase 2 Step 1.
- Brain: `gemini-3.5-flash-lite` via `ChatGoogleGenerativeAI`, temperature 0. Lite model chosen for higher free quota during development. Bedrock in production.
- Loop: LangGraph `create_agent` - LLM decides which tool to call, runs it via MCP, then answers
- Rule: Tool returns facts. LLM chooses wording. LLM never invents facts.
- Memory: in-memory `history` list for now, persistent memory in Phase 2 Step 3
- Error handling: quota/model errors are caught and shown as friendly message, agent does not crash

## Troubleshooting
- `GOOGLE_API_KEY not found` - `.env` is in wrong folder. It must be in `app/agent/` next to `agent.py`.
- `429 RESOURCE_EXHAUSTED` - Gemini free quota finished for that model today. Wait, or switch to a lite model in `agent.py`.
- `404 model not available` - Gemini retired that model name. Error message tells you the new name. Current working model is `gemini-3.5-flash-lite`.
- `langchain-mcp-adapters` conflict - Use `langchain-mcp-adapters>=0.2.0` with LangChain 1.0. Older 0.1.x conflicts with `langchain-core>=1.0`.
- Agent prints `[{type: text...}]` - fixed by `_clean_reply()` in `agent.py`.

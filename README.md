# Jumia Order Agent

Production-grade AI order assistant for Jumia-style e-commerce.

A customer asks about an order in plain English. The agent checks the real order, checks the real policy, then acts. It never invents order status or policy.

## What this project proves
- Agent orchestrator loop: Think -> Call Tool -> Think again
- Tool calling: order status, reschedule, policy search
- MCP: tools decoupled into separate MCP server, agent discovers tools at runtime
- Real database: orders in SQLite, reschedule survives restart. RDS Postgres in Phase 4
- Real memory: chat in SQLite, agent remembers context after restart. DynamoDB in Phase 4
- RAG: policy docs in docs/policies, local Gemini embeddings retrieval proven, Bedrock Knowledge Base Terraform applied with S3 Vectors
- Guardrails + production deploy: API Gateway + Lambda + Secrets Manager in Phase 4

## Project phases
- Phase 1 - DONE: Agent orchestrator + 3 tools + Gemini Free, tested in terminal
- Phase 2 - DONE: MCP Server + real database (SQLite) + real memory (SQLite)
- Phase 3 - DONE (local) / Bedrock pending AWS account hold: Local RAG proven, Bedrock Knowledge Base + S3 Vectors Terraform applied, ingestion blocked by AWS Bedrock Runtime account restriction, support case submitted
- Phase 4 - Next: Production deploy - API Gateway, Lambda, frontend/index.html, Guardrails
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
│   │   ├── agent.py (MCP client, orchestrator, persistent memory)
│   │   ├── requirements.txt
│   │   ├── .env (you create this, never commit it)
│   │   └── .env.example
│   └── mcp_server/
│       ├── server.py (MCP server, owns 3 tools, SQLite orders)
│       └── README_PHASE2.md
├── infra/
│   └── bedrock-rag/
│       └── main.tf (S3, S3 Vectors, IAM, Bedrock Knowledge Base)
├── docs/
│   └── policies/ (delivery.txt, returns.txt, warranty.txt)
├── .gitignore
└── README.md
```
Local files created on first run, not committed: `app/mcp_server/jumia.db`, `app/agent/memory.db`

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
Expect first lines:
```
Connected via MCP. Tools found: ['get_order_status', 'reschedule_delivery', 'search_delivery_policy']
Memory loaded: 0 messages from previous chats.
```

### 7. Test - type these in terminal
```
forget
Where is my order JM-88210?
Change delivery for JM-88210 to tomorrow
What is return policy for phones?
Can I return opened earbuds after 10 days?
I live on 3rd floor, will rider carry my fridge upstairs?
exit
```
Then run again and test memory + database persistence:
```
python app/agent/agent.py
Where is my order JM-88210?
Change it to Friday
exit
```
Type `forget` to clear memory. Type `exit` to stop.

### Expected results
- Test 1: Agent calls `get_order_status` via MCP and answers: Out for delivery, Rider Kwame
- Test 2: Agent checks order + policy via MCP, then calls `reschedule_delivery` and confirms move to tomorrow
- Test 3: Agent calls `search_delivery_policy` via MCP RAG and answers from docs: 7 days, sealed, with receipt
- Test 3b: Opened earbuds cannot be returned once unsealed for hygiene, warranty repair instead
- Test 3c: Fridge delivered to ground floor only, customer arranges help upstairs
- Test 4, after restart: Order still shows tomorrow, because SQLite database remembered
- Test 5, after restart: Agent understands "Change it to Friday" means JM-88210, because SQLite memory remembered chat

## How it works
- `agent.py` is the backend orchestrator and MCP client. No frontend yet, frontend in Phase 4.
- `server.py` is the MCP server. It owns the 3 tools and SQLite order database.
- Brain: `gemini-3.5-flash-lite` via `ChatGoogleGenerativeAI`, temperature 0. Lite model chosen for higher free quota during development. Bedrock in production.
- Loop: LangGraph `create_agent` - LLM decides which tool to call, runs it via MCP, then answers
- Rule: Tool returns facts. LLM chooses wording. LLM never invents facts.
- Database: SQLite `jumia.db` in `app/mcp_server/`, seeded with JM-88210 and JM-88211 on first run
- Memory: SQLite `memory.db` in `app/agent/`, last 20 messages loaded on start, session `demo-user`
- RAG local: docs/policies chunked by paragraph, Gemini text-embedding-004 embeddings, cosine similarity top 3, LLM answers only from retrieved chunks
- RAG Bedrock: infra/bedrock-rag/main.tf creates S3 policy bucket, S3 Vectors index (1024 dim, cosine), IAM role, Bedrock Knowledge Base with Titan Embed Text V2. Apply succeeded with 10 resources. Ingestion currently blocked by AWS account-level Bedrock Runtime restriction (Operation not allowed) despite AdministratorAccess, support case submitted. Fallback is S3 Vectors + Gemini embeddings, no OpenSearch hourly cost.
- Error handling: quota/model errors are caught and shown as friendly message, agent does not crash

## Troubleshooting
- `GOOGLE_API_KEY not found` - `.env` is in wrong folder. It must be in `app/agent/` next to `agent.py`.
- `429 RESOURCE_EXHAUSTED` - Gemini free quota finished for that model today. Wait, or switch to a lite model in `agent.py`.
- `404 model not available` - Gemini retired that model name. Error message tells you the new name. Current working model is `gemini-3.5-flash-lite`.
- `langchain-mcp-adapters` conflict - Use `langchain-mcp-adapters>=0.2.0` with LangChain 1.0. Older 0.1.x conflicts with `langchain-core>=1.0`.
- Agent prints `[{type: text...}]` - fixed by `_clean_reply()` in `agent.py`.
- Order date did not reset - That is correct, database persists. Delete `app/mcp_server/jumia.db` to reset seed data, or type a new reschedule date.
- Agent remembers old chat - Type `forget` in terminal to clear memory.

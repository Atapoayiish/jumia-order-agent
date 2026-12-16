# Jumia Order Agent

Production-grade AI order assistant for Jumia-style e-commerce.

A customer asks about an order in plain English. The agent checks the real order, checks the real policy, then acts. It never invents order status or policy.

## What this project proves
- Agent orchestrator loop: Think -> Call Tool -> Think again
- Tool calling: order status, reschedule, policy search
- RAG-ready: policy search is a tool today, Bedrock Knowledge Base in Phase 3
- MCP-ready: tools move to MCP server in Phase 2
- Memory: conversation history, DynamoDB in Phase 2
- Guardrails + production deploy: API Gateway + Lambda + Secrets Manager in Phase 4

## Project phases
- Phase 1 - DONE: Agent orchestrator + 3 tools + Gemini Free, tested in terminal
- Phase 2 - Next: MCP Server + real database + real memory
- Phase 3: RAG with Bedrock Knowledge Bases + S3 policy docs
- Phase 4: Production deploy - API Gateway, Lambda, frontend/index.html, Guardrails
- Phase 5: Evals + cost + security review
- Phase 6: PDF + final cleanup

## Phase 1 - Run it in 5 minutes

### 1. Requirements
- Python 3.12
- Free Google Gemini API key from https://aistudio.google.com

### 2. Create folders and files
Project structure for Phase 1:
```
jumia-order-agent/
├── app/
│   └── agent/
│       ├── agent.py
│       ├── requirements.txt
│       ├── .env (you create this, never commit it)
│       └── .env.example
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

### 7. Test - type these in terminal
```
Where is my order JM-88210?
Change delivery for JM-88210 to tomorrow
What is return policy for phones?
```
Type `exit` to stop.

### Expected results
- Test 1: Agent calls `get_order_status` and answers: Out for delivery, Rider Kwame
- Test 2: Agent checks order + policy, then calls `reschedule_delivery` and confirms move to tomorrow
- Test 3: Agent calls `search_delivery_policy` and answers: 7 days, sealed, with receipt

## How it works
- `agent.py` is the backend orchestrator. No frontend in Phase 1.
- Brain: `gemini-3.8-flash` via `ChatGoogleGenerativeAI`, temperature 0
- Loop: LangGraph `create_agent` - LLM decides which tool to call, runs it, then answers
- Tools: `get_order_status`, `reschedule_delivery`, `search_delivery_policy`
- Rule: Tool returns facts. LLM chooses wording. LLM never invents facts.
- Memory: in-memory `history` list in Phase 1, DynamoDB in Phase 2

## Troubleshooting
- `GOOGLE_API_KEY not found` - `.env` is in wrong folder. It must be in `app/agent/` next to `agent.py`.
- `404 model not available` - Gemini retired that model name. Current working model is `gemini-3.8-flash` in `agent.py`.
- Agent prints `[{type: text...}]` - fixed by `_clean_reply()` in `agent.py`, which extracts only text blocks from Gemini 3.8 response.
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
- - - Phase 4 - DONE: Production deploy live eu-west-1 (S3 frontend + API Gateway + Lambda + DynamoDB + SSM) + Guardrails (validation, CORS, throttling)
- Phase 5 - DONE: Evals 8/8 passed + cost and security review in docs/cost-security-review.md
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
## Phase 4 - Production deployment on AWS (eu-west-1)

Phase 4 moves the agent from laptop to AWS. Same agent logic, production services.

```text
Browser -> S3 static frontend -> API Gateway POST /chat -> Lambda -> Gemini
                                                              |-> DynamoDB jumia-orders
                                                              |-> SSM Parameter Store (Gemini key)
                                                              |-> docs/policies/*.txt (RAG, bundled in zip)
```

Live demo:
- Frontend: http://jumia-order-agent-frontend-atapoayiish.s3-website-eu-west-1.amazonaws.com
- API: https://soi2helaq6.execute-api.eu-west-1.amazonaws.com/chat

### Step 2a - DynamoDB and SSM

Terraform in `infra/production/main.tf` creates:
- DynamoDB table `jumia-orders`, seeded with JM-88210 (Phone, Kwame, Monday) and JM-88211 (Shoes, Ama, Delivered)
- DynamoDB table `jumia-memory`
- SSM parameter `/jumia-order-agent/google-api-key`

The real Gemini key is set in AWS Console under Systems Manager > Parameter Store. It is never committed to GitHub and never written in Terraform. Terraform uses `ignore_changes` so apply does not overwrite the console value.

```powershell
cd infra/production
terraform init
terraform plan
terraform apply
aws dynamodb scan --table-name jumia-orders --region eu-west-1 --output table
```

### Step 2b - Lambda handler and packaging

`app/lambda_handler/handler.py` is the production handler. It uses direct tools, not MCP subprocess, because Lambda is ephemeral and stateless. Orders come from DynamoDB with boto3. The Gemini key is fetched from SSM with decryption and cached in the warm container. Policy documents are bundled in the zip for RAG.

Test locally first:
```powershell
python -c "from app.lambda_handler.handler import lambda_handler; print(lambda_handler({'message':'Where is my order JM-88210?','history':[]}, None))"
```

Package Linux wheels. Do not use plain pip install on Windows, that downloads win_amd64 wheels and Lambda Linux will fail to import binary packages like pydantic-core and cryptography.

```powershell
New-Item -ItemType Directory -Force build/package
pip install -r requirements-lambda.txt -t build/package --platform manylinux2014_x86_64 --only-binary=:all: --python-version 3.12 --implementation cp --abi cp312
New-Item -ItemType Directory -Force build/package/app/lambda_handler
New-Item -ItemType Directory -Force build/package/docs/policies
Copy-Item app/lambda_handler/handler.py build/package/app/lambda_handler/handler.py
Copy-Item app/lambda_handler/__init__.py build/package/app/lambda_handler/__init__.py
New-Item -ItemType File -Force build/package/app/__init__.py
Copy-Item docs/policies/*.txt build/package/docs/policies/
Compress-Archive -Path build/package/* -DestinationPath build/lambda.zip -Force
```

Zip contents, not the package folder. Result was 30.43 MB, under the 50 MB Lambda direct zip limit. `build/` and `*.zip` are in `.gitignore`.

### Step 2c - Lambda, API Gateway, S3 frontend

Terraform adds IAM role with least privilege for DynamoDB, SSM and CloudWatch Logs, Lambda `jumia-order-agent` python3.12 timeout 60 memory 512, HTTP API Gateway route `POST /chat`, and S3 website bucket for `frontend/index.html`.

Important lesson: direct Lambda zip upload failed with `InvalidSignatureException: Signature expired` because the 30 MB upload took over 12 minutes on a slow connection. Fix used in production: upload `lambda.zip` to a private S3 code bucket first, then Lambda uses `s3_bucket` and `s3_key`.

```powershell
cd infra/production
terraform fmt
terraform validate
terraform plan
terraform apply
```

Update `frontend/index.html` API_URL to the `api_url` output, then re-upload only the frontend:
```powershell
terraform apply "-target=aws_s3_object.index_html"
```

Test API:
```powershell
Invoke-RestMethod -Method Post -Uri "https://soi2helaq6.execute-api.eu-west-1.amazonaws.com/chat" -ContentType "application/json" -Body '{"message":"Where is my order JM-88210?","history":[]}'
```

Expected: order JM-88210 Phone, out for delivery with Kwame, scheduled Monday. Same result in browser from the S3 frontend URL.

### Cost and cleanup

Lambda, API Gateway, DynamoDB on-demand and S3 are pay per use and near zero at demo traffic. To remove production resources:
```powershell
cd infra/production
terraform destroy
```
### Step 3 - Guardrails

Guardrails are in two places.

In `app/lambda_handler/handler.py`:
- Message must be text, not empty, maximum 500 characters
- Prompt injection phrases blocked before Gemini call, for example ignore previous instructions, system prompt, api key
- Order ID must match format JM- plus 5 digits
- Reschedule date must be a weekday name or tomorrow
- History sanitized to last 10 user or assistant messages
- Internal errors hidden from customer, invalid JSON returns 400

In Terraform API Gateway:
- CORS allow_origins tightened from * to only the S3 frontend origin
- Throttling rate limit 5 requests per second, burst limit 10

Repack after handler change, libraries already in build/package:
```powershell
Copy-Item app/lambda_handler/handler.py build/package/app/lambda_handler/handler.py -Force
Compress-Archive -Path build/package/* -DestinationPath build/lambda.zip -Force
cd infra/production
terraform fmt
terraform plan
terraform apply
```
## Phase 5 - Evals, cost, security
Run python evals/run_evals.py, result 8/8 passed.
Full cost and security review: docs/cost-security-review.md
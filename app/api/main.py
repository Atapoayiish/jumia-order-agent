"""
JUMIA ORDER AGENT - Phase 4 Step 1 - LOCAL API
Mama: Shop counter. Frontend talks to this counter, counter talks to Worker.
Tech: FastAPI POST /chat, direct tools (no MCP subprocess), Gemini, SQLite orders.
Run from project root: uvicorn app.api.main:app --reload --port 8000
Then open frontend/index.html in browser.
"""
import os, sqlite3, glob, json, math, urllib.request
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.agents import create_agent
from langchain.tools import tool

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "agent", ".env"))

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "mcp_server", "jumia.db"))
POLICY_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "docs", "policies"))

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@tool
def get_order_status(order_id: str) -> str:
    """Get status of a Jumia order. Input: order_id like JM-88210"""
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    conn.close()
    if not row:
        return f"Order {order_id} not found."
    return f"Order {row['order_id']}: {row['item']}, Status={row['status']}, Rider={row['rider']}, Delivery={row['delivery_date']}, CanReschedule={bool(row['can_reschedule'])}"

@tool
def reschedule_delivery(order_id: str, new_date: str) -> str:
    """Reschedule delivery. Use only after checking order and policy. Input: order_id, new_date"""
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if not row:
        conn.close()
        return f"Order {order_id} not found."
    if not row["can_reschedule"]:
        conn.close()
        return f"Cannot reschedule {order_id} because status is {row['status']}."
    conn.execute("UPDATE orders SET delivery_date = ? WHERE order_id = ?", (new_date, order_id))
    conn.commit()
    conn.close()
    return f"Done. Order {order_id} moved to {new_date}. Rider {row['rider']} will be notified."

_chunks = []
_vectors = []
def _embed(text):
    key = os.getenv("GOOGLE_API_KEY", "")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent?key={key}"
    data = json.dumps({"content": {"parts": [{"text": text}]}}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["embedding"]["values"]

def _cosine(a, b):
    dot = sum(x*y for x, y in zip(a, b))
    na = math.sqrt(sum(x*x for x in a))
    nb = math.sqrt(sum(y*y for y in b))
    return dot/(na*nb) if na and nb else 0

@tool
def search_delivery_policy(query: str) -> str:
    """Search Jumia policy documents using RAG. Input: full user question"""
    global _chunks, _vectors
    if not _chunks:
        for path in sorted(glob.glob(os.path.join(POLICY_DIR, "*.txt"))):
            for para in open(path, encoding="utf-8").read().split("\n\n"):
                if para.strip():
                    _chunks.append((os.path.basename(path), para.strip()))
        try:
            _vectors = [_embed(c[1]) for c in _chunks]
        except Exception:
            _vectors = []
    if _vectors:
        try:
            qv = _embed(query)
            scored = sorted(range(len(_chunks)), key=lambda i: _cosine(qv, _vectors[i]), reverse=True)[:3]
            return "\n\n".join(f"[{_chunks[i][0]}] {_chunks[i][1]}" for i in scored)
        except Exception:
            pass
    words = [w for w in query.lower().split() if len(w) > 3]
    scored = sorted(_chunks, key=lambda c: sum(w in c[1].lower() for w in words), reverse=True)[:3]
    return "\n\n".join(f"[{n}] {t}" for n, t in scored)

SYSTEM_PROMPT = "You are Jumia Order Assistant. Always check get_order_status before rescheduling. Always check search_delivery_policy before promising anything. Never invent order status or policy. Use only tool results. Answer in short, friendly English."

model = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
agent = create_agent(model, tools=[get_order_status, reschedule_delivery, search_delivery_policy])

app = FastAPI(title="Jumia Order Agent API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class ChatRequest(BaseModel):
    message: str
    history: list = []

def clean_reply(raw):
    if isinstance(raw, str):
        return raw
    if isinstance(raw, list):
        parts = []
        for block in raw:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts).strip() if parts else str(raw)
    return str(raw)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat")
async def chat(req: ChatRequest):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(req.history[-20:])
    messages.append({"role": "user", "content": req.message})
    try:
        result = await agent.ainvoke({"messages": messages})
        return {"reply": clean_reply(result["messages"][-1].content)}
    except Exception as e:
        return {"reply": f"Sorry, Gemini quota or API error: {e}"}

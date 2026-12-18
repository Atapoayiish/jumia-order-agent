"""
JUMIA ORDER AGENT - Phase 3 Step 1 - MCP SERVER + SQLITE + LOCAL RAG
Mama: Tool Room now has a notebook (SQLite file). Orders survive restart.
Tech: FastMCP server, tools read/write SQLite jumia.db next to this file.
In Phase 4, SQLite becomes RDS Postgres - same SQL, cloud version.
"""
import os
import sqlite3
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("jumia-order-tools")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jumia.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            item TEXT,
            status TEXT,
            rider TEXT,
            can_reschedule INTEGER,
            delivery_date TEXT
        )
    """)
    # Seed only if table is empty, so reschedule is not wiped on restart
    count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if count == 0:
        conn.executemany(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("JM-88210", "Phone", "Out for delivery", "Kwame", 1, "today"),
                ("JM-88211", "Shoes", "Delivered", "Ama", 0, "yesterday"),
            ],
        )
        conn.commit()
    conn.close()

init_db()


# ---------- PHASE 3 STEP 1: LOCAL RAG ----------
# Mama: Library search. Find closest policy paragraph by meaning, not keyword.
# Tech: Chunk docs/policies/*.txt, embed with Gemini, cosine similarity, top 3.
# Phase 3 Step 2: same tool calls Bedrock Knowledge Base Retrieve instead.
import glob, json, math, urllib.request

POLICY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "policies")
_chunks = []
_chunk_vectors = []

def _load_api_key():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent", ".env")
    try:
        for line in open(env_path):
            if line.strip().startswith("GOOGLE_API_KEY="):
                return line.strip().split("=",1)[1].strip()
    except Exception:
        pass
    return os.getenv("GOOGLE_API_KEY","")

def _embed(text):
    key = _load_api_key()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent?key={key}"
    data = json.dumps({"content":{"parts":[{"text":text}]}}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["embedding"]["values"]

def _cosine(a,b):
    dot=sum(x*y for x,y in zip(a,b))
    na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(y*y for y in b))
    return dot/(na*nb) if na and nb else 0

def _load_policies():
    global _chunks, _chunk_vectors
    if _chunks:
        return
    for path in sorted(glob.glob(os.path.join(POLICY_DIR,"*.txt"))):
        text=open(path,encoding="utf-8").read()
        for para in text.split("\n\n"):
            para=para.strip()
            if para:
                _chunks.append((os.path.basename(path), para))
    try:
        _chunk_vectors=[_embed(c[1]) for c in _chunks]
    except Exception:
        _chunk_vectors=[]


@mcp.tool()
def get_order_status(order_id: str) -> str:
    """Get status of a Jumia order. Use when user asks where is my order. Input: order_id like JM-88210"""
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    conn.close()
    if not row:
        return f"Order {order_id} not found."
    return f"Order {row['order_id']}: {row['item']}, Status={row['status']}, Rider={row['rider']}, Delivery={row['delivery_date']}, CanReschedule={bool(row['can_reschedule'])}"

@mcp.tool()
def reschedule_delivery(order_id: str, new_date: str) -> str:
    """Reschedule delivery to a new date. Use only after checking get_order_status and policy. Input: order_id, new_date like tomorrow"""
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if not row:
        conn.close()
        return f"Order {order_id} not found."
    if not row["can_reschedule"]:
        status = row["status"]
        conn.close()
        return f"Cannot reschedule {order_id} because status is {status}."
    conn.execute("UPDATE orders SET delivery_date = ? WHERE order_id = ?", (new_date, order_id))
    conn.commit()
    rider = row["rider"]
    conn.close()
    return f"Done. Order {order_id} moved to {new_date}. Rider {rider} will be notified."

@mcp.tool()
def search_delivery_policy(query: str) -> str:
    """Search Jumia policy documents using RAG. Use for any delivery, return, refund, warranty question. Input: full user question"""
    _load_policies()
    if not _chunks:
        return "No policy documents found in docs/policies."
    if _chunk_vectors:
        try:
            qv=_embed(query)
            scored=sorted(range(len(_chunks)), key=lambda i:_cosine(qv,_chunk_vectors[i]), reverse=True)[:3]
            return "\n\n".join(f"[{_chunks[i][0]}] {_chunks[i][1]}" for i in scored)
        except Exception as e:
            pass
    # Fallback keyword search if embedding API unavailable
    words=[w for w in query.lower().split() if len(w)>3]
    scored=sorted(_chunks, key=lambda c: sum(w in c[1].lower() for w in words), reverse=True)[:3]
    return "\n\n".join(f"[{name}] {text}" for name,text in scored)

if __name__ == "__main__":
    mcp.run()

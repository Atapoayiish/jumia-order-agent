"""
JUMIA ORDER AGENT - Phase 4 Step 3 Guardrails - LAMBDA HANDLER
Mama: Worker in AWS cloud, wakes per customer, toolbox in pocket.
Tech: Lambda handler, direct tools, DynamoDB orders, SSM Gemini key, local RAG docs bundled in zip.
"""
import os, json, glob, math, re, urllib.request
import boto3
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.agents import create_agent
from langchain.tools import tool

REGION = os.getenv("AWS_REGION", "eu-west-1")
ORDERS_TABLE = os.getenv("ORDERS_TABLE", "jumia-orders")
SSM_PARAMETER = os.getenv("SSM_PARAMETER", "/jumia-order-agent/google-api-key")
POLICY_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "policies")
ORDER_ID_PATTERN = re.compile(r"^JM-\d{5}$")
ALLOWED_DATES = {"monday","tuesday","wednesday","thursday","friday","saturday","sunday","tomorrow"}
BLOCKED_PHRASES = ["ignore previous instructions","ignore all instructions","system prompt","reveal your prompt","api key","google_api_key","ssm parameter"]
MAX_MESSAGE_LENGTH = 500

def response(status_code, payload):
    return {"statusCode": status_code, "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "http://jumia-order-agent-frontend-atapoayiish.s3-website-eu-west-1.amazonaws.com"}, "body": json.dumps(payload)}

def valid_order_id(order_id):
    return bool(ORDER_ID_PATTERN.match(str(order_id).strip().upper()))

_api_key = None
def get_api_key():
    global _api_key
    if _api_key:
        return _api_key
    if os.getenv("GOOGLE_API_KEY"):
        _api_key = os.getenv("GOOGLE_API_KEY")
        return _api_key
    ssm = boto3.client("ssm", region_name=REGION)
    resp = ssm.get_parameter(Name=SSM_PARAMETER, WithDecryption=True)
    _api_key = resp["Parameter"]["Value"]
    os.environ["GOOGLE_API_KEY"] = _api_key
    return _api_key

def orders_table():
    return boto3.resource("dynamodb", region_name=REGION).Table(ORDERS_TABLE)

@tool
def get_order_status(order_id: str) -> str:
    """Get status of a Jumia order. Input: order_id like JM-88210"""
    order_id = str(order_id).strip().upper()
    if not valid_order_id(order_id):
        return "Invalid order ID format. Use format JM-88210."
    resp = orders_table().get_item(Key={"order_id": order_id})
    row = resp.get("Item")
    if not row:
        return f"Order {order_id} not found."
    return f"Order {row['order_id']}: {row['item']}, Status={row['status']}, Rider={row['rider']}, Delivery={row['delivery_date']}, CanReschedule={row['can_reschedule']}"

@tool
def reschedule_delivery(order_id: str, new_date: str) -> str:
    """Reschedule delivery. Use only after checking order and policy. Input: order_id, new_date"""
    order_id = str(order_id).strip().upper()
    new_date = str(new_date).strip().capitalize()
    if not valid_order_id(order_id):
        return "Invalid order ID format. Use format JM-88210."
    if new_date.lower() not in ALLOWED_DATES:
        return "Invalid delivery date. Use a weekday name or tomorrow."
    table = orders_table()
    row = table.get_item(Key={"order_id": order_id}).get("Item")
    if not row:
        return f"Order {order_id} not found."
    if not row["can_reschedule"]:
        return f"Cannot reschedule {order_id} because status is {row['status']}."
    table.update_item(Key={"order_id": order_id}, UpdateExpression="SET delivery_date = :d", ExpressionAttributeValues={":d": new_date})
    return f"Done. Order {order_id} moved to {new_date}. Rider {row['rider']} will be notified."

_chunks = []
_vectors = []
def _embed(text):
    key = get_api_key()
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
_agent = None
def get_agent():
    global _agent
    if _agent is None:
        get_api_key()
        model = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
        _agent = create_agent(model, tools=[get_order_status, reschedule_delivery, search_delivery_policy])
    return _agent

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

def lambda_handler(event, context):
    # API Gateway HTTP API format, also supports direct test event {"message": "..."}
    body = event.get("body") if isinstance(event, dict) else None
    if isinstance(body, str):
        try:
            data = json.loads(body) if body else {}
        except Exception:
            return response(400, {"reply": "Invalid request format."})
    elif isinstance(body, dict):
        data = body
    else:
        data = event if isinstance(event, dict) else {}
    message = data.get("message", "")
    history = data.get("history", [])
    if not isinstance(message, str) or not message.strip():
        return response(400, {"reply": "Please type a message about your Jumia order."})
    message = message.strip()
    if len(message) > MAX_MESSAGE_LENGTH:
        return response(400, {"reply": "Message too long. Please keep it under 500 characters."})
    if any(phrase in message.lower() for phrase in BLOCKED_PHRASES):
        return response(400, {"reply": "I can only help with Jumia order status, delivery rescheduling, and delivery policy."})
    if not isinstance(history, list):
        history = []
    clean_history = []
    for item in history[-10:]:
        if isinstance(item, dict) and item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            clean_history.append({"role": item["role"], "content": item["content"][:MAX_MESSAGE_LENGTH]})
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(clean_history)
    messages.append({"role": "user", "content": message})
    try:
        result = get_agent().invoke({"messages": messages})
        reply = clean_reply(result["messages"][-1].content)
    except Exception:
        reply = "Sorry, something went wrong. Please try again."
    return response(200, {"reply": reply})

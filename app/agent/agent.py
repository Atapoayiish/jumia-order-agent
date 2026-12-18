"""
JUMIA ORDER AGENT - Phase 2 Step 3 - MCP CLIENT + PERSISTENT MEMORY
Mama: Worker now has a notebook for chat. He remembers after restart.
Tech: LangGraph + Gemini + MCP client + SQLite memory.db. DynamoDB in Phase 4.
Run: python app/agent/agent.py
Type 'forget' to clear memory, 'exit' to stop.
"""
import asyncio
import os
import sqlite3
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient

load_dotenv()

SYSTEM_PROMPT = (
    "You are Jumia Order Assistant. "
    "Always check get_order_status before rescheduling. "
    "Always check search_delivery_policy before promising anything. "
    "Never invent order status or policy. Use only tool results. "
    "Answer in short, friendly English."
)

# ---------- MEMORY - SQLite, survives restart. DynamoDB in Phase 4 ----------
MEMORY_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memory.db")
SESSION_ID = "demo-user"

def _memory_db():
    conn = sqlite3.connect(MEMORY_DB)
    conn.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT)")
    conn.commit()
    return conn

def load_history(limit=20):
    conn = _memory_db()
    rows = conn.execute("SELECT role, content FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?", (SESSION_ID, limit)).fetchall()
    conn.close()
    rows.reverse()
    return [{"role": r, "content": c} for r, c in rows]

def save_message(role, content):
    conn = _memory_db()
    conn.execute("INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)", (SESSION_ID, role, content))
    conn.commit()
    conn.close()

def clear_history():
    conn = _memory_db()
    conn.execute("DELETE FROM messages WHERE session_id = ?", (SESSION_ID,))
    conn.commit()
    conn.close()

def _clean_reply(raw) -> str:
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

async def main():
    server_path = os.path.join(os.path.dirname(__file__), "..", "mcp_server", "server.py")
    server_path = os.path.abspath(server_path)
    client = MultiServerMCPClient({"jumia": {"command": "python", "args": [server_path], "transport": "stdio"}})
    tools = await client.get_tools()
    print(f"Connected via MCP. Tools found: {[t.name for t in tools]}")
    model = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
    agent = create_agent(model, tools=tools)
    history = load_history()
    print("Jumia Order Agent - Phase 2 - MCP + Memory - Terminal Test")
    print(f"Memory loaded: {len(history)} messages from previous chats.")
    print("Try: Where is my order JM-88210? | Change it to Friday | Type 'forget' to clear memory, 'exit' to stop.\n")
    while True:
        user_input = input("You: ")
        if user_input.strip().lower() in ("exit", "quit"):
            print("Agent: Bye! Order agent stopped.")
            break
        if user_input.strip().lower() == "forget":
            clear_history()
            history = []
            print("Agent: Memory cleared. I forgot our previous chat.")
            continue
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(history)
        messages.append({"role": "user", "content": user_input})
        try:
            result = await agent.ainvoke({"messages": messages})
        except Exception as e:
            print(f"Agent: Sorry, Gemini free quota is finished for now ({e}). Wait a bit or switch model in agent.py, then try again.")
            continue
        reply = _clean_reply(result["messages"][-1].content)
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": reply})
        save_message("user", user_input)
        save_message("assistant", reply)
        print("Agent:", reply)

if __name__ == "__main__":
    asyncio.run(main())

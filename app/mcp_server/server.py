"""
JUMIA ORDER AGENT - Phase 2 Step 2 - MCP SERVER + SQLITE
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

FAKE_POLICIES = {
    "delivery": "Jumia delivery can be rescheduled if order is not yet delivered and request is before 2pm. Delivered orders cannot be rescheduled.",
    "return": "Phones can be returned within 7 days if sealed and with receipt.",
}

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
    """Search Jumia delivery/return policy. Input: query like delivery reschedule"""
    q = query.lower()
    if "return" in q:
        return FAKE_POLICIES["return"]
    return FAKE_POLICIES["delivery"]

if __name__ == "__main__":
    mcp.run()

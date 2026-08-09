"""
db.py
-----
SQLite storage for the expense tracker. One table, "txns", one file,
"expenses.db", created next to this script.

Helpers:
    add(chat_id, amount, category, note, type, date=None) -> row id
    undo_last(chat_id) -> deleted row dict | None
    all_rows() -> list[dict]                      (all transactions, newest first)
    month_total(month, chat_id=None) -> dict        (spend/income totals for "YYYY-MM")
"""

import sqlite3
import os
from datetime import datetime, timezone

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "expenses.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS txns (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT NOT NULL,      -- YYYY-MM-DD, the date the spend happened
    category    TEXT NOT NULL,
    amount      REAL NOT NULL,
    note        TEXT,
    type        TEXT NOT NULL DEFAULT 'expense',   -- 'expense' | 'income'
    chat_id     INTEGER,
    created_at  TEXT NOT NULL       -- ISO timestamp, when the row was inserted
);
"""


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(_SCHEMA)
    return conn


def init_db():
    """Idempotently ensure the database/table exist. Safe to call repeatedly."""
    conn = _connect()
    conn.commit()
    conn.close()


def add(chat_id, amount, category, note, type="expense", date=None):
    """Insert a new transaction. `date` defaults to today (YYYY-MM-DD)."""
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")
    created_at = datetime.now(timezone.utc).isoformat()

    conn = _connect()
    with conn:
        cur = conn.execute(
            """INSERT INTO txns (date, category, amount, note, type, chat_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (date, category, amount, note, type, chat_id, created_at),
        )
        row_id = cur.lastrowid
    conn.close()
    return row_id


def undo_last(chat_id):
    """Delete the most recently created transaction for this chat. Returns
    the deleted row as a dict, or None if there was nothing to undo."""
    conn = _connect()
    with conn:
        row = conn.execute(
            """SELECT * FROM txns WHERE chat_id = ?
               ORDER BY id DESC LIMIT 1""",
            (chat_id,),
        ).fetchone()
        if row is None:
            conn.close()
            return None
        conn.execute("DELETE FROM txns WHERE id = ?", (row["id"],))
    conn.close()
    return dict(row)


def all_rows():
    """Return every transaction, newest first, as a list of dicts."""
    conn = _connect()
    rows = conn.execute("SELECT * FROM txns ORDER BY date DESC, id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def month_total(month, chat_id=None):
    """
    Totals for a given month, e.g. month_total("2026-08").
    Returns {"expense": float, "income": float, "count": int}.
    """
    conn = _connect()
    query = "SELECT type, SUM(amount) as total, COUNT(*) as cnt FROM txns WHERE date LIKE ?"
    params = [f"{month}%"]
    if chat_id is not None:
        query += " AND chat_id = ?"
        params.append(chat_id)
    query += " GROUP BY type"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    result = {"expense": 0.0, "income": 0.0, "count": 0}
    for r in rows:
        if r["type"] in ("expense", "income"):
            result[r["type"]] = r["total"] or 0.0
        result["count"] += r["cnt"] or 0
    return result


if __name__ == "__main__":
    # Quick manual smoke test when running `python db.py` directly.
    import tempfile

    # Use a throwaway DB file so this doesn't touch the real expenses.db
    DB_PATH = os.path.join(tempfile.gettempdir(), "expenses_test.db")
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    init_db()
    add(111, 500, "travel", "ola", "expense", "2026-08-01")
    add(111, 420, "food", "swiggy dinner", "expense", "2026-08-02")
    add(111, 75000, "income", "salary", "income", "2026-08-01")
    rid = add(111, 3000, "rent", "rent", "expense", "2026-08-01")

    print("all_rows:", all_rows())
    print("month_total 2026-08:", month_total("2026-08"))

    undone = undo_last(111)
    print("undone:", undone)
    print("all_rows after undo:", all_rows())
    print("month_total after undo:", month_total("2026-08"))

    os.remove(DB_PATH)
    print("OK - db.py smoke test passed")

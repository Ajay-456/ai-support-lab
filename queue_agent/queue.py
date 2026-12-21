"""Single-machine queue. Each completed ticket is its own SQLite transaction."""
import csv
import json
import sqlite3


def read_tickets(path):
    tickets = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        if rows.fieldnames != ["id", "text"]:
            raise ValueError("Expected CSV headers id,text")
        for row in rows:
            key = (row["id"] or "").strip()
            text = (row["text"] or "").strip()
            if None in row or not key or not text or key in tickets:
                raise ValueError(f"Invalid or repeated ticket on line {rows.line_num}")
            tickets[key] = text
    if not tickets:
        raise ValueError("Empty ticket batch")
    return tickets


def connect(path):
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id TEXT PRIMARY KEY, text TEXT NOT NULL, status TEXT NOT NULL
        CHECK(status IN ('queued','review','pending','approved')), result TEXT)""")
    return db


def enqueue(db, tickets):
    with db:
        for key, text in tickets.items():
            db.execute("INSERT OR IGNORE INTO tickets VALUES (?, ?, 'queued', NULL)", (key, text))
            if db.execute("SELECT text FROM tickets WHERE id=?", (key,)).fetchone()[0] != text:
                raise ValueError(f"Ticket {key} already exists with different text")


def process(db, agent, *, on_error=None):
    """Process a bounded batch. An optional callback receives failed ticket IDs."""
    count = 0
    # The cursor belongs to this pass only. A restart can retry earlier failures.
    last, end = db.execute(
        "SELECT MIN(rowid), MAX(rowid) FROM tickets WHERE status='queued'"
    ).fetchone()
    if last is None:
        return 0
    while last <= end:
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT rowid,id,text FROM tickets WHERE status='queued' "
                "AND rowid BETWEEN ? AND ? ORDER BY rowid LIMIT 1", (last, end)
            ).fetchone()
            if not row:
                break
            rowid, key, text = row
            last = rowid + 1
            try:
                result = agent.run(text)
            except (ValueError, RuntimeError):
                if on_error is None:
                    raise
            else:
                status = result.pop("status")
                if status not in {"review", "pending"}:
                    raise ValueError("Invalid agent decision")
                db.execute("UPDATE tickets SET status=?, result=? WHERE id=?",
                           (status, json.dumps(result), key))
                count += 1
                continue
        # Release the SQLite write lock before calling application code.
        on_error(key)
    return count


def decide(db, key, approve):
    with db:
        target = "approved" if approve else "review"
        changed = db.execute("UPDATE tickets SET status=? WHERE id=? AND status='pending'",
                             (target, key))
        if changed.rowcount != 1:
            raise ValueError("Only pending drafts can be approved or rejected")


def show(db, key):
    """Only an explicit single-ticket lookup includes the original request."""
    row = db.execute("SELECT text,status,result FROM tickets WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("Ticket not found")
    text, status, payload = row
    return {"id": key, "text": text, "status": status, **json.loads(payload or "{}")}


def report(db, approved_only=False, *, status=None):
    """Filter before decoding stored results. Export can only select approved rows."""
    if approved_only and status not in (None, "approved"):
        raise ValueError("Export only supports approved tickets")
    selected = "approved" if approved_only else status
    query = "SELECT id,status,result FROM tickets"
    params = ()
    if selected is not None:
        query += " WHERE status=?"
        params = (selected,)
    for key, state, payload in db.execute(query + " ORDER BY rowid", params):
        yield {"id": key, "status": state, **json.loads(payload or "{}")}

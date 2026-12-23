"""Single-machine queue. Each completed ticket is its own SQLite transaction."""
import csv
import json
import sqlite3

REJECTION_REASONS = ("wrong-article", "incomplete", "other")
REVIEW_SOURCES = ("agent", "reviewer")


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


def process(db, agent, *, on_error=None, ticket_id=None):
    """Process a bounded batch or one queued ID. The callback receives failed IDs."""
    count = 0
    if ticket_id is None:
        # This cursor belongs to one pass. A restart can retry earlier failures.
        last, end = db.execute(
            "SELECT MIN(rowid), MAX(rowid) FROM tickets WHERE status='queued'"
        ).fetchone()
        if last is None:
            return 0
    while True:
        with db:
            db.execute("BEGIN IMMEDIATE")
            select = "SELECT rowid,id,text FROM tickets WHERE status='queued' "
            if ticket_id is not None:
                row = db.execute(select + "AND id=?", (ticket_id,)).fetchone()
                if row is None:
                    raise ValueError("No queued ticket with that ID")
            else:
                row = db.execute(
                    select + "AND rowid BETWEEN ? AND ? ORDER BY rowid LIMIT 1", (last, end)
                ).fetchone()
                if row is None:
                    break
            rowid, key, text = row
            failed = False
            try:
                result = agent.run(text)
            except (ValueError, RuntimeError):
                if on_error is None:
                    raise
                failed = True
            else:
                status = result.pop("status")
                if status not in {"review", "pending"}:
                    raise ValueError("Invalid agent decision")
                db.execute("UPDATE tickets SET status=?, result=? WHERE id=?",
                           (status, json.dumps(result), key))
                count += 1
        # Release the SQLite write lock before invoking the error callback.
        if failed:
            on_error(key)
        if ticket_id is not None or rowid == end:
            break
        last = rowid + 1
    return count


def decide(db, key, approve, *, reason=None):
    if reason is not None and (approve or reason not in REJECTION_REASONS):
        raise ValueError("A rejection reason is only valid when rejecting a draft")
    with db:
        target = "approved" if approve else "review"
        changed = db.execute("UPDATE tickets SET status=? WHERE id=? AND status='pending'",
                             (target, key))
        if changed.rowcount != 1:
            raise ValueError("Only pending drafts can be approved or rejected")

        if not approve:
            # Keep the status and reviewer feedback in the same transaction.
            payload, = db.execute("SELECT result FROM tickets WHERE id=?", (key,)).fetchone()
            result = json.loads(payload)
            result.update(review_source="reviewer", rejection_reason=reason)
            db.execute("UPDATE tickets SET result=? WHERE id=?", (json.dumps(result), key))


def _summary(key, status, payload):
    result = json.loads(payload or "{}")
    if status == "review":
        # Before reviewer metadata was recorded, only rejected drafts retained a draft.
        source = "reviewer" if result.get("draft") is not None else "agent"
        if result.setdefault("review_source", source) == "reviewer":
            result.setdefault("rejection_reason", None)
    return {"id": key, "status": status, **result}


def show(db, key):
    """Only an explicit single-ticket lookup includes the original request."""
    row = db.execute("SELECT text,status,result FROM tickets WHERE id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("Ticket not found")
    text, status, payload = row
    return {**_summary(key, status, payload), "text": text}


def report(db, approved_only=False, *, status=None, review_source=None):
    """Filter before decoding stored results. Export can only select approved rows."""
    if review_source is not None:
        if review_source not in REVIEW_SOURCES or status not in (None, "review"):
            raise ValueError("A review source can only filter review tickets")
        status = "review"
    if approved_only and status not in (None, "approved"):
        raise ValueError("Export only supports approved tickets")
    selected = "approved" if approved_only else status
    query = "SELECT id,status,result FROM tickets"
    params = ()
    if selected is not None:
        query += " WHERE status=?"
        params = (selected,)
    for key, state, payload in db.execute(query + " ORDER BY rowid", params):
        row = _summary(key, state, payload)
        if review_source is None or row["review_source"] == review_source:
            yield row

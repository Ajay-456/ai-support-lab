"""Single-machine queue. Each completed ticket is its own SQLite transaction."""
import csv
import json
import sqlite3
from pathlib import Path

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


def _check_queue(db):
    # Existing queues predate schema versioning. Processing depends on rowid,
    # unique ticket IDs and the original four columns in insertion order.
    table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tickets'").fetchone()
    columns = [(name, kind.upper(), required, pk)
               for _, name, kind, required, _, pk in db.execute("PRAGMA table_info(tickets)")]
    if not table or columns != [("id", "TEXT", 0, 1), ("text", "TEXT", 1, 0),
                               ("status", "TEXT", 1, 0), ("result", "TEXT", 0, 0)]:
        raise ValueError("Not a compatible queue database. Check --db or run a batch at a new path.")
    db.execute("SELECT rowid FROM tickets LIMIT 0")


def connect(path, *, mode="rwc"):
    """Open a queue. Only rwc can initialize an empty database."""
    if mode not in ("ro", "rw", "rwc"):
        raise ValueError("Invalid queue access mode")
    if path == ":memory:" and mode == "rwc":
        db = sqlite3.connect(":memory:")
    else:
        uri = Path(path).absolute().as_uri()
        db = sqlite3.connect(f"{uri}?mode={mode}", uri=True)
    try:
        with db:
            if mode == "rwc":
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    db.execute("""CREATE TABLE tickets (
                        id TEXT PRIMARY KEY, text TEXT NOT NULL, status TEXT NOT NULL
                        CHECK(status IN ('queued','review','pending','approved')), result TEXT)""")
            _check_queue(db)
        return db
    except BaseException:
        db.close()
        raise


def enqueue(db, tickets):
    with db:
        for key, text in tickets.items():
            db.execute("INSERT OR IGNORE INTO tickets VALUES (?, ?, 'queued', NULL)", (key, text))
            if db.execute("SELECT text FROM tickets WHERE id=?", (key,)).fetchone()[0] != text:
                raise ValueError(f"Ticket {key} already exists with different text")


def _agent_fields(result):
    """Copy only public decision fields, including when reading an older queue."""
    if not isinstance(result, dict):
        raise ValueError("Invalid agent decision")
    fields = {}
    for name in ("intent", "reason", "article", "draft"):
        if name in result:
            value = result[name]
            if value is not None and not isinstance(value, str):
                raise ValueError("Invalid agent decision")
            fields[name] = value
    if "calls" in result:
        calls = result["calls"]
        if not isinstance(calls, list) or not all(isinstance(call, str) for call in calls):
            raise ValueError("Invalid agent decision")
        fields["calls"] = calls
    return fields


def _require_draft(fields):
    if not all((fields.get(name) or "").strip() for name in ("article", "draft")):
        raise ValueError("Invalid agent decision")


def _decision(result):
    fields = _agent_fields(result)
    status = result.get("status")
    if status == "pending":
        _require_draft(fields)
    elif status != "review" or fields.get("draft") is not None:
        raise ValueError("Invalid agent decision")
    return status, json.dumps(fields)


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
                status, payload = _decision(result)
                db.execute("UPDATE tickets SET status=?, result=? WHERE id=?",
                           (status, payload, key))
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

        # Validate inside the transaction so a failed approval rolls back.
        payload, = db.execute("SELECT result FROM tickets WHERE id=?", (key,)).fetchone()
        result = _agent_fields(json.loads(payload or "{}"))
        if approve:
            _require_draft(result)
        else:
            result.update(review_source="reviewer", rejection_reason=reason)
            db.execute("UPDATE tickets SET result=? WHERE id=?", (json.dumps(result), key))


def _summary(key, status, payload):
    stored = json.loads(payload or "{}")
    fields = _agent_fields(stored)
    if status == "approved":
        _require_draft(fields)
    if status == "review":
        # Older rejected tickets retained the draft without recording a source.
        if stored.get("review_source") == "reviewer" or fields.get("draft") is not None:
            reason = stored.get("rejection_reason")
            fields["review_source"] = "reviewer"
            fields["rejection_reason"] = reason if reason in REJECTION_REASONS else None
        else:
            fields["review_source"] = "agent"
    return {"id": key, "status": status, **fields}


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

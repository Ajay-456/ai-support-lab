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


def process(db, agent):
    count = 0
    while True:
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id,text FROM tickets WHERE status='queued' "
                             "ORDER BY rowid LIMIT 1").fetchone()
            if not row:
                return count
            key, text = row
            result = agent.run(text)
            status = result.pop("status")
            if status not in {"review", "pending"}:
                raise ValueError("Invalid agent decision")
            db.execute("UPDATE tickets SET status=?, result=? WHERE id=?",
                       (status, json.dumps(result), key))
            count += 1


def decide(db, key, approve):
    with db:
        target = "approved" if approve else "review"
        changed = db.execute("UPDATE tickets SET status=? WHERE id=? AND status='pending'",
                             (target, key))
        if changed.rowcount != 1:
            raise ValueError("Only pending drafts can be approved or rejected")


def report(db, approved_only=False):
    for key, status, payload in db.execute("SELECT id,status,result FROM tickets ORDER BY rowid"):
        if not approved_only or status == "approved":
            yield {"id": key, "status": status, **json.loads(payload or "{}")}

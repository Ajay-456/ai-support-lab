"""Run the support bot or review its local work queue."""
import argparse
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import sys

from .agent import TicketAgent
from .queue import connect, decide, enqueue, process, read_tickets, report, show


def stop_on_failure(key):
    # Agent exceptions may contain the original request.
    print(f"Failed ticket still queued: {json.dumps(key)}", file=sys.stderr)
    raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("private-traces/tickets.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run").add_argument("csv", type=Path)
    listing = commands.add_parser("list", help="List ticket summaries without original text")
    listing.add_argument("--status", choices=("queued", "pending", "review", "approved"))
    detail = commands.add_parser("show", help="Inspect one ticket including original text")
    detail.add_argument("id")
    resume = commands.add_parser("resume", help="Process tickets still queued")
    recovery = resume.add_mutually_exclusive_group()
    recovery.add_argument("--ticket", metavar="ID", help="Process only this queued ticket")
    recovery.add_argument("--continue-on-error", action="store_true",
                          help="Leave failed tickets queued and try the rest once")
    commands.add_parser("export")
    for name in ("approve", "reject"):
        commands.add_parser(name).add_argument("id")
    args = parser.parse_args()
    try:
        if args.command != "run" and not args.db.is_file():
            raise ValueError("Queue missing. Run a CSV batch first.")
        args.db.parent.mkdir(parents=True, exist_ok=True)
        with closing(connect(args.db)) as db:
            if args.command == "run":
                enqueue(db, read_tickets(args.csv))
            if args.command in ("run", "resume"):
                failures = []
                recover = args.command == "resume" and args.continue_on_error
                count = process(db, TicketAgent(),
                                ticket_id=args.ticket if args.command == "resume" else None,
                                on_error=failures.append if recover else stop_on_failure)
                print(f"Processed {count} tickets")
                if failures:
                    print(f"Failed ticket IDs still queued: {json.dumps(failures)}", file=sys.stderr)
                    raise SystemExit(1)
            elif args.command in ("approve", "reject"):
                decide(db, args.id, args.command == "approve")
                print(f"Recorded decision for {args.id}")
            elif args.command == "show":
                print(json.dumps(show(db, args.id), indent=2))
            else:
                rows = report(db, approved_only=True) if args.command == "export" else report(db, status=args.status)
                for row in rows:
                    print(json.dumps(row))
    except (OSError, csv.Error, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

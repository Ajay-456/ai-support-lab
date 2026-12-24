"""Test queue selection with real SQLite files and the command line."""
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from .__main__ import main
from .queue import connect

SAMPLE = str(Path(__file__).with_name("sample.csv"))


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "queue #1 %20.sqlite3"

    def cli(self, *args, expected=0):
        out, err = StringIO(), StringIO()
        with patch("sys.argv", ["queue_agent", "--db", str(self.path), *args]), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, expected, err.getvalue())
        if expected:
            self.assertEqual(out.getvalue(), "")
        return err.getvalue() if expected else out.getvalue()

    def test_unrelated_database_remains_unchanged(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE notes (body TEXT)")
        original = self.path.read_bytes()
        for args in [("list",), ("export",), ("show", "A"), ("resume",),
                     ("approve", "A"), ("reject", "A"), ("run", SAMPLE)]:
            with self.subTest(args=args):
                self.assertIn("queue database", self.cli(*args, expected=2))
                self.assertEqual(self.path.read_bytes(), original)

    def test_reject_similar_table_without_unique_ticket_ids(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE tickets (id TEXT, text TEXT, status TEXT, result TEXT)")
        self.assertIn("queue database", self.cli("run", SAMPLE, expected=2))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tickets").fetchone(), (0,))

    def test_resume_cannot_initialize_empty_file(self):
        self.path.touch()
        self.assertIn("queue database", self.cli("resume", expected=2))
        self.assertEqual(self.path.read_bytes(), b"")
        self.cli("run", SAMPLE)
        self.assertEqual(self.cli("resume"), "Processed 0 tickets\n")

    def test_invalid_batch_does_not_create_queue(self):
        csv = self.path.with_suffix(".csv")
        csv.write_text("id,text\nT01,\n", encoding="utf-8")
        self.cli("run", str(csv), expected=2)
        self.assertFalse(self.path.exists())
        self.cli("list", expected=2)
        self.assertFalse(self.path.exists())

    def test_read_only_handle_rejects_writes(self):
        self.cli("run", SAMPLE)
        with closing(connect(self.path, mode="ro")) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("UPDATE tickets SET status='approved'")
        self.assertEqual(self.cli("export"), "")

    def test_existing_queue_round_trip_with_uri_characters(self):
        self.cli("run", SAMPLE)
        self.assertTrue(self.path.is_file())
        self.assertEqual(len(self.cli("list").splitlines()), 5)
        self.assertEqual(json.loads(self.cli("show", "T01"))["status"], "pending")
        self.cli("approve", "T01")
        self.cli("run", SAMPLE)
        self.assertEqual(json.loads(self.cli("export"))["id"], "T01")

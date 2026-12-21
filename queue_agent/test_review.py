"""Review a persisted ticket without exposing other requests in bulk output."""
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .__main__ import main
from .queue import connect, enqueue

SAMPLE = Path(__file__).with_name("sample.csv")


class ReviewCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "queue.sqlite3"
        self.cli("run", str(SAMPLE))

    def cli(self, *args):
        output = StringIO()
        with patch("sys.argv", ["queue_agent", "--db", str(self.db), *args]), redirect_stdout(output):
            main()
        return output.getvalue()

    def rows(self, *args):
        return [json.loads(line) for line in self.cli(*args).splitlines()]

    def test_show_request_beside_draft_without_approval(self):
        ticket = json.loads(self.cli("show", "T02"))
        self.assertEqual(ticket["text"], "Track my package")
        self.assertEqual(ticket["article"], "delivery/tracking")
        self.assertEqual(ticket["status"], "pending")
        self.assertIn("parcel", ticket["draft"])
        self.assertEqual(self.cli("export"), "")

    def test_show_manual_review(self):
        ticket = json.loads(self.cli("show", "T03"))
        self.assertEqual(ticket["text"], "Please refund the payment")
        self.assertIsNone(ticket["draft"])
        self.assertEqual(ticket["status"], "review")

    def test_show_unprocessed_ticket_and_preserve_unicode(self):
        key = "O'Neil"
        with closing(connect(self.db)) as db:
            enqueue(db, {key: "Café\n第二行"})
        self.assertEqual(json.loads(self.cli("show", key)),
                         {"id": key, "text": "Café\n第二行", "status": "queued"})
        self.assertEqual(self.rows("list", "--status", "queued"), [{"id": key, "status": "queued"}])

    def test_filtered_list_tracks_decisions(self):
        self.cli("approve", "T01")
        self.cli("reject", "T05")
        for state, ids in [("approved", ["T01"]), ("pending", ["T02"]),
                           ("review", ["T03", "T04", "T05"]), ("queued", [])]:
            with self.subTest(state=state):
                rows = self.rows("list", "--status", state)
                self.assertEqual([r["id"] for r in rows], ids)
                self.assertTrue(all("text" not in r for r in rows))
        self.assertEqual(len(self.rows("list")), 5)
        self.assertEqual(self.rows("export"), self.rows("list", "--status", "approved"))
        self.assertTrue(all("text" not in r for r in self.rows("list")))

    def test_missing_id_is_an_error(self):
        with redirect_stderr(StringIO()) as errors, self.assertRaises(SystemExit) as exit_info:
            self.cli("show", "T99")
        self.assertEqual(exit_info.exception.code, 2)
        self.assertIn("Ticket not found", errors.getvalue())

    def test_invalid_filter_is_rejected(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exit_info:
            self.cli("list", "--status", "done")
        self.assertEqual(exit_info.exception.code, 2)

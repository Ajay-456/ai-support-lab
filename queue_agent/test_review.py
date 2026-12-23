"""Review a persisted ticket without exposing other requests in bulk output."""
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .__main__ import main
from .queue import connect, enqueue, report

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

    def test_rejection_preserves_agent_evidence_and_survives_reimport(self):
        before = json.loads(self.cli("show", "T05"))
        self.cli("reject", "T05", "--reason", "incomplete")
        self.cli("run", str(SAMPLE))
        after = json.loads(self.cli("show", "T05"))
        self.assertEqual(after, {**before, "status": "review", "review_source": "reviewer",
                                 "rejection_reason": "incomplete"})
        self.assertEqual(self.rows("list", "--review-source", "reviewer"),
                         [{k: v for k, v in after.items() if k != "text"}])
        self.assertEqual(self.cli("export"), "")

    def test_split_reviews_without_losing_order_or_exposing_requests(self):
        self.cli("reject", "T02")
        self.cli("reject", "T05", "--reason", "wrong-article")
        manual = self.rows("list", "--review-source", "reviewer")
        automatic = self.rows("list", "--review-source", "agent")
        self.assertEqual([r["id"] for r in manual], ["T02", "T05"])
        self.assertIsNone(manual[0]["rejection_reason"])
        self.assertEqual([r["id"] for r in automatic], ["T03", "T04"])
        for row in automatic:
            self.assertEqual(row["review_source"], "agent")
            self.assertNotIn("rejection_reason", row)
        self.assertEqual(self.rows("list", "--status", "review"),
                         [manual[0], *automatic, manual[1]])
        self.assertTrue(all("text" not in row for row in automatic + manual))

    def test_existing_rejected_draft_is_recognized_without_rewriting(self):
        with closing(connect(self.db)) as db, db:
            # Earlier versions changed the status only.
            db.execute("UPDATE tickets SET status='review' WHERE id='T01'")
            sql = "SELECT result FROM tickets WHERE id='T01'"
            original = db.execute(sql).fetchone()
        row, = self.rows("list", "--review-source", "reviewer")
        self.assertEqual(row["id"], "T01")
        self.assertIsNone(row["rejection_reason"])
        self.assertEqual(json.loads(self.cli("show", "T01"))["review_source"], "reviewer")
        with closing(connect(self.db)) as db:
            self.assertEqual(db.execute(sql).fetchone(), original)

    def test_invalid_or_repeated_decision_cannot_replace_reason(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.cli("reject", "T05", "--reason", "invalid")
        self.cli("reject", "T05", "--reason", "incomplete")
        for args in [("reject", "T05", "--reason", "other"), ("approve", "T05")]:
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                self.cli(*args)
        self.assertEqual(json.loads(self.cli("show", "T05"))["rejection_reason"], "incomplete")

    def test_review_filter_cannot_expand_exports(self):
        self.cli("approve", "T01")
        self.cli("reject", "T02", "--reason", "other")
        approved, = self.rows("export")
        self.assertEqual(approved["id"], "T01")
        self.assertNotIn("review_source", approved)
        self.assertNotIn("rejection_reason", approved)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.cli("list", "--status", "approved", "--review-source", "reviewer")
        with closing(connect(self.db)) as db, self.assertRaises(ValueError):
            list(report(db, approved_only=True, review_source="agent"))

    def test_feedback_write_failure_keeps_draft_pending(self):
        with closing(connect(self.db)) as db, db:
            db.execute("""CREATE TRIGGER fail_feedback BEFORE UPDATE OF result ON tickets
                          BEGIN SELECT RAISE(ABORT, 'storage failure'); END""")
        before = self.cli("show", "T05")
        with redirect_stderr(StringIO()) as errors, self.assertRaises(SystemExit):
            self.cli("reject", "T05", "--reason", "other")
        self.assertIn("storage failure", errors.getvalue())
        self.assertEqual(self.cli("show", "T05"), before)
        self.assertEqual(self.cli("list", "--review-source", "reviewer"), "")

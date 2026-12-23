import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from demo import load
from .agent import BUDGET, TicketAgent
from .queue import connect, decide, enqueue, process, read_tickets, report

SAMPLE = Path(__file__).with_name("sample.csv")


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.agent = TicketAgent()

    def test_adaptive_lookup(self):
        result = self.agent.run("track my package")
        self.assertEqual(result["calls"], ["classify", "expand", "classify", "search", "draft"])
        self.assertEqual(result["article"], "delivery/tracking")

    def test_uncertain(self):
        self.assertEqual(self.agent.run("volcanic geology")["calls"], ["classify", "review"])

    def test_no_refund_article(self):
        result = self.agent.run("please refund the payment")
        self.assertIsNone(result["draft"])
        self.assertEqual(result["status"], "review")

    def test_review_fixture_in_queue(self):
        for query, expected in load("review_cases.json"):
            with self.subTest(query=query):
                result = self.agent.run(query)
                self.assertEqual(result["article"], expected)
                self.assertEqual(result["status"], "pending" if expected else "review")

    def test_unsupported_subjects_even_after_expansion(self):
        for query in ("refunds for invoice payment", "invoice payment refunded",
                      "track parcel to new addresses", "track package to new addresses",
                      "refunds for bill payment"):
            with self.subTest(query=query):
                result = self.agent.run(query)
                self.assertEqual(result["status"], "review")
                self.assertIsNone(result["draft"])
                self.assertLessEqual(len(result["calls"]), BUDGET)

    def test_competing_articles_stop_before_expansion(self):
        for query in ("download invoice and duplicate charge", "reset password and login code",
                      "late delivery and track parcel", "track parcel delayed"):
            with self.subTest(query=query):
                result = self.agent.run(query)
                self.assertEqual(result["calls"], ["classify", "search", "review"])
                self.assertEqual(result["reason"], "Multiple articles match different parts of the request")
                self.assertIsNone(result["article"])

    def test_budget_and_terminal_action(self):
        for text in list(read_tickets(SAMPLE).values()) + ["passcode", "tracking bill"]:
            result = self.agent.run(text)
            self.assertLessEqual(len(result["calls"]), BUDGET)
            self.assertIn(result["calls"][-1], ["review", "draft"])


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.agent = TicketAgent()
        enqueue(self.db, read_tickets(SAMPLE))

    def test_duplicate_run(self):
        self.assertEqual(process(self.db, self.agent), 5)
        enqueue(self.db, read_tickets(SAMPLE))
        self.assertEqual(process(self.db, self.agent), 0)

    def test_conflict_rolls_back_batch(self):
        with self.assertRaises(ValueError):
            enqueue(self.db, {"new": "some text", "T01": "changed"})
        self.assertEqual(len(list(report(self.db))), 5)

    def test_resume_after_exception(self):
        broken = Mock()
        broken.run.side_effect = [self.agent.run("charged twice"), RuntimeError("interrupted")]
        with self.assertRaises(RuntimeError):
            process(self.db, broken)
        self.assertEqual([r["status"] for r in report(self.db)], ["pending"] + ["queued"] * 4)
        self.assertEqual(process(self.db, self.agent), 4)

    def test_approval_required(self):
        process(self.db, self.agent)
        self.assertEqual(list(report(self.db, True)), [])
        decide(self.db, "T01", True)
        decide(self.db, "T02", False)
        self.assertEqual([r["id"] for r in report(self.db, True)], ["T01"])
        for key in ["T01", "T02", "T03", "unknown"]:
            with self.assertRaises(ValueError):
                decide(self.db, key, True)

    def test_invalid_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.csv"
            for data in ["id,text\n", "key,text\na,b", "id,text\na,b\na,c", "id,text\na, "]:
                path.write_text(data, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_tickets(path)

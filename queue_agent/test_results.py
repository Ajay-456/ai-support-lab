"""Keep agent output separate from ticket identity and human decisions."""
from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from .agent import TicketAgent
from .queue import connect, decide, enqueue, process, report, show


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        enqueue(self.db, {"A": "charged twice", "B": "charged twice"})
        self.answer = TicketAgent().run("charged twice")

    def agent(self, answer):
        agent = Mock()
        agent.run.return_value = answer
        return agent

    def test_cached_result_can_be_reused(self):
        original = deepcopy(self.answer)
        self.assertEqual(process(self.db, self.agent(self.answer)), 2)
        self.assertEqual(self.answer, original)
        self.assertEqual([r["id"] for r in report(self.db, status="pending")], ["A", "B"])

    def test_extra_fields_never_reach_storage_or_export(self):
        answer = dict(self.answer, id="B", text="private", debug={"log": "private"},
                      review_source="reviewer", rejection_reason="other")
        process(self.db, self.agent(answer), ticket_id="A")
        payload, = self.db.execute("SELECT result FROM tickets WHERE id='A'").fetchone()
        self.assertEqual(json.loads(payload), {k: v for k, v in self.answer.items() if k != "status"})
        decide(self.db, "A", True)
        self.assertEqual(list(report(self.db, True)), [{**self.answer, "id": "A", "status": "approved"}])

    def test_old_payload_cannot_override_queue_columns(self):
        payload = dict(self.answer, id="B", text="private", debug="private", status="approved")
        with self.db:
            self.db.execute("UPDATE tickets SET status='pending',result=? WHERE id='A'",
                            (json.dumps(payload),))
        self.assertEqual(show(self.db, "A"), {**self.answer, "id": "A", "text": "charged twice"})
        self.assertEqual(list(report(self.db, status="pending")), [{**self.answer, "id": "A"}])
        self.assertEqual(list(report(self.db, True)), [])
        decide(self.db, "A", True)
        self.assertEqual(list(report(self.db, True)), [{**self.answer, "id": "A", "status": "approved"}])

    def test_agent_cannot_manufacture_reviewer_feedback(self):
        referral = dict(TicketAgent().run("unknown"), review_source="reviewer",
                        rejection_reason="other")
        process(self.db, self.agent(referral), ticket_id="A")
        self.assertEqual(list(report(self.db, review_source="reviewer")), [])
        row, = report(self.db, review_source="agent")
        self.assertNotIn("rejection_reason", row)

    def test_invalid_decision_stops_recovery_without_losing_work(self):
        for bad in [None, {}, {"status": []}, {"status": "approved"}, {"status": "pending"},
                    dict(self.answer, article=" "), dict(self.answer, draft=None),
                    dict(self.answer, status="review"), dict(self.answer, calls=[{"text": "private"}])]:
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "^Invalid agent decision$"):
                    process(self.db, self.agent(bad), on_error=self.fail)
                self.assertEqual([r["id"] for r in report(self.db, status="queued")], ["A", "B"])
        self.assertEqual(process(self.db, TicketAgent()), 2)

    def test_incomplete_legacy_draft_cannot_be_approved(self):
        with self.db:
            self.db.execute("UPDATE tickets SET status='pending',result='{}' WHERE id='A'")
        with self.assertRaises(ValueError):
            decide(self.db, "A", True)
        self.assertEqual(show(self.db, "A")["status"], "pending")
        self.assertEqual(list(report(self.db, True)), [])

    def test_incomplete_legacy_approval_cannot_be_exported(self):
        with self.db:
            self.db.execute("UPDATE tickets SET status='approved',result='{}' WHERE id='A'")
        with self.assertRaisesRegex(ValueError, "^Invalid agent decision$"):
            list(report(self.db, approved_only=True))
        self.assertEqual(list(report(self.db, status="queued")), [{"id": "B", "status": "queued"}])

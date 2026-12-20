"""Check the same article selection policy in the demo and the queue."""
import unittest

from demo import run, supported
from queue_agent.agent import TicketAgent


class ArticleCoverageTests(unittest.TestCase):
    def setUp(self):
        self.agent = TicketAgent()

    def assert_review(self, text):
        demo = run(text, self.agent.router, self.agent.index)
        queued = self.agent.run(text)
        self.assertEqual(demo["action"], "review")
        self.assertEqual(queued["status"], "review")
        self.assertIsNone(queued["draft"])
        self.assertIsNone(queued["article"])

    def test_refund_despite_billing_overlap(self):
        self.assert_review("Refund my invoice payment")

    def test_address_change_after_reformulation(self):
        self.assert_review("Please change my shipping address for a package")

    def test_ordinary_invoice_lookup_still_works(self):
        self.assertEqual(self.agent.run("download my invoice receipt")["article"], "billing/invoice")

    def test_matching_subject_is_not_blocked(self):
        article = {"id": "billing/refunds", "terms": ["refund", "payment"]}
        route = {"label": "billing", "evidence": ["refund", "payment"]}
        self.assertTrue(supported(article, route))

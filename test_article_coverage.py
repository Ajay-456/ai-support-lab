"""Check the same article selection policy in the demo and the queue."""
import unittest

from demo import load, run, supported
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

    def test_uncovered_subject_forms_in_demo(self):
        for query in ("REFUNDS for invoice payment!", "invoice payment refunded",
                      "refunding a duplicate charge", "track parcel to new addresses"):
            with self.subTest(query=query):
                result = run(query, self.agent.router, self.agent.index)
                self.assertEqual(result["calls"], ["classify", "search", "review"])
                self.assertIsNone(result["article_id"])

    def test_competing_articles_in_demo(self):
        for query in ("download invoice and duplicate charge", "reset password and login code",
                      "late delivery and track parcel"):
            with self.subTest(query=query):
                result = run(query, self.agent.router, self.agent.index)
                self.assertEqual(result["action"], "review")
                self.assertEqual(result["violations"], [])

    def test_subset_of_top_matches_does_not_block_draft(self):
        from article_search.search import Index
        index = Index({"billing/a": "download invoice receipt", "billing/b": "invoice receipt"})
        result = run("download invoice receipt", self.agent.router, index)
        self.assertEqual(result["article_id"], "billing/a")

    def test_review_fixture_in_demo(self):
        for query, expected in load("review_cases.json"):
            with self.subTest(query=query):
                result = run(query, self.agent.router, self.agent.index)
                self.assertEqual(result["article_id"], expected)

    def test_similar_substrings_are_not_subjects(self):
        result = run("invoice download for nonrefundable item", self.agent.router, self.agent.index)
        self.assertEqual(result["article_id"], "billing/invoice")

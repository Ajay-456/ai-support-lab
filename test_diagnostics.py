"""Separate article ranking from the decision to draft a reply."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from article_search.search import Index
from benchmark import measure
from demo import run
from queue_agent.agent import TicketAgent


class SupportVocabulary(unittest.TestCase):
    def setUp(self):
        self.agent = TicketAgent()

    def test_possessive_does_not_change_late_delivery(self):
        for query in ("Delivery is late", "My delivery is late", "MY late delivery"):
            with self.subTest(query=query):
                self.assertEqual(self.agent.run(query)["article"], "delivery/late")
                self.assertEqual(run(query, self.agent.router, self.agent.index)["article_id"],
                                 "delivery/late")

    def test_function_words_do_not_supply_second_match(self):
        for query in ("a parcel", "I have a parcel", "a a receipt", "my login", "to a parcel"):
            with self.subTest(query=query):
                self.assertEqual(self.agent.run(query)["status"], "review")
                self.assertEqual(run(query, self.agent.router, self.agent.index)["action"], "review")

    def test_mixed_subject_still_requires_review(self):
        self.assertEqual(self.agent.run("My shipment has a duplicate charge")["status"], "review")


class BenchmarkDiagnostics(unittest.TestCase):
    def setUp(self):
        agent = TicketAgent()
        self.router, self.index = agent.router, agent.index

    def test_review_cases_excluded_from_search_denominator(self):
        report = measure([("charged twice", "billing/duplicate"), ("lunar", None),
                          ("My shipment has a duplicate charge", "billing/duplicate")],
                         self.router, self.index)
        self.assertEqual(report["retrieval"], {"eligible": 2, "top1": 2, "top3": 2})
        self.assertEqual(report["diagnostics"][0]["cause"], "router_review")
        self.assertEqual(report["diagnostics"][0]["expected_rank"], 1)
        self.assertEqual(report["diagnostics"][0]["case"], 3)

    def test_rank_two_and_absent(self):
        index = Index({"billing/a": "charged twice", "billing/b": "charged",
                       "billing/c": "receipt"})
        report = measure([("charged twice", "billing/b"), ("charged twice", "billing/c")],
                         self.router, index)
        self.assertEqual(report["retrieval"], {"eligible": 2, "top1": 0, "top3": 1})
        self.assertEqual([x["expected_rank"] for x in report["diagnostics"]], [2, None])
        self.assertEqual(report["wrong_drafts"], 2)

    def test_no_expected_articles(self):
        report = measure([("charged twice", None)], self.router, self.index)
        self.assertEqual(report["retrieval"], {"eligible": 0, "top1": 0, "top3": 0})
        self.assertEqual(report["diagnostics"][0]["cause"], "unexpected_draft")

    def test_json_report_omits_queries(self):
        import benchmark
        out = StringIO()
        with redirect_stdout(out):
            benchmark.main(["--json"])
        self.assertNotIn("My shipment", out.getvalue())
        self.assertNotIn("errors", json.loads(out.getvalue()))

    def test_validate_bad_fixtures(self):
        for bad in ([], [["", None]], [["ok", 3]], [["x", "missing/article"]], ["ab"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                measure(bad, self.router, self.index)

    def test_custom_cases_and_evidence_gate(self):
        import benchmark
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            path.write_text(json.dumps([["refund invoice payment", "billing/invoice"]]),
                            encoding="utf-8-sig")
            output = StringIO()
            with redirect_stdout(output):
                benchmark.main(["--json", "--cases", str(path)])
            data = json.loads(output.getvalue())
            self.assertEqual(data["diagnostics"][0]["cause"], "evidence_check")
            self.assertEqual(data["retrieval"]["eligible"], 1)
            self.assertNotIn("refund invoice payment", output.getvalue())

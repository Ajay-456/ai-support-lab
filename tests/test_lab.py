import math
import unittest

from demo import load, run
from article_search.search import Index
from intent_router.router import Router


class Routing(unittest.TestCase):
    def setUp(self):
        self.model = Router({"a": ["red red"], "b": ["blue blue"]})

    def test_probability(self):
        result = self.model.predict("RED!")
        self.assertEqual(result["label"], "a")
        self.assertAlmostEqual(result["scores"]["a"], 0.75)

    def test_tie(self):
        self.assertEqual(self.model.predict("red blue", 0)["label"], "review")

    def test_unknown(self):
        self.assertEqual(self.model.predict("green")["scores"], {})

    def test_threshold(self):
        self.assertEqual(self.model.predict("blue", .8)["label"], "review")

    def test_invalid_data(self):
        for train in ({}, {"x": ["x"]}, {"a": ["!"], "b": ["ok"]},
                      {"review": ["yes"], "y": ["no"]}):
            with self.subTest(train=train), self.assertRaises(ValueError):
                Router(train)

    def test_long_input(self):
        self.assertEqual(self.model.predict("red " * 10000)["label"], "a")

    def test_invalid_threshold(self):
        with self.assertRaises(ValueError):
            self.model.predict("red", 1.1)


class Search(unittest.TestCase):
    def setUp(self):
        self.index = Index({"z": "red", "a": "red", "b": "blue green"})

    def test_break_ties(self):
        self.assertEqual(self.index.search("Red!", 1)[0]["id"], "a")

    def test_unknown(self):
        self.assertEqual(self.index.search("violet"), [])

    def test_repeat(self):
        self.assertEqual(self.index.search("blue blue"), self.index.search("blue"))

    def test_single_document_score(self):
        result = Index({"x": "red"}).search("red")
        self.assertAlmostEqual(result[0]["score"], math.log(4/3), places=6)

    def test_bad_limit(self):
        with self.assertRaises(ValueError):
            self.index.search("red", 0)

    def test_bad_documents(self):
        for docs in ({}, {"a": ""}, {"": "red"}, {"a": 4}):
            with self.subTest(docs=docs), self.assertRaises(ValueError):
                Index(docs)

    def test_unicode(self):
        self.assertEqual(Index({"x": "CAFÉ"}).search("café")[0]["terms"], ["café"])


class Workflow(unittest.TestCase):
    def setUp(self):
        self.router = Router(load("intent_router/train.json"))
        self.index = Index(load("article_search/articles.json"))

    def test_drafts(self):
        for text, expected in [("charged twice", "billing/duplicate"),
                               ("reset password", "account/reset"),
                               ("track parcel", "delivery/tracking")]:
            with self.subTest(text=text):
                result = run(text, self.router, self.index)
                self.assertIn(f"[{expected}]", result["output"])
                self.assertEqual(result["violations"], [])
                self.assertEqual(result["calls"], ["classify", "search", "draft"])

    def test_unfamiliar(self):
        result = run("lunar geology", self.router, self.index)
        self.assertEqual(result["calls"], ["classify", "review"])

    def test_disagreement(self):
        result = run("charged twice", self.router, Index({"account/x": "charged twice"}))
        self.assertEqual(result["calls"], ["classify", "search", "review"])
        self.assertEqual(result["violations"], [])

    def test_no_retrieval(self):
        result = run("charged twice", self.router, Index({"billing/x": "invoice"}))
        self.assertEqual(result["action"], "review")

    def test_benchmark_distinguishes_misses_from_wrong_answers(self):
        from benchmark import measure
        cases = [("charged twice", None), ("xyz", "billing/invoice"),
                 ("track parcel", "delivery/tracking"), ("xyz", None)]
        report = measure(cases, self.router, self.index)
        self.assertEqual(report["correct_drafts"], 1)
        self.assertEqual(report["missed_drafts"], 1)
        self.assertEqual(len(report["errors"]), 2)

    def test_single_shared_term_is_insufficient(self):
        result = run("Please refund the payment", self.router, self.index)
        self.assertEqual(result["calls"], ["classify", "search", "review"])
        self.assertIsNone(result["article_id"])

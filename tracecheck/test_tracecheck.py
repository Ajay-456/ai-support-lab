import unittest
if __package__:
    from .tracecheck import check_suite, evaluate, unique_keys
else:
    from tracecheck import check_suite, evaluate, unique_keys


class TestTrace(unittest.TestCase):
    def setUp(self):
        self.case = dict(allowed=["a", "b"], required=["a", "b"],
                         max_calls=3, calls=["a", "a", "b"])

    def test_intermediate_allowed(self):
        self.assertEqual(evaluate(self.case), [])

    def test_reverse(self):
        self.assertIn("step 2", evaluate(dict(self.case, calls=["b", "a"]))[0])

    def test_repeated_step(self):
        self.assertTrue(evaluate(dict(self.case, required=["b", "b"])))

    def test_all_violations(self):
        self.assertEqual(len(evaluate(dict(self.case, calls=["b", "b", "a", "c"]))), 3)

    def test_no_calls(self):
        self.assertEqual(evaluate(dict(self.case, required=[], calls=[], max_calls=0)), [])

    def test_invalid(self):
        for change in (dict(max_calls=True), dict(max_calls=1), dict(required=["c"]),
                       dict(calls="ab"), dict(calls=[" "]), dict(typo=[])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                evaluate(dict(self.case, **change))

    def test_empty_suite(self):
        with self.assertRaises(ValueError):
            check_suite({})

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            unique_keys([("x", 1), ("x", 2)])

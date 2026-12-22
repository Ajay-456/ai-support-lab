"""Measure article ranking independently of the support demo's draft decisions."""
import argparse
import json
from pathlib import Path

from article_search.search import Index
from demo import load, run
from intent_router.router import Router


def mismatch_cause(expected, label, rank):
    """Identify the first divergent stage in the demo."""
    if expected is None:
        return "unexpected_draft"
    if label == "review":
        return "router_review"
    if label != expected.partition("/")[0]:
        return "wrong_category"
    if rank != 1:
        return "ranking"
    return "evidence_check"


def measure(cases, router, index):
    if not isinstance(cases, (list, tuple)) or not cases:
        raise ValueError("provide a nonempty array of test cases")
    drafts = correct = reviews = missed = 0
    retrieval = {"eligible": 0, "top1": 0, "top3": 0}
    errors, diagnostics = [], []
    for number, row in enumerate(cases, start=1):
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise ValueError(f"case {number} needs a question and expected article or null")
        question, expected = row
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"case {number} needs a nonempty question")
        rank = None
        if expected is not None:
            if not isinstance(expected, str) or expected not in index.docs:
                raise ValueError(f"case {number} references an unknown article")
            # Probe search even when the demo would abstain before retrieval.
            hits = index.search(question, k=3)
            rank = next((i for i, hit in enumerate(hits, 1) if hit["id"] == expected), None)
            retrieval["eligible"] += 1
            retrieval["top1"] += int(rank == 1)
            retrieval["top3"] += int(rank is not None)
        result = run(question, router, index)
        actual = result["article_id"]
        if actual is None:
            reviews += 1
            missed += int(expected is not None)
        else:
            drafts += 1
            correct += int(actual == expected)
        if actual != expected:
            errors.append((question, expected, actual))
            label = result["route"]["label"]
            diagnostics.append({"case": number, "expected": expected, "actual": actual,
                                "expected_rank": rank, "route": label,
                                "cause": mismatch_cause(expected, label, rank)})
    return {"drafts": drafts, "correct_drafts": correct, "wrong_drafts": drafts - correct,
            "reviews": reviews, "missed_drafts": missed, "errors": errors,
            "retrieval": retrieval, "diagnostics": diagnostics}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, help="Evaluate a separate JSON file")
    parser.add_argument("--json", action="store_true", help="Print results without question text")
    args = parser.parse_args(argv)
    try:
        cases = (json.loads(args.cases.read_text(encoding="utf-8-sig"))
                 if args.cases else load("cases.json"))
        report = measure(cases, Router(load("intent_router/train.json")),
                         Index(load("article_search/articles.json")))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps({k: v for k, v in report.items() if k != "errors"}, indent=2))
        return
    search = report["retrieval"]
    print(f"Retrieval on {search['eligible']} answerable cases: "
          f"{search['top1']} ranked first, {search['top3']} in the top three")
    print(f"Correct citations: {report['correct_drafts']}/{report['drafts']} drafts")
    print(f"Reviews: {report['reviews']} | Missed drafts: {report['missed_drafts']}")
    for detail in report["diagnostics"]:
        print(f"Case {detail['case']} ({detail['cause']}): "
              f"expected {detail['expected'] or 'review'}, got {detail['actual'] or 'review'}")


if __name__ == "__main__":
    main()

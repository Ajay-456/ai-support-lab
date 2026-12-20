"""Report draft coverage, correct citations, and human-review decisions."""
from article_search.search import Index
from demo import load, run
from intent_router.router import Router


def measure(cases, router, index):
    drafts = correct = reviews = missed = 0
    errors = []
    for question, expected in cases:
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
    return {"drafts": drafts, "correct_drafts": correct, "reviews": reviews,
            "missed_drafts": missed, "errors": errors}


if __name__ == "__main__":
    report = measure(load("cases.json"), Router(load("intent_router/train.json")),
                     Index(load("article_search/articles.json")))
    print(f"Correct citations: {report['correct_drafts']}/{report['drafts']} drafts")
    print(f"Reviews: {report['reviews']} including {report['missed_drafts']} missed drafts")
    for query, expected, actual in report["errors"]:
        print(f"{query!r} expected {expected or 'review'}, got {actual or 'review'}")

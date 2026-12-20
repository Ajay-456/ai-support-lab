"""Run an offline support workflow and audit its tool trace."""
import argparse
import json
from pathlib import Path

from article_search.search import Index
from intent_router.router import Router
from tracecheck.tracecheck import evaluate

BASE = Path(__file__).resolve().parent


def load(relative):
    return json.loads((BASE / relative).read_text(encoding="utf-8"))


def supported(article, route):
    """Require two distinct matching words seen during intent training."""
    category, _, slug = article["id"].partition("/")
    overlap = set(route["evidence"]).intersection(article["terms"])
    return bool(slug) and category == route["label"] and len(overlap) >= 2


def run(text, router, index):
    calls = []

    def invoke(name, function, *args):
        calls.append(name)
        return function(*args)

    route = invoke("classify", router.predict, text)
    label = route["label"]
    article = None
    if label != "review":
        hits = invoke("search", index.search, text)
        if hits and supported(hits[0], route):
            article = hits[0]
    if article:
        action = "draft"
        output = invoke(
            action, "{0[text]} [{0[id]}]".format, article)
        required = ["classify", "search", "draft"]
    else:
        action = "review"
        output = invoke(action, str, "Needs human review")
        required = ["classify", "review"]
    violations = evaluate({"allowed": ["classify", "search", action],
                           "required": required, "max_calls": 3, "calls": calls})
    return {"article_id": article["id"] if article else None, "route": route, "action": action, "output": output,
            "calls": calls, "violations": violations}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", nargs="?", default="I was charged twice")
    args = parser.parse_args()
    result = run(args.text, Router(load("intent_router/train.json")),
                 Index(load("article_search/articles.json")))
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["violations"])))

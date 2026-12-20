"""Rank short help articles with Okapi BM25 and show matched terms."""
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path


def tokenize(text):
    return re.findall(r"\w+", text.casefold())


class Index:
    def __init__(self, docs):
        if not isinstance(docs, dict) or not docs:
            raise ValueError("expected an object mapping IDs to articles")
        self.docs = docs.copy()
        self.length = {}
        self.postings = defaultdict(dict)
        for key, text in docs.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("article IDs must be nonempty strings")
            if not isinstance(text, str) or not tokenize(text):
                raise ValueError(f"invalid article {key}")
            counts = Counter(tokenize(text))
            self.length[key] = counts.total()
            for term, count in counts.items():
                self.postings[term][key] = count
        self.avg = sum(self.length.values()) / len(docs)

    def search(self, query, k=3):
        if type(k) is not int or k < 1:
            raise ValueError("k must be a positive integer")
        scores = defaultdict(float)
        matches = defaultdict(list)
        for term in sorted(set(tokenize(query))):
            hits = self.postings.get(term, {})
            idf = math.log1p((len(self.docs) - len(hits) + 0.5) / (len(hits) + 0.5))
            for key, freq in hits.items():
                norm = 1.2 * (0.25 + 0.75 * self.length[key] / self.avg)
                scores[key] += idf * freq * 2.2 / (freq + norm)
                matches[key].append(term)
        ranked = sorted(scores, key=lambda x: (-scores[x], x))
        return [{"id": key, "score": round(scores[key], 6), "terms": matches[key],
                 "text": self.docs[key]} for key in ranked[:k]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--docs", type=Path, default=Path(__file__).with_name("articles.json"))
    parser.add_argument("-k", type=int, default=3)
    args = parser.parse_args()
    try:
        engine = Index(json.loads(args.docs.read_text(encoding="utf-8-sig")))
        print(json.dumps(engine.search(args.query, args.k), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

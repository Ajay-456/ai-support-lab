"""Small supervised intent classifier with an abstain option."""
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path


def tokens(text):
    return re.findall(r"\w+", text.casefold())


class Router:
    """Multinomial naive Bayes with add-one smoothing and empirical priors."""

    def __init__(self, examples):
        if not isinstance(examples, dict) or len(examples) < 2:
            raise ValueError("provide at least two labels")
        self.words = defaultdict(Counter)
        self.count = {}
        self.vocab = set()
        for label, rows in examples.items():
            if not isinstance(label, str) or not label.strip() or label == "review":
                raise ValueError("provide nonblank labels other than review")
            if not isinstance(rows, list) or not rows:
                raise ValueError(f"{label} needs a list of training phrases")
            for row in rows:
                if not isinstance(row, str) or not tokens(row):
                    raise ValueError(f"invalid example for {label}")
                self.words[label].update(tokens(row))
            self.count[label] = len(rows)
            self.vocab.update(self.words[label])
        self.denoms = {k: v.total() + len(self.vocab) for k, v in self.words.items()}

    def predict(self, text, threshold=0.65):
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1")
        known = Counter(t for t in tokens(text) if t in self.vocab)
        if not known:
            return {"label": "review", "scores": {}, "evidence": []}
        logs = {}
        for label, freq in self.words.items():
            logs[label] = math.log(self.count[label]) + sum(
                n * math.log((freq[t] + 1) / self.denoms[label])
                for t, n in known.items()
            )
        peak = max(logs.values())
        weights = {k: math.exp(v - peak) for k, v in logs.items()}
        total = sum(weights.values())
        scores = {k: w / total for k, w in weights.items()}
        winners = [k for k, v in logs.items() if math.isclose(v, peak)]
        label = winners[0] if len(winners) == 1 and max(scores.values()) >= threshold else "review"
        return {"label": label, "scores": scores, "evidence": sorted(known)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--train", type=Path, default=Path(__file__).with_name("train.json"))
    parser.add_argument("--threshold", type=float, default=0.65)
    args = parser.parse_args()
    try:
        model = Router(json.loads(args.train.read_text(encoding="utf-8-sig")))
        print(json.dumps(model.predict(args.text, args.threshold), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

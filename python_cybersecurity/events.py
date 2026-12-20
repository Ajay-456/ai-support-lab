"""Read timezone-aware CSV evidence and measure rolling distinct counts."""
import csv
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone


def read_events(path, fields, actions):
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        data = csv.reader(source, strict=True)
        if next(data, None) != fields:
            raise ValueError("expected header " + ",".join(fields))
        for row in data:
            if len(row) != 4 or not all(cell.strip() for cell in row):
                raise ValueError(f"missing or extra field on line {data.line_num}")
            stamp, group, item, action = (cell.strip() for cell in row)
            if action not in actions:
                raise ValueError(f"unknown event on line {data.line_num}")
            try:
                when = datetime.fromisoformat(stamp)
                if when.utcoffset() is None:
                    raise ValueError
                when = when.astimezone(timezone.utc)
            except (ValueError, OverflowError) as exc:
                raise ValueError(f"expected ISO timestamp with offset on line {data.line_num}") from exc
            rows.append((when, group, item, action))
    if not rows:
        raise ValueError("no events")
    # Stable sort preserves input order when timestamps are identical.
    return sorted(rows, key=lambda row: row[0])


class Window:
    def __init__(self):
        self.queue = deque()
        self.items = Counter()
        self.actions = Counter()

    def add(self, when, item, action):
        self.queue.append((when, item, action))
        self.items[item] += 1
        self.actions[action] += 1

    def expire(self, cutoff):
        while self.queue and self.queue[0][0] < cutoff:
            _, item, action = self.queue.popleft()
            for counts, key in ((self.items, item), (self.actions, action)):
                counts[key] -= 1
                if not counts[key]:
                    del counts[key]


def windows(rows, seconds, include):
    if not 1 <= seconds <= 86400:
        raise ValueError("window must be 1 to 86400 seconds")
    buckets = defaultdict(Window)
    duration = timedelta(seconds=seconds)
    for when, group, item, action in rows:
        window = buckets[group]
        window.expire(when - duration)
        if action in include:
            window.add(when, item, action)
        yield when, group, item, action, window

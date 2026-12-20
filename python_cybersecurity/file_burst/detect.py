"""Summarize unusually concentrated changes to distinct files per host."""
from ..events import read_events, windows


def scan(path, threshold=8, seconds=60):
    if threshold < 2:
        raise ValueError("threshold must be at least 2")
    changes = {"write", "rename", "delete"}
    data = read_events(path, ["time", "host", "file_id", "action"], changes | {"read"})
    alerts = {}
    for when, host, _, action, window in windows(data, seconds, changes):
        count = len(window.items)
        if action == "read" or count < threshold:
            continue
        alert = alerts.setdefault(host, {
            "host": host, "first_alert_utc": when.isoformat(),
            "peak_files": 0, "priority": "review"
        })
        if count > alert["peak_files"]:
            alert.update(peak_files=count, peak_utc=when.isoformat(),
                         events_at_peak=dict(window.actions))
        if window.actions["rename"] and window.actions["delete"]:
            alert["priority"] = "high"
            alert["rename_and_delete_utc"] = when.isoformat()
    return list(alerts.values())

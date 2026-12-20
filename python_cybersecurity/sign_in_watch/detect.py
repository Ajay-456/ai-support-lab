"""Group failed sign-ins by source and look for subsequent access."""
from ipaddress import ip_address
from ..events import read_events, windows


def scan(path, threshold=5, seconds=600):
    if threshold < 2:
        raise ValueError("threshold must be at least 2")
    data = read_events(path, ["time", "source_ip", "account", "result"], {"failure", "success"})
    rows = []
    for when, source, account, result in data:
        try:
            source = str(ip_address(source))
        except ValueError as exc:
            raise ValueError("invalid source IP in sign-in export") from exc
        rows.append((when, source, account, result))

    alerts = {}
    for when, source, account, result, window in windows(rows, seconds, {"failure"}):
        count = len(window.items)
        if count < threshold:
            continue
        alert = alerts.setdefault(source, {
            "source_ip": source, "peak_accounts": 0, "matched_successes": 0,
            "first_alert_utc": when.isoformat(), "priority": "review"
        })
        if count > alert["peak_accounts"]:
            alert.update(peak_accounts=count, peak_utc=when.isoformat(),
                         failures_in_peak=len(window.queue))
        if result == "success" and account in window.items:
            alert["priority"] = "high"
            alert["matched_successes"] += 1
            alert["last_matched_success_utc"] = when.isoformat()
    return list(alerts.values())

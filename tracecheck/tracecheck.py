"""Check recorded agent tool calls without replaying them."""
import argparse
import json
import sys
from pathlib import Path


def evaluate(case):
    """Return violations in a single independent run."""
    if not isinstance(case, dict) or set(case) != {"allowed", "required", "max_calls", "calls"}:
        raise ValueError("expected allowed, required, max_calls and calls")
    for key in ("allowed", "required", "calls"):
        items = case[key]
        if not isinstance(items, list) or any(
            not isinstance(x, str) or not x.strip() for x in items
        ):
            raise ValueError(f"{key} must be a list of nonempty tool names")
    limit = case["max_calls"]
    if type(limit) is not int or limit < 0:
        raise ValueError("max_calls must be a nonnegative integer")
    allowed = set(case["allowed"])
    required = case["required"]
    if not allowed.issuperset(required) or len(required) > limit:
        raise ValueError("required sequence conflicts with allowed tools or budget")

    errors = []
    calls = case["calls"]
    cursor = 0
    for position, tool in enumerate(calls, 1):
        if tool not in allowed:
            errors.append(f"call {position}: unexpected tool {tool}")
        if cursor < len(required) and tool == required[cursor]:
            cursor += 1
    if cursor < len(required):
        errors.append(f"required step {cursor + 1} missing or out of order: {required[cursor]}")
    if len(calls) > limit:
        errors.append(f"budget exceeded: {len(calls)} calls, limit {limit}")
    return errors


def check_suite(data):
    if not isinstance(data, dict) or not data:
        raise ValueError("expected a nonempty object of named cases")
    results = {}
    for name, case in data.items():
        if not name.strip():
            raise ValueError("empty case name")
        try:
            results[name] = evaluate(case)
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc
    return results


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.suite.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
        results = check_suite(data)
    except (OSError, ValueError) as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for name, issues in results.items():
            print("FAIL" if issues else "PASS", name)
            for issue in issues:
                print("  -", issue)
        print(f"{sum(not issues for issues in results.values())}/{len(results)} passed")
    return int(any(results.values()))


if __name__ == "__main__":
    sys.exit(main())

# TraceCheck

Test how a Python agent uses tools, offline. Catch unexpected calls, skipped steps and runaway retries in recorded runs. No API key, network access or third-party packages required. Tested with Python 3.12.

## Try it

From the project directory run

```sh
python -m unittest -v
python tracecheck.py examples/demo.json
```

The demo intentionally fails one case. A draft assistant drafted before reading and then called send. Change the second calls list to `["read", "draft"]` and run it again. Both cases should pass.

## Check your own agent

Record each attempted tool name immediately before dispatch. Use one named case per run. Keep expected rules independent of the agent output.

```python
from tracecheck import evaluate

def check_run(recorded_names):
    return evaluate({
        "allowed": ["lookup", "draft"],
        "required": ["lookup", "draft"],
        "max_calls": 3,
        "calls": recorded_names,
    })

assert check_run(["lookup", "lookup", "draft"]) == []
assert check_run(["lookup", "send"])
```

Names are case-sensitive. Required steps must occur in order, with other allowed calls permitted between them. Repeated steps need separate calls. An early draft followed by lookup and another draft satisfies the sequence. To forbid every early draft you would need a stricter rule. Every call counts toward the budget.

Use `python tracecheck.py examples/demo.json --json` for a map of case names to errors. Exit codes are 0 for success, 1 for violations and 2 for invalid input. For CI, run the command against your own passing suite after the unit tests.

This checker never executes tools. It cannot block actions, inspect arguments, verify success or judge answer quality. Keep private logs out of Git. The examples are synthetic.

## Contribute

Report issues with a minimal synthetic JSON case, expected behavior and actual output. Include a regression test in each fix. Run the unit tests before opening a pull request.

Good first feature: add an optional per-tool retry limit. Start with a failing test where four lookups fit the total budget but exceed the lookup limit. Preserve existing cases and document how zero is handled.

MIT licensed.

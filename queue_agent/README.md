# Queue Agent

A local support automation bot that decides which tool to use next, remembers completed tickets and keeps every draft behind a human approval step. It uses the other three projects in AI Support Lab. Run the commands from the repository root with Python 3.11 or later.

## Try a five-ticket batch

```sh
python -m queue_agent run queue_agent/sample.csv
python -m queue_agent list --status pending
python -m queue_agent show T01
python -m queue_agent approve T01
python -m queue_agent show T05
python -m queue_agent reject T05 --reason incomplete
python -m queue_agent export
```

On a fresh queue the first run prepares three drafts and sends two items to the local review list. Read the draft and cited article before approving it. The example export prints only T01 as JSON Lines. No email or external API is called. Export reads all approved rows each time. Consumers should deduplicate by ticket ID.

## Review one ticket at a time

Use `python -m queue_agent list --status review` to find cases needing manual attention. The filter also accepts `queued` (awaiting processing), `pending` (awaiting approval) and `approved` (ready to export). Omit the filter for the entire queue. The list prints one JSON object per line in import order. No matches produce no output.

Run `python -m queue_agent show T03` to see the original request, decision reason and tool calls together. The sample refund request has no draft, so it stays in review. For an interrupted batch, use `list --status queued` to find unfinished work. An unprocessed ticket has only its ID, text and status. An unknown ID returns exit code 2.

Only `show` includes the original ticket text. Keep that output private. Inspecting a ticket does not process it, approve it or change its status. Export still includes approved tickets only.

### Separate referrals from rejected drafts

After the example above, run these commands to see why each ticket needs attention.

```sh
python -m queue_agent list --review-source agent
python -m queue_agent list --review-source reviewer
python -m queue_agent show T05
```

The first list contains T03 and T04, where the agent stopped without a draft. The second contains T05, where a person rejected a draft. Both filters imply `--status review`. Use `list --status review` to see both groups together in import order.

The original `reason` explains the agent's decision. For T05 the article matched, but the sample reviewer marked the answer incomplete. The queue saves `review_source` and the optional `rejection_reason` alongside the original draft. Choose `wrong-article`, `incomplete` or `other` when rejecting a pending draft. Omit `--reason` to leave the category null. Free-text notes are unsupported. Rejections stay local and do not retrain the classifier.

Existing queues need no migration. Older review tickets with a retained draft count as reviewer rejections with an unknown category. Reading them leaves the stored result unchanged.

## Follow one decision

For T02, “Track my package,” the classifier initially lacks evidence. The agent substitutes “parcel” for “package” using its local dictionary. It classifies the new query, searches for articles, then prepares a draft based on delivery/tracking. Inspect the calls field to see these five actions. T03 asks for a refund. The invoice article shares too little evidence, so the agent stops for manual review.

The controller in [agent.py](agent.py) uses a rule-based policy, a learned naive Bayes classifier, BM25 search and TraceCheck. It has no external LLM. It can reformulate once and takes at most five actions. A weak match or exhausted budget leads to review. Synonyms can alter meaning and a draft may still be wrong.

## Check which database you opened

Use a dedicated path for each queue. Only `run` can initialize a missing or empty database, and it validates the CSV first. For example, run these commands from the project root.

```sh
python -m queue_agent --db private-traces/example.sqlite3 run queue_agent/sample.csv
python -m queue_agent --db private-traces/example.sqlite3 list --status pending
```

On a fresh queue the second command lists T01, T02 and T05. The commands `list`, `show` and `export` open SQLite in read-only mode. The commands `resume`, `approve` and `reject` require an existing writable queue.

If the file is missing or lacks the expected queue table, inspection and recovery exit with code 2. Check the working directory and the original `--db` path before retrying. A successful resume with zero processed tickets means the selected queue has no work to process. The schema check cannot distinguish two valid queues or identify another database with an identical table layout.

## Recover when one ticket keeps failing

Normal `run` and `resume` stop at the first agent error. Previously committed tickets keep their decisions. If the agent raises ValueError or RuntimeError, the CLI now exits with code 1 and prints the JSON-quoted ticket ID on standard error. It omits the exception message because it may contain request text. Treat IDs as private.

### Retry one ticket

Suppose B failed and C is still waiting. To process C without retrying B or touching later work, use the same database and run these commands.

```sh
python -m queue_agent list --status queued
python -m queue_agent resume --ticket C
python -m queue_agent show C
```

Substitute an actual queued ID. For an ID beginning with a dash, use `--ticket=-example`. A missing ID or a ticket already in review, pending or approved returns exit code 2. If C fails, it stays queued. After fixing B, retry it with `python -m queue_agent resume --ticket B`. Successful processing can produce a pending draft or a review decision. It never grants approval.

### Continue past failures

To try all remaining work, use the following commands instead. The options `--ticket` and `--continue-on-error` cannot be combined.

```sh
python -m queue_agent resume --continue-on-error
python -m queue_agent list --status queued
```

The recovery pass tries each queued ticket at most once in import order. If the agent raises ValueError or RuntimeError, that ticket stays queued while later tickets can finish. Tickets added after the pass starts wait for the next pass. An uncertain answer is a completed decision in review, so it is never automatically retried.

For example, if ticket B fails and C succeeds, the command prints a processed count of one and reports B on standard error. Exit code 1 means some tickets failed. A successful pass returns 0, including an empty queue. The failure summary contains IDs only. Interruptions, database errors and invalid decision states still stop the pass.

Inspect a failed ticket with `python -m queue_agent show B`, substituting an actual ID. After correcting the cause, run `python -m queue_agent resume`. Only queued tickets are eligible. Resuming never approves a draft.

## Bring your own CSV

Use UTF-8 with exactly two headers, id and text. Quote fields containing commas. IDs must be unique within each batch. Reimporting the same ID and text preserves the previous decision. A changed text for an existing ID rolls back the import. Use a fresh ID for a revised request.

```sh
python -m queue_agent --db private-traces/second.sqlite3 run queue_agent/sample.csv
python -m queue_agent --db private-traces/second.sqlite3 resume
python -m unittest queue_agent.test_agent -v
```

By default the queue lives in private-traces/tickets.sqlite3. Each ticket commits separately. After an interruption, resume processes queued tickets, including the interrupted one. Processing is serial. Rejected and uncertain tickets stay in review for manual handling. Approval is a local operator action with no user authentication. SQLite stores input text and drafts in plain text. Use synthetic data and keep the database and exports out of Git.

## Use a custom agent from Python

Pass an object with a `run(text)` method to `queue_agent.queue.process`. The queue reads the returned dictionary without modifying it, so a cached result can be reused. For example, this agent always asks for human review.

```python
from contextlib import closing
from queue_agent.queue import connect, enqueue, process, report


class ReviewOnly:
    result = {"status": "review", "reason": "No matching article"}

    def run(self, text):
        return self.result


with closing(connect(":memory:")) as db:
    enqueue(db, {"A": "Synthetic request", "B": "Synthetic request"})
    assert process(db, ReviewOnly()) == 2
    assert [row["id"] for row in report(db, review_source="agent")] == ["A", "B"]
    assert list(report(db, approved_only=True)) == []
```

Return `pending` with a nonblank article ID and draft, or `review` with no draft. The queue accepts optional string fields `intent` and `reason` and a list of tool names in `calls`. A malformed decision stops processing even with `--continue-on-error`. The ticket stays queued for retry after you fix the agent.

The queue takes IDs and status from SQLite when displaying results. It ignores extra agent fields such as `text`, `debug` and reviewer feedback, when saving new results. It also filters unknown fields when reading older queues. This does not redact strings inside allowed fields. Keep requests and private data out of draft text, explanations and tool names. An incomplete draft in an older database cannot be approved or exported.

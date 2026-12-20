# Queue Agent

A local support automation bot that decides which tool to use next, remembers completed tickets and keeps every draft behind a human approval step. It uses the other three projects in AI Support Lab. Run the commands from the repository root with Python 3.11 or later.

## Try a five-ticket batch

```sh
python -m queue_agent run queue_agent/sample.csv
python -m queue_agent list
python -m queue_agent approve T01
python -m queue_agent reject T05
python -m queue_agent export
```

On a fresh queue the first run prepares three drafts and sends two items to the local review list. Read the draft and cited article before approving it. The example export prints only T01 as JSON Lines. No email or external API is called. Export reads all approved rows each time. Consumers should deduplicate by ticket ID.

## Follow one decision

For T02, “Track my package,” the classifier initially lacks evidence. The agent substitutes “parcel” for “package” using its local dictionary. It classifies the new query, searches for articles, then prepares a draft based on delivery/tracking. Inspect the calls field to see these five actions. T03 asks for a refund. The invoice article shares too little evidence, so the agent stops for manual review.

The controller in [agent.py](agent.py) uses a rule-based policy, a learned naive Bayes classifier, BM25 search and TraceCheck. It has no external LLM. It can reformulate once and takes at most five actions. A weak match or exhausted budget leads to review. Synonyms can alter meaning and a draft may still be wrong.

## Bring your own CSV

Use UTF-8 with exactly two headers, id and text. Quote fields containing commas. IDs must be unique within each batch. Reimporting the same ID and text preserves the previous decision. A changed text for an existing ID rolls back the import. Use a fresh ID for a revised request.

```sh
python -m queue_agent --db private-traces/second.sqlite3 run queue_agent/sample.csv
python -m queue_agent --db private-traces/second.sqlite3 resume
python -m unittest queue_agent.test_agent -v
```

By default the queue lives in private-traces/tickets.sqlite3. Each ticket commits separately. After an interruption, resume processes queued tickets, including the interrupted one. Processing is serial. Rejected and uncertain tickets stay in review for manual handling. Approval is a local operator action with no user authentication. SQLite stores input text and drafts in plain text. Use synthetic data and keep the database and exports out of Git.

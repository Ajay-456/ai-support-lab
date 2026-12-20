# AI Support Lab

Four offline Python projects answer a practical question. When should a support assistant draft a reply, and when should it ask a person to review the request?

| Project | Input | Output |
| --- | --- | --- |
| [Intent Router](intent_router/) | Labeled phrases and a question | Learned category, scores and matching words |
| [Article Search](article_search/) | Article collection and query | BM25 results with document IDs and matched terms |
| [TraceCheck](tracecheck/) | Recorded tool calls and policy | Unexpected calls, missing steps and budget violations |
| [Queue Agent](queue_agent/) | CSV batch and human decisions | Resumable SQLite queue and approved drafts |

## Python cybersecurity

Three additional [defensive Python tools](python_cybersecurity/) analyze saved evidence offline. Try the built-in synthetic examples from the repository root.

| Project | Command |
| --- | --- |
| [Mail Triage](python_cybersecurity/mail_triage/) | `python -m python_cybersecurity mail` |
| [Sign-in Watch](python_cybersecurity/sign_in_watch/) | `python -m python_cybersecurity signins` |
| [File Burst](python_cybersecurity/file_burst/) | `python -m python_cybersecurity files` |

## Automate a batch

Run these commands from the repository root. The [Queue Agent guide](queue_agent/README.md) walks through approvals, restart behavior and exporting approved drafts.

```sh
python -m queue_agent run queue_agent/sample.csv
python -m queue_agent list
```

## Start in five minutes

Extract the archive or clone the repository. Open a terminal in the folder containing demo.py. Use Python 3.11 or later. Everything runs with the standard library, offline, without credentials.

```sh
python demo.py "I was charged twice"
python demo.py "Can I speak to someone?"
python -m unittest discover -v
python benchmark.py
```

The first example should cite **billing/duplicate** after classify, search and draft. The second should go directly to review. On Windows, try py instead of python if needed.

The classifier learns from 18 synthetic phrases. If its top score clears 0.65, the demo looks up a help article. The article must belong to the predicted category and share at least two distinct words with the query that also occur in the training vocabulary. When the classifier recognizes the word `refund` or `address`, that word must also match the article. Otherwise the workflow requests review. Drafts quote the matched article with its ID. Nothing is sent to a customer. The audit runs after the actions and cannot prevent them.

## Explore the three underlying tools

```sh
python intent_router/router.py "reset my password"
python article_search/search.py "late delivery" -k 2
python tracecheck/tracecheck.py tracecheck/examples/demo.json
```

The last command intentionally exits with code 1. It catches an unexpected send in a recorded trace. Change the second calls array to ["read", "draft"] and rerun to see both cases pass.

## Measure a change

Each row of cases.json pairs a question with a desired article ID or null for review. The benchmark reports wrong citations and missed drafts separately. Add a question in your own words, run the benchmark, then change one training example and compare the results. Keep an untouched evaluation set for any independent accuracy claims.

The included examples are small smoke tests. A matching category alone cannot prove an article answers a question. A refund request can retrieve an invoice article because both mention payment. The subject check blocks that draft even if the query also mentions an invoice. This rule uses exact words and may miss synonyms, plurals or negation. Review drafts before use. The demo has no generative language model or live customer connections.

## Contribute

See the [five-minute feedback exercise](CONTRIBUTING.md) to test a new ticket and report an unexpected decision. Use synthetic examples only. Include expected and actual behavior, a minimal reproduction, and a regression test. Never submit customer conversations, private work files or credentials. Run the tests and benchmark before opening a pull request. The GitHub Actions workflow runs tests on three Python versions and prints benchmark results for inspection.

Useful first contributions include adding per-tool call limits to TraceCheck, evaluating synonyms in Article Search and measuring abstention by class in Intent Router.

[MIT license](LICENSE)

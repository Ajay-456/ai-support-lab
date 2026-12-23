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

The classifier learns from 18 synthetic phrases. If its top score clears 0.65, the demo looks up a help article. The article must belong to the predicted category and share at least two distinct words with the query that also occur in the training vocabulary. The demo checks the full question for `refund`, `refunds`, `refunded`, `refunding`, `address` and `addresses`. Each of these words must also match the article, even if the classifier ignored it. Otherwise the workflow requests review. Drafts quote the matched article with its ID. Nothing is sent to a customer. The audit runs after the actions and cannot prevent them.

## Explore the three underlying tools

```sh
python intent_router/router.py "reset my password"
python article_search/search.py "late delivery" -k 2
python tracecheck/tracecheck.py tracecheck/examples/demo.json
```

The last command intentionally exits with code 1. It catches an unexpected send in a recorded trace. Change the second calls array to ["read", "draft"] and rerun to see both cases pass.

## Measure a change

The benchmark evaluates the demo and independently searches for every expected article, even when the classifier chooses review before searching. Compare the number of articles ranked first or in the top three with the number of correct drafts. A high search score can coexist with missed drafts.

Run `python benchmark.py --json` to get counts and diagnostics without the question text. For a separate evaluation, copy [cases.json](cases.json) to a new file, edit the synthetic examples and run `python benchmark.py --cases my_cases.json --json`. Each row pairs a nonempty question with an existing article ID or `null` for human review. Review-only cases are excluded from the retrieval counts.

For each mismatch, `case` is the one-based row number. `expected_rank` is null if the target was outside the top three or the case called for review. The diagnostic names the first point of disagreement.

| Cause | What to inspect |
| --- | --- |
| `router_review` | The classifier abstained before looking up an article. |
| `wrong_category` | The predicted category differs from the expected article category. |
| `ranking` | The correct category was selected but the article did not rank first. |
| `evidence_check` | The correct article ranked first but failed the draft checks. |
| `unexpected_draft` | A draft was produced for a review-only case. |

The bundled training phrases omit filler words like “my” and “a” so they cannot supply a second matching term or skew the classifier toward one category. For example, “a parcel” should go to review while “track my parcel” should get tracking instructions. The example data informed this change. Keep separate, unseen examples for any independent accuracy claims.

The included examples are small smoke tests. A matching category alone cannot prove an article answers a question. A refund request can retrieve an invoice article because both mention payment. The subject check blocks that draft even if the query also mentions an invoice. These checks use exact words and may miss other forms, synonyms or negation. Review drafts before use. The demo has no generative language model or live customer connections.

### Check for partial replies

Run `python benchmark.py --cases review_cases.json` for eight synthetic requests that should go to review and six single-topic controls that should get drafts. These examples helped develop the checks. The original ten-case benchmark remains separate.

For example, try `python demo.py "download invoice and duplicate charge"`. The invoice article matches two words, but the duplicate charge article covers a different part of the request. Both the demo and Queue Agent ask for review when the first hit matches at least two distinct training words and another top-three hit matches at least two, including one missing from the first hit. The queue stops before trying synonyms in this case. A second article matching only a subset of the first article's words does not trigger this check.

The rule can send a single request with extra context to review. It can also miss a second topic with only one recognized word. Always inspect drafts before approval.

## Contribute

See the [five-minute feedback exercise](CONTRIBUTING.md) to test a new ticket and report an unexpected decision. Use synthetic examples only. Include expected and actual behavior, a minimal reproduction, and a regression test. Never submit customer conversations, private work files or credentials. Run the tests and benchmark before opening a pull request. The GitHub Actions workflow runs tests on three Python versions and prints benchmark results for inspection.

Useful first contributions include adding per-tool call limits to TraceCheck, evaluating synonyms in Article Search and measuring abstention by class in Intent Router.

[MIT license](LICENSE)

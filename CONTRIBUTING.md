# Test a support decision

You can help by finding a question where the assistant chooses the wrong article or sends an answerable request for review. The demo runs offline with Python 3.11 or later. No API key or account is required.

From the repository root, try these two requests.

```sh
python demo.py "Download my invoice receipt"
python demo.py "Refund my invoice payment"
```

The first should draft a reply citing billing/invoice. The second should request human review because the invoice article does not explain refunds. Try one variation in your own words. Look at action, article_id and the evidence words.

## Report an unexpected result

Search [existing issues](https://github.com/Ajay-456/ai-support-lab/issues) first. If you find a new problem, [open an issue](https://github.com/Ajay-456/ai-support-lab/issues/new) with the following details.

- Python version and operating system
- Exact command using a fictional question
- Expected action and article ID, if applicable
- Actual action and article ID
- Why the difference matters

Use invented examples only. Omit real messages, credentials, private files and customer details. Do not attach your queue database.

## Test a change

Add a small regression test that fails before the change. Check both a case that should produce a draft and a similar one that should go to review. Run the following commands and include the results in your pull request.

```sh
python -m unittest discover -v
python benchmark.py
```

The benchmark uses a small synthetic dataset. Report wrong drafts and missed drafts separately. These results do not measure usage or real-world accuracy.

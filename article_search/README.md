# Article Search

Retrieve ranked text for a support assistant. Run from this folder with Python 3.11+.

```sh
python search.py "parcel delivery" -k 2
python search.py "reset password" --docs articles.json
```

Use a JSON object with unique article IDs as keys and short articles as values. The integrated demo expects IDs of the form category/slug. Replace the sample text with reviewed material before real use.

The inverted index stores term counts per article. BM25 rewards matches on less common words, caps the effect of repetition and adjusts for length (k1 = 1.2, b = 0.75). Scores are relative to the corpus. Matching ignores case, punctuation and repeated query words. Ties use ascending article ID. An empty result means there were no matching tokens.

Try "package" instead of "parcel" to see the limits of word matching. Compare a synonym expansion against the labeled cases before using it.

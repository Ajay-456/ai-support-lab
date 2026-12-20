# Intent Router

Learn an intent from labeled phrases using multinomial naive Bayes. Run from this folder with Python 3.11+.

```sh
python router.py "I need a password reset"
python router.py "I need a password reset" --threshold 0.95
```

Edit train.json or use --train PATH. Each label maps to a nonempty array of example strings. Reserve review for abstentions. Each invocation retrains on the file. Scores use class frequencies as priors and add one to each vocabulary count. Computation uses log probabilities to handle long inputs. Unknown tokens are ignored. Ties, empty evidence and scores below the threshold go to review.

Try adding a fourth category with several examples. When using the combined demo, give the corresponding articles IDs starting with the same category and a slash. Keep test questions separate from training examples. Scores on this tiny corpus can be overconfident.

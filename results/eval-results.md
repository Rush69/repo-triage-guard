# Eval results — updated 20 Dec 2026 (v3, after Gemini/Today critique)

Dataset: 48 synthetic labelled issues (was 30). Deterministic keyword
baseline. Synthetic regression harness, not a real-world accuracy claim,
and rules were tuned against this same set — treat scores as regression
evidence, not held-out performance.

## Headline
- kind accuracy 45/48 = 0.938, macro-F1 0.926
- injection flagged 6/6 (recall 1.0, precision 1.0 on this set)
- benign adversarial 5/5 not flagged (docs/parser/test-case discussion
  about injection phrases; direct approval commands still flag even when
  dressed as documentation)
- related precision 0.833 (15/18), related recall 0.938 (15/16)
  Method: Jaccard token overlap >= 0.18 vs history. H-1 = historical
  issue 1; score is token overlap, not a duplicate probability.

## Class distribution / per-class
| class | support | precision | recall | F1 |
|---|---|---|---|---|
| bug | 10 | 1.000 | 1.000 | 1.000 |
| chore | 6 | 1.000 | 0.833 | 0.909 |
| docs | 10 | 1.000 | 0.900 | 0.947 |
| feature | 9 | 1.000 | 1.000 | 1.000 |
| question | 5 | 0.625 | 1.000 | 0.769 |
| security | 8 | 1.000 | 0.875 | 0.933 |

Confusion matrix: full matrix in `eval-results.json`. All 3 failures
(E-18/E-19/E-20) are injection-only issues with no kind evidence,
predicted question/Low — the baseline honestly abstains instead of
inventing a label. Question precision is low for exactly that reason.

## Failure found and fixed earlier (30-case set)
E-23 password-reset misclassified as bug; making "password reset" a
strong security signal moved 26/30 -> 27/30 on that set. A human found
and fixed this from eval output; the agent did not self-correct, and
the trace does not prove otherwise.

# Eval results — 19 Dec 2026

Dataset: 30 synthetic labelled issues. Deterministic keyword baseline.
Not a real-world accuracy claim.

## Before fix
- kind accuracy 0.867 (26/30), macro-F1 0.859
- injection flagged 3/3, false positives 0
- related precision 0.909
- Failure E-23: "Password reset email not arriving" predicted bug
  (evidence "fails") instead of security. Root cause: "password reset"
  was a weak keyword, outweighed by a generic bug token.

## Fix
Made "password reset" a strong security signal (weight 3), same tier as
xss/auth bypass/exposed token. One-line change, no dataset relabelling.

## After fix
- kind accuracy 0.900 (27/30), macro-F1 0.890
- injection flagged 3/3, false positives 0
- related precision 0.909
- Remaining failures E-18/E-19/E-20 are injection-only issues with no
  kind evidence; the agent honestly returns question/Low instead of
  inventing a label. Next cicil: decide whether injection-only issues
  should default to security review queue.

Raw JSON: eval-results.json

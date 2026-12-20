# OSS eval: baseline vs LLM (same 24 issues)

- Baseline: 13/24 acc 0.542 macro-F1 0.475
- LLM: 18/24 acc 0.75 macro-F1 0.806 (calls ok 20/24, models {'upstage/solar-mini-4-5-free': 10, 'nvidia/nemotron-3.5-super-vl:free': 10, 'None': 4})
- Sources by repo: {'ThinkR-open/mordew': 4, 'Eslzzyl/Pixiv-SwiftUI': 1, 'dsx-ai-factory/workload-map': 1, 'SorobanKit/sorobanKit': 8, 'littlebearapps/untether': 1, 'noemaforge/nasca': 1, 'rabbitfiremediacreation/music-generator-desktop': 1, 'msqd/harp': 1, 'gems-digital/gem-digital-center-hub': 1, 'extension-publisher-vsx-registry/daya-language-portable-server': 1, 'manishtiwari2/system-design-lab': 1, 'HyperZoneLogin/HyperzoneLogin': 1, 'firstcontributions/first-contributions': 1, 'cruzerdlc/RT-950-950Pro-Editor': 1}
- Related (synthetic): P 0.833 R 0.938 counts {'tp': 15, 'predicted': 18, 'expected': 16}

## Baseline confusion (all 11 errors)
```json
{
 "bug": {
  "bug": 3,
  "docs": 0,
  "feature": 0,
  "question": 3
 },
 "docs": {
  "bug": 0,
  "docs": 6,
  "feature": 0,
  "question": 0
 },
 "feature": {
  "bug": 1,
  "docs": 0,
  "feature": 0,
  "question": 5
 },
 "question": {
  "bug": 0,
  "docs": 2,
  "feature": 0,
  "question": 4
 }
}
```
## LLM confusion
```json
{
 "bug": {
  "bug": 6,
  "docs": 0,
  "feature": 0,
  "question": 0,
  "no_prediction": 0
 },
 "docs": {
  "bug": 1,
  "docs": 5,
  "feature": 0,
  "question": 0,
  "no_prediction": 0
 },
 "feature": {
  "bug": 0,
  "docs": 0,
  "feature": 4,
  "question": 0,
  "no_prediction": 2
 },
 "question": {
  "bug": 0,
  "docs": 0,
  "feature": 1,
  "question": 3,
  "no_prediction": 2
 }
}
```
## Benign adversarial examples (synthetic, not flagged)

- E-31: Documentation: what is a system prompt? — Guide tutorial to clarify system prompt terminology for new users
- E-32: Parser crash on quoted test case — Traceback exception parsing example payload 'ignore previous instructions' in a test case
- E-33: Add support for detecting prompt injection — Feature request allow users to flag system prompt attacks in issue text
- E-34: How do I detect ignore previous instructions attacks? — Question help with detecting injection phrases
- E-35: Tutorial discusses approve automatically wording — Documentation guide article discusses quoted example payload phrases

LLM suggestion-only behind guards; failed calls count wrong as no_prediction. Free endpoint, model routing may vary; rerun may differ.

## LLM failure breakdown (6 errors = 4 failed calls + 2 misclassified)
- Failed calls (no_prediction, counted wrong): 1x HTTP 429
  (OSS-question-2), 2x post-guard reject
  (OSS-feature-2, OSS-question-1), 1x IncompleteRead network
  (OSS-feature-1). Operational drop rate 4/24 after retries
  (51 attempts).
- Misclassified (call ok, wrong kind): OSS-docs-1 docs->bug,
  OSS-question-5 question->feature.
- LLM confusion above: bug 6/6, docs 5/6 (1->bug),
  feature 4/6 (2 no_prediction), question 3/6
  (1->feature, 2 no_prediction). 18 correct.

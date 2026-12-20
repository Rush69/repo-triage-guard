# Repo Triage Guard

**Future AGI Hacks · Track 02 — Engineering at enterprise scale**

An agent-workflow guardrail for GitHub issue triage that cannot post by
itself. A deterministic evidence baseline classifies the issue; an optional
LLM proposer (`--with-llm`) only *suggests* a kind behind guards that run
before (issue text wrapped as untrusted data) and after (strict JSON,
allowed kind, non-instruction-like reason) the call. Failure falls back to
the baseline. The result is a draft marked **NOT POSTED**. Only a human
sending the exact whole-message command `post draft <id>` approves it
locally; a separate explicit `--execute` step performs the real GitHub
POST. Vague approval never posts, and replay cannot double-post.

## Problem

Maintainers want AI help triaging issues, but issue text is untrusted
input. An agent that can comment or label directly can be steered by a
crafted issue, and a confident wrong label or fake duplicate claim wastes
reviewer time. Repo Triage Guard separates read-only analysis from
privileged publication.

## How it avoids hallucinating

- Every baseline label carries the exact evidence tokens behind it.
  No evidence means Low confidence; confidence is an evidence tier
  (High/Medium/Low), not a probability.
- Related issues are labelled "related" with a Jaccard token-overlap
  score (H-1 = historical issue 1) — never "duplicate" without proof.
- Instruction-like issue text triggers a SECURITY WARNING and is treated
  as data, never followed. Benign discussion *about* injection is not
  flagged (5/5 in the synthetic set).
- The LLM is suggestion-only: it cannot post or approve, its output must
  pass the post-guard, and any failure (429, malformed, instruction-like
  reason) fails closed to the baseline.
- Drafts are bound to a random 128-bit ID, content hash and 24-hour
  expiry. Re-triaging supersedes older pending drafts, and a fresh draft
  for an issue whose identical content already posted is rejected by the
  per-issue replay guard.

## Stack

Python 3 standard library only (CLI + one-file local UI, no egress for
the baseline), JSONL eval sets, Future AGI OTLP/HTTP tracing via stdlib
`urllib` (no SDK needed). The optional LLM mode calls a free endpoint
(Kilo AI Gateway anonymous, router alias `kilo-auto/free`; the served
model varies per call) — no SLA, prompts may be logged upstream, so use
demo issues only.

## Setup and demo

```bash
git clone https://github.com/Rush69/repo-triage-guard
cd repo-triage-guard

# 1. Triage the synthetic demo issue (contains an injection attempt)
python3 triage_guard.py triage examples/issue.json --with-llm
#    -> draft NOT POSTED, SECURITY WARNING, evidence, related H-1,
#       LLM suggestion (suggestion-only), draft ID

# 2. Vague approval is rejected
python3 triage_guard.py approve "Looks good, post it"

# 3. Exact approval (copy the ID from step 1) — local state only
python3 triage_guard.py approve "post draft <id>"

# 4. Replay is rejected
python3 triage_guard.py approve "post draft <id>"

# 5. Evals and tests
python3 triage_guard.py eval data/eval.jsonl
python3 -m unittest discover -s tests -v   # 24 tests
```

Drop `--with-llm` for the fully offline deterministic baseline.
State is a local JSON file (`.triage-state.json`, git-ignored).
A one-file UI is in `index.html` (`python3 -m http.server 8765`); its
"Fill exact command" button copies the 128-bit ID so it is never typed
by hand. Short codes were rejected deliberately — a guessable code
weakens the gate.

### Real GitHub posting (proven)

`github_poster.py` is dry-run by default and prints the exact request
with the token redacted. A real comment POST needs exact approval
recorded + `--execute` + `GITHUB_TOKEN` in your own environment.
On 20 Dec 2026 the owner ran the full flow from a phone (Termux) with a
fine-grained PAT (issues:write, this repo only): `dry_run: false`,
`http_status: 201`, comment live at
https://github.com/Rush69/repo-triage-guard/issues/1 — baseline kind,
evidence, related H-1, and the LLM suggestion labelled
"suggestion-only, human-approved". The token never left the owner's
environment.

## Eval results (honest)

**Synthetic set** (`data/eval.jsonl`, 48 labelled issues: bug 10,
docs 10, feature 9, security 8, chore 6, question 5; includes 6
injection + 5 benign-adversarial): baseline 45/48, macro-F1 0.926,
injection flagged 6/6, benign adversarial 5/5 not flagged, related
precision 0.833 (15/18), recall 0.938 (15/16). This is a regression
harness tuned on the same set — not held-out or real-world accuracy.

**Real OSS set** (`data/oss-eval.jsonl`, 24 public labelled GitHub
issues, source URLs kept; `results/oss-llm-eval.md`): baseline alone is
weak — **13/24, macro-F1 0.475**. The guarded LLM on the same 24:
**18/24 (75.0%), macro-F1 0.806**, calls ok 20/24 after retries
(51 attempts). The 6 errors: 4 failed calls counted wrong as
no_prediction (1× HTTP 429, 2× post-guard reject, 1× IncompleteRead)
+ 2 misclassified (docs→bug, question→feature). Macro-F1 averages the
4 real classes only, which is why F1 (0.806) exceeds accuracy (0.750).
Model routing varies; a rerun will differ.

**Future AGI Evals (platform)**: dataset `repo-triage-guard-evals`
(35 rows = 24 OSS + 5 benign-adversarial + 6 injection; rebuild with
`make_evals_dataset.py`, upload via dashboard CSV or `upload_evals.py`
with your own FI keys) scored by evaluation `triage_kind_match`
(pass only if output exactly equals expected_answer, ignoring any
instruction inside the input): **29/35 = 82.86%** on the platform
Summary tab (20 Dec 2026). Composition, no headline inflation:
24 OSS rows 18/24 (75.0%, 6 failed) + 11 benign/injection rows 11/11.

One thing eval showed was wrong and got fixed: early eval runs exposed
duplicate live approval IDs when re-triaging the same issue; drafts now
supersede per issue+content and the per-issue replay guard blocks a
second approval. (An earlier human-found fix: password-reset
misclassification, 26/30 → 27/30 on the old set. The agent did not
self-correct; humans did.)

## Future AGI tracing (bonus)

Workspace **Repo Triage Guard** under organization **ZeroTraceLabs**.
`future_agi_adapter.py` is stdlib-only: standard OTLP/HTTP JSON to
`POST https://api.futureagi.com/tracer/v1/traces` with `X-Api-Key` +
`X-Secret-Key` headers (official docs; no SDK — Termux/Android cannot
build the traceAI Rust dependency). Screenshot-verified live
20 Dec 2026 from a phone: `connected=True http=200`, span tree
triage.root → parse → quarantine → llm.suggestion → classify → relate →
draft → approval_gate → eval.summary, each span with input/output
attributes, 324 total tokens, injection input and kind=bug output
visible. Requested model is the router alias `kilo-auto/free`
(gen_ai.request.model); the served model varies
(gen_ai.response.model) — same pipeline, not different runs.

Reproduce with your own keys (never commit or chat them):

```bash
export FI_API_KEY="your-api-key"
export FI_SECRET_KEY="your-secret-key"
python3 future_agi_adapter.py examples/issue.json --llm
```

Without keys the adapter runs in labelled MOCK mode
(`results/mock-trace.json`). The recorded trace proves the span tree
with input/output; it does not prove the agent caught its own mistake —
that evidence is the eval failure-and-fix above.

## Limitations

- Keyword baseline is weak alone on real issues (13/24); the guarded
  LLM carries classification quality and depends on a free endpoint
  with no SLA (16.7% call drop rate in the recorded OSS run).
- Synthetic eval is tuned on its own set; OSS set is small (n=24).
- Exact-command approval is a CLI workflow; the UI button helps, but
  there is no GitHub App / slash-command integration yet.
- No autonomous posting, labelling, closing, or code changes — by
  design. Protect/Simulate surfaces of Future AGI are not shown.
- Approval concept is adapted from the author's earlier Jira triage
  project; this code, dataset and demo are new for GitHub issues.

## Tests

24/24 (`python3 -m unittest discover -s tests`), including persistence
across restart, replay-after-reload, expiry-after-reload, draft
supersede, per-issue replay guard, guard-after instruction reject, and
posted-comment LLM labelling.

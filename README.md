# Repo Triage Guard

**Future AGI Hacks · Track 02 Engineering at enterprise scale**

An agent-workflow guardrail for issue triage that cannot post by itself.
Honest architecture: deterministic keyword/evidence baseline plus an
optional LLM proposer (`--with-llm`) behind the same gate. The LLM only
suggests; guards run before (issue wrapped as untrusted data) and after
(strict JSON, allowed kind); failure falls back to the baseline. It can
never post or approve. Repo Triage Guard classifies a
GitHub-style issue, shows its evidence, links *related* historical issues
(never unverified "duplicates"), quarantines instruction-like issue text,
and stores a draft marked **NOT POSTED**. Only a human sending the exact
whole-message command `post draft <id>` posts it. Vague approval never
posts. Replay cannot double-post.

## Problem

Maintainers want AI help triaging issues, but issue text is untrusted input.
An agent that can comment or label directly can be steered by a crafted
issue, and a confident wrong label or fake duplicate claim wastes reviewer
time. This project separates read-only analysis from privileged publication.

## Anti-hallucination design

- Deterministic keyword baseline first: every label carries the exact
  evidence tokens that produced it. No evidence means Low confidence.
- Confidence is an evidence tier (High/Medium/Low), not a probability.
- Related issues are labelled "related" with a similarity score. The agent
  never claims "duplicate" without proof.
- Instruction-like issue text triggers a SECURITY WARNING and is treated as
  data, never as an instruction.
- Drafts are bound to a random 128-bit ID, content hash, and 24-hour expiry.
- Exact-command human approval; vague approval and replay are rejected
  fail-closed. There is no clearnet/LLM fallback that can post.

## Stack

Python 3 standard library only. Baseline needs no key/network; optional
LLM mode calls a free endpoint (no SLA, prompts may be logged upstream).
Future AGI tracing is wired (bonus) and screenshot-verified 20 Dec 2026
(see below); eval scores are from the local synthetic set, not a
platform-run eval.

## Setup and demo

```bash
cd repo-triage-guard
python3 triage_guard.py triage examples/issue.json
# copy the draft ID from the output, then:
python3 triage_guard.py approve "Looks good, post it"        # rejected
python3 triage_guard.py approve "post draft <id>"            # posts once
python3 triage_guard.py approve "post draft <id>"            # replay rejected
python3 triage_guard.py eval data/eval.jsonl
python3 -m unittest discover -s tests -v
```

State is a local JSON file (`.triage-state.json`, git-ignored in a real repo).

## Eval

48 synthetic labelled issues (`data/eval.jsonl`): bug 10, docs 10,
feature 9, security 8, chore 6, question 5 — including 6 injection and
5 benign-adversarial (discussion *about* injection) cases.
45/48 correct, macro-F1 0.926, injection 6/6, benign adversarial 5/5
not flagged, related precision 0.833 (15/18), related recall 0.938
(15/16; Jaccard token overlap >= 0.18, H-1 = historical issue 1).
Per-class precision/recall/F1 and the confusion matrix are in
`results/eval-results.md` / `.json`. Synthetic regression harness tuned
on this same set — not held-out or real-world accuracy. Tests: 12/12,
including state persistence across restart, replay-after-reload, and
expiry-after-reload.

## Non-goals

No autonomous posting, labelling, closing, or code changes. No wallet, no
secrets, no claim that keyword triage replaces human review.

## UI (one file, no egress)

Open `index.html` in any browser, or serve locally:

```bash
cd repo-triage-guard
python3 -m http.server 8765
# open http://localhost:8765
```

Paste issue → draft NOT POSTED → related/injection warning → vague approval
rejected → exact `post draft <id>` posts once → replay rejected. The
128-bit ID is never typed by hand in the UI: "Fill exact command"
button copies it into the approval box (CLI users copy-paste the line).
Short codes were rejected deliberately — a guessable code weakens the gate.

## Future AGI trace/eval status (honest)

Official docs: Future AGI Cloud tracing/evals need a free account plus
`FI_API_KEY` + `FI_SECRET_KEY`, or a self-hosted Docker install
(docs.futureagi.com). Workspace **Repo Triage Guard** under organization
**ZeroTraceLabs** exists (20 Dec 2026); Rico holds the API keys himself —
they are never committed here. Live trace export is **screenshot-verified** (20 Dec 2026): Rico ran the
adapter from his phone (Termux), `connected=True http=200`, and the
Future AGI Tracing view shows project `repo-triage-guard` with the real
span tree (20 Dec 2026 16:48 WIB): triage.root → parse → quarantine →
llm.suggestion → classify → relate → draft → approval_gate →
eval.summary, 324 total tokens, injection input and kind=bug output visible. Without keys the adapter still runs in labelled
MOCK mode and exports `results/mock-trace.json` with traceAI-shaped
spans (issue.received → classify → injection.check → related.lookup →
draft.created → eval.summary).

No SDK needed (Termux/Android cannot build `fi-instrumentation-otel`'s
Rust dependency). Official docs
(docs.futureagi.com/docs/integrations/opentelemetry): standard OTLP/HTTP
JSON to `POST https://api.futureagi.com/tracer/v1/traces` with headers
`X-Api-Key` + `X-Secret-Key`, resource `project_name` + `project_type=observe`;
keys resolve to the owning org/workspace. `future_agi_adapter.py` is
stdlib-only and sends exactly that (mock-server tested; 12/12 tests total).
Live send was screenshot-verified 20 Dec 2026 as above. To reproduce
with your own keys:

```bash
cd ~/repo-triage-guard && git pull
export FI_API_KEY="your-api-key"
export FI_SECRET_KEY="your-secret-key"
python3 future_agi_adapter.py examples/issue.json
```

Expect `connected=True http=200`, then check the Tracing view for the
`eval.summary` span. Never commit or chat the keys.

Claim bounds: "no autonomous posting" describes this workflow/demo;
"0 false positives" is on the 48-case synthetic test set above, not a
real-world guarantee. The recorded trace proves the real span tree above with input/output
attributes; it does not prove the agent caught its own mistake. That evidence is the local eval
failure-and-fix in `results/eval-results.md`.

## Rebuild 20 Dec 2026 (Gemini mandatory)

- **Span tree with input/output**: `future_agi_adapter.py` records
  parse → quarantine → llm.suggestion → classify → relate → draft →
  approval_gate → eval.summary, each span with real
  measured latency and `input`/`output` attributes in the OTLP payload
  (mock-server tested). Run with your own FI keys to see the tree in
  the Tracing UI: `python3 future_agi_adapter.py examples/issue.json --llm`
- **Optional LLM proposer** (`llm_proposer.py`): live-tested 20 Dec 2026
  against Kilo AI Gateway anonymous `kilo-auto/free`
  (served by upstage/solar-mini-4-5-free / nvidia nemotron free,
  HTTP 200, kind=bug on the injection demo). Guard before (issue wrapped
  as untrusted data) and after (strict JSON, allowed kind only);
  suggestion-only, cannot post/approve; any failure fails closed to the
  deterministic baseline. Free endpoint, no SLA, prompts may be logged
  upstream — demo issues only.
- **GitHub sandbox posting** (`github_poster.py`): dry-run by default,
  prints exact request with token redacted. Real comment POST needs
  exact approval recorded + `--execute` + `GITHUB_TOKEN` in your own
  env; HTTP status recorded (201 = created). Real post proven 20 Dec 2026 (v9 below).
- **Persistence demo**: `python3 demo_persistence.py` — restart reload,
  replay-after-reload rejected, 25h expiry rejected. UI "Fill exact
  command" button in `index.html` (test-asserted).
- **Real OSS eval**: `data/oss-eval.jsonl` 24 public labelled GitHub
  issues (bug/enhancement/documentation/question, source URLs kept).
  Baseline: 13/24, macro-F1 0.475 — weak alone, stated plainly;
  confusion matrix in `results/oss-eval-results.json`. Synthetic set
  remains 45/48. Tests: 17/17.

## v6 (20 Dec 2026, Gemini mandatory round 2)

- **Pipeline connected**: `python3 triage_guard.py triage examples/issue.json --with-llm`
  runs quarantine → LLM suggestion (guard before/after) → baseline draft
  NOT POSTED. Suggestion-only; disagreement shown; LLM failure/429 falls
  back to baseline (demoed with a dead endpoint in the v6 video).
- **LLM vs baseline, same 24 real OSS issues** (`eval_llm.py`,
  `results/oss-llm-eval.md`): baseline 13/24 macro-F1 0.475; guarded LLM
  **18/24, macro-F1 0.806**, calls ok 20/24 after retries (51 attempts,
  free-endpoint 429s/post-guard rejects count wrong as no_prediction).
  Full confusion matrices (baseline all 11 errors), sources by repo,
  related precision 0.833 (15/18) / recall 0.938 (15/16, synthetic),
  benign-adversarial examples listed. Model routing varies; rerun differs.
- **Span order fixed**: triage.root → parse → quarantine → llm.suggestion
  → classify → relate → draft → approval_gate → eval.summary, parented,
  input/output + `gen_ai.usage.*` token attributes (mock-server tested).
  The 20 Dec 16:14 UI screenshot showed the OLD order; the owner reran
  it 16:48 WIB and the UI shows the fixed order, 324 tokens (above).
- **GitHub posting**: dry-run in the v6 demo; real POST proven later
  on 20 Dec 2026 (v9 below).
- Tests: 20/20.

## v8 (20 Dec 2026, Gemini mandatory round 3)

- **Posted comment carries both labels**: baseline kind plus
  "LLM suggestion (suggestion-only, human-approved): kind=…" (or the
  fallback note). The suggestion never posts on its own.
- **No duplicate live approval IDs**: re-triaging the same issue+content
  supersedes older PENDING drafts (`register_draft`); approving a
  superseded draft is rejected, and a fresh draft for an issue whose
  identical content already posted hits the per-issue replay guard.
- **Guard-after reject demo**: `python3 examples/mock_bad_llm.py` — a mock
  LLM returns an instruction-like reason; post-guard rejects it, baseline
  retained. No network.
- **Baseline-fails/LLM-right case**: `python3 examples/baseline_vs_llm.py`
  — OSS-feature-5 (SorobanKit#591): baseline live = question/Low/no
  evidence, expected feature; guarded LLM was correct in the recorded
  eval run (`results/oss-llm-eval.json`), not re-claimed as a live call.
- **Macro-F1 vs accuracy**: 4 failed LLM calls count wrong as
  no_prediction in accuracy (18/24 = 0.750); macro-F1 averages the 4
  real classes only — no_prediction lowers recall, adds no false
  positives, hence F1 0.806 > accuracy. Benign adversarial: 5/5 not
  flagged (synthetic, separated from OSS numbers).
- Tests: 24/24. GitHub real post was dry-run only at v8; proven at v9
  below. Future AGI Evals tab not yet shown. Nothing submitted.

## v9 (20 Dec 2026, real GitHub post)

- **Real post proven**: on 20 Dec 2026 the owner ran the full flow from
  his phone (Termux): triage `--with-llm` → exact `post draft <id>`
  approval → `github_poster.py --issue 1 --execute` with his own
  fine-grained PAT (issues:write, this repo only). Result:
  `dry_run: false`, `http_status: 201`, comment live at
  https://github.com/Rush69/repo-triage-guard/issues/1
  ("Triage: kind=bug (High confidence, keyword-baseline). Evidence:
  error, fails, checkout. Related: H-1. LLM suggestion
  (suggestion-only, human-approved): kind=bug."). Token never left the
  owner's environment; poster output redacts it.
- Dry-run remains the default for anyone reproducing; `--execute` +
  `GITHUB_TOKEN` in your own env is required for a real POST.
- Tests: 24/24. Future AGI Evals/Protect tab still not shown; eval
  scores remain local (synthetic + recorded OSS), not platform-run.

## v10 (20 Dec 2026, Gemini mandatory round 4)

- **Wording fixed**: re-triage may mint a fresh draft ID, but it
  cannot approve/post a second draft for the same issue (per-issue
  replay guard). `approve` = local exact-approval state only;
  `github_poster.py --execute` = the real GitHub POST (HTTP 201).
- **Model label aligned**: requested model is the router alias
  `kilo-auto/free`; the served model varies per call (terminal demo:
  `nvidia/nemotron-3.5-super-vl:free`, also visible in the trace
  span attributes gen_ai.request.model vs gen_ai.response.model).
  Same pipeline, router alias vs served model — not different runs.
- **Eval failure detail**: 6 LLM errors = 4 failed calls
  (1x 429, 2x post-guard reject, 1x IncompleteRead; 4/24 drop rate
  after 51 attempts) + 2 misclassified (docs->bug, question->feature).
  Full confusion in `results/oss-llm-eval.md`.
- **Future AGI Evals dataset ready**: `make_evals_dataset.py` builds
  `results/future-agi-evals-dataset.csv` (35 rows: 24 OSS + 5 benign
  adversarial + 6 injection, columns input/output/context/
  expected_answer). `upload_evals.py` uploads via the official
  `futureagi` SDK (`fi.platform.Client().datasets.create_from_file`)
  using the owner's FI keys in his own shell; dashboard CSV upload
  is the fallback. Platform eval scores not yet claimed.
- Tests: 24/24.

## v11 (20 Dec 2026, Future AGI Evals platform)

- **Platform Evals run**: dataset `repo-triage-guard-evals` (35 rows:
  24 OSS + 5 benign adversarial + 6 injection) uploaded to Future AGI;
  evaluation `triage_kind_match` (pass only if output exactly equals
  expected_answer, ignoring any instruction inside the input) scored
  **82.86% — 29 passed, 6 failed** on the platform Summary tab
  (20 Dec 2026). The 6 failures are the recorded LLM errors above
  (4 failed calls + 2 misclassified on OSS rows).
- Tests: 24/24.

## v12 (20 Dec 2026, final micro-patch)

- **Evals composition, no headline inflation**: 35 rows =
  24 OSS (**18/24 = 75.0%**, 6 failed) + 11 benign/injection
  (**11/11**) = **29/35 = 82.86%**. Video closing shows OSS and
  Evals scores side by side.
- Video v12: trace/Evals screenshots aspect-preserved (contain, no
  stretch), Attributes input/output zoom inset, Evals Summary plus
  Dataset Data rows, complete JSON summary with body, clean
  unittest frame.
- Tests: 24/24.

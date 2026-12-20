# Repo Triage Guard

**Future AGI Hacks · Track 02 Engineering at enterprise scale**

AI issue triage that cannot post by itself. Repo Triage Guard classifies a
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

Python 3 standard library only. No API key, no network, no dependencies.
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

30 synthetic labelled issues (`data/eval.jsonl`): bug/feature/docs/security/
question/chore, including injection, ambiguous, and related cases.
See `results/eval-results.md` for measured scores and the failure we fixed.
Synthetic regression harness, not a real-world accuracy claim.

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
Trace/Eval section at the bottom is screenshot-ready for the bonus.

## Future AGI trace/eval status (honest)

Official docs: Future AGI Cloud tracing/evals need a free account plus
`FI_API_KEY` + `FI_SECRET_KEY`, or a self-hosted Docker install
(docs.futureagi.com). Workspace **Repo Triage Guard** under organization
**ZeroTraceLabs** exists (20 Dec 2026); Rico holds the API keys himself —
they are never committed here. Live trace export is **screenshot-verified** (20 Dec 2026): Rico ran the
adapter from his phone (Termux), `connected=True http=200`, and the
Future AGI Tracing view shows project `repo-triage-guard` with the
`eval.summary` span. Without keys the adapter still runs in labelled
MOCK mode and exports `results/mock-trace.json` with traceAI-shaped
spans (issue.received → classify → injection.check → related.lookup →
draft.created → eval.summary).

No SDK needed (Termux/Android cannot build `fi-instrumentation-otel`'s
Rust dependency). Official docs
(docs.futureagi.com/docs/integrations/opentelemetry): standard OTLP/HTTP
JSON to `POST https://api.futureagi.com/tracer/v1/traces` with headers
`X-Api-Key` + `X-Secret-Key`, resource `project_name` + `project_type=observe`;
keys resolve to the owning org/workspace. `future_agi_adapter.py` is
stdlib-only and sends exactly that (mock-server tested, 7/7 tests).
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
"0 false positives" is on the 30-case synthetic test set above, not a
real-world guarantee. The trace snapshot only proves ingestion succeeded
and `eval.summary` was recorded — it shows no run detail, so it does not
prove the agent caught its own mistake. That evidence is the local eval
failure-and-fix in `results/eval-results.md`.

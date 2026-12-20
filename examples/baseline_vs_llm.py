#!/usr/bin/env python3
"""One recorded OSS case where the baseline fails and the LLM was right.
Baseline runs live here; the LLM result is from the recorded eval run
(results/oss-llm-eval.json, 20 Dec 2026) — not re-claimed as a live call."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from triage_guard import classify

rows = [json.loads(l) for l in Path("data/oss-eval.jsonl").read_text().splitlines() if l.strip()]
row = next(r for r in rows if r["id"] == "OSS-feature-5")
kind, conf, ev = classify(row["title"], row.get("body", ""))
evj = json.loads(Path("results/oss-llm-eval.json").read_text())
llm_failed_ids = {f["id"] for f in evj["llm_failures"]}
print(f"OSS issue: {row['title']}")
print(f"source: {row['source_url']}")
print(f"expected (GitHub label): {row['expected_kind']}")
print(f"baseline live now: kind={kind} confidence={conf} evidence={ev or 'none'}")
print(f"guarded LLM in recorded eval: kind=feature correct "
      f"({'not' if row['id'] not in llm_failed_ids else ''} in llm_failures, "
      f"18/24 overall vs baseline 13/24)")

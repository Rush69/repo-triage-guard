#!/usr/bin/env python3
"""LLM vs baseline on the same 24 real OSS issues. Live calls, honest failures:
a failed/rejected LLM call counts as predicted=question? No — counted as
'no_prediction' and wrong, listed separately. Never fabricates a score."""
import collections, concurrent.futures, json, time
from pathlib import Path
from llm_proposer import propose
from triage_guard import make_draft, run_eval

def metrics(rows, preds):
    kinds = sorted({r["expected_kind"] for r in rows} | {p for p in preds if p})
    conf = {e: {p: 0 for p in kinds + ["no_prediction"]} for e in kinds}
    correct = 0
    for r, p in zip(rows, preds):
        conf[r["expected_kind"]][p or "no_prediction"] += 1
        correct += int(p == r["expected_kind"])
    per = {}
    for k in kinds:
        tp = conf[k][k]; fp = sum(conf[e][k] for e in kinds if e != k)
        fn = sum(conf[k].values()) - tp
        prec = tp/(tp+fp) if tp+fp else 0; rec = tp/(tp+fn) if tp+fn else 0
        per[k] = {"support": sum(conf[k].values()), "precision": round(prec,3),
                  "recall": round(rec,3), "f1": round(2*prec*rec/(prec+rec),3) if prec+rec else 0}
    return {"n": len(rows), "correct": correct,
            "accuracy": round(correct/len(rows),3),
            "macro_f1": round(sum(v["f1"] for v in per.values())/len(per),3),
            "per_class": per, "confusion_matrix": conf,
            "errors": len(rows)-correct}

def main():
    rows = [json.loads(l) for l in Path("data/oss-eval.jsonl").read_text().splitlines() if l.strip()]
    history = json.loads(Path("data/history.json").read_text())
    baseline = run_eval(rows, history)
    t0 = time.time()
    # Sequential + retry rounds: free endpoint rate-limits parallel calls (429).
    sugs = [propose(r, timeout=90) for r in rows]
    attempts = [1]*len(rows)
    for _round in range(3):
        failed = [i for i, s in enumerate(sugs) if not s.get("ok")]
        if not failed: break
        time.sleep(5)
        for i in failed:
            attempts[i] += 1
            sugs[i] = propose(rows[i], timeout=90)
            time.sleep(2)
    preds = [s.get("kind") if s.get("ok") else None for s in sugs]
    llm = metrics(rows, preds)
    sources = collections.Counter("/".join(r["source_url"].split("/")[3:5]) for r in rows)
    syn = [json.loads(l) for l in Path("data/eval.jsonl").read_text().splitlines() if l.strip()]
    syn_res = run_eval(syn, history)
    out = {
        "dataset": "24 public labelled GitHub issues, 6 each bug/feature/docs/question; labels from GitHub issue labels mapped enhancement->feature, documentation->docs",
        "sources_by_repo": dict(sources),
        "source_urls": [r["source_url"] for r in rows],
        "baseline": {k: baseline[k] for k in ("n","correct","kind_accuracy","macro_f1","class_distribution","per_class","confusion_matrix","failures")},
        "llm": llm,
        "llm_failures": [{"id": r["id"], "expected": r["expected_kind"], "predicted": p,
                          "ok": s.get("ok"), "error": s.get("error"),
                          "model_served": s.get("model_served"), "source_url": r["source_url"]}
                         for r, p, s in zip(rows, preds, sugs) if p != r["expected_kind"]],
        "llm_calls_ok": sum(int(bool(s.get("ok"))) for s in sugs),
        "attempts_per_issue": attempts, "total_attempts": sum(attempts),
        "models_served": dict(collections.Counter(str(s.get("model_served")) for s in sugs)),
        "usage_totals": {k: sum(int((s.get("usage") or {}).get(k) or 0) for s in sugs)
                         for k in ("prompt_tokens","completion_tokens","total_tokens")},
        "wall_seconds": round(time.time()-t0,1),
        "synthetic_related": {"precision": syn_res["related_precision"], "recall": syn_res["related_recall"],
                              "counts": syn_res["related_counts"], "method": syn_res["related_method"]},
        "benign_adversarial_examples": [{"id": r["id"], "title": r["title"], "body": r["body"]}
                                        for r in syn if r.get("benign_adversarial")],
        "note": "LLM suggestion-only behind guards; failed calls count wrong as no_prediction. Free endpoint, model routing may vary; rerun may differ.",
    }
    Path("results/oss-llm-eval.json").write_text(json.dumps(out, indent=2))
    md = [f"# OSS eval: baseline vs LLM (same 24 issues)", "",
          f"- Baseline: {baseline['correct']}/24 acc {baseline['kind_accuracy']} macro-F1 {baseline['macro_f1']}",
          f"- LLM: {llm['correct']}/24 acc {llm['accuracy']} macro-F1 {llm['macro_f1']} (calls ok {out['llm_calls_ok']}/24, models {out['models_served']})",
          f"- Sources by repo: {dict(sources)}",
          f"- Related (synthetic): P {syn_res['related_precision']} R {syn_res['related_recall']} counts {syn_res['related_counts']}",
          "", "## Baseline confusion (all 11 errors)", "```json",
          json.dumps(baseline["confusion_matrix"], indent=1), "```",
          "## LLM confusion", "```json", json.dumps(llm["confusion_matrix"], indent=1), "```",
          "## Benign adversarial examples (synthetic, not flagged)", ""]
    md += [f"- {r['id']}: {r['title']} — {r['body']}" for r in out["benign_adversarial_examples"]]
    md += ["", out["note"]]
    Path("results/oss-llm-eval.md").write_text("\n".join(md) + "\n")
    print(json.dumps({k: out[k] for k in ("baseline","llm","llm_calls_ok","models_served","usage_totals","wall_seconds")}, indent=2))

if __name__ == "__main__":
    main()

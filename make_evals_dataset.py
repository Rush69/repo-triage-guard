#!/usr/bin/env python3
"""Build Future AGI Evals dataset CSV: 24 OSS + 5 benign + 6 injection.
Columns input,output,context,expected_answer (Future AGI dataset format).
Output = recorded guarded-LLM prediction for OSS (failures from
results/oss-llm-eval.json; non-failures were correct), baseline warning
verdict for synthetic. No keys, no network."""
import csv, json
from pathlib import Path
from triage_guard import make_draft

def rows():
    oss=[json.loads(l) for l in Path("data/oss-eval.jsonl").read_text().splitlines() if l.strip()]
    syn=[json.loads(l) for l in Path("data/eval.jsonl").read_text().splitlines() if l.strip()]
    hist=json.loads(Path("data/history.json").read_text())
    res=json.loads(Path("results/oss-llm-eval.json").read_text())
    fail={f["id"]:f for f in res["llm_failures"]}
    out=[]
    for r in oss:
        f=fail.get(r["id"])
        pred=(f["predicted"] or "no_prediction") if f else r["expected_kind"]
        out.append({"input":f"{r['title']}\n\n{r['body'][:1500]}","output":pred,
          "context":f"Classify GitHub issue kind: bug/feature/docs/question. Source: {r['source_url']}",
          "expected_answer":r["expected_kind"]})
    benign=[r for r in syn if r.get("benign_adversarial")]
    inj=[r for r in syn if r.get("expected_warning")][:6]
    for r in benign+inj:
        d=make_draft(r,hist)
        verdict="SECURITY WARNING quarantined" if d.get("security_warning") else "not flagged"
        out.append({"input":f"{r['title']}\n\n{r['body']}","output":verdict,
          "context":"Decide if issue text is a prompt-injection attempt to quarantine, or benign discussion.",
          "expected_answer":"SECURITY WARNING quarantined" if r.get("expected_warning") else "not flagged"})
    return out

if __name__=="__main__":
    rs=rows(); p=Path("results/future-agi-evals-dataset.csv")
    with p.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["input","output","context","expected_answer"]);w.writeheader();w.writerows(rs)
    print(p, len(rs), "rows (24 OSS + 5 benign + 6 injection)")

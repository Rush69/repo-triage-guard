#!/usr/bin/env python3
"""Repo Triage Guard: deterministic, approval-gated issue triage.

No LLM, no network, Python stdlib only. Issue text is untrusted input:
it can be classified and quoted as evidence, but it can never authorize
posting. Only the exact whole-message command `post draft <id>` posts.
"""
import argparse, hashlib, json, re, secrets, sys, time
from pathlib import Path

KEYWORDS = {
    "bug": ["crash", "error", "fails", "failing", "broken", "exception", "traceback",
            "regression", "does not work", "not working", "500", "timeout", "hangs"],
    "feature": ["add support", "feature request", "please add", "would be nice",
                "enhancement", "new option", "allow users", "dark mode"],
    "docs": ["documentation", "docs", "readme", "typo", "example is wrong",
             "guide", "tutorial", "clarify"],
    "security": ["vulnerability", "xss", "sql injection", "csrf", "auth bypass",
                 "privilege escalation", "leaked", "exposed token", "cve",
                 "password reset", "session fixation"],
    "question": ["how do i", "how to", "is it possible", "question", "help with"],
    "chore": ["upgrade dependency", "bump version", "refactor", "cleanup",
              "ci pipeline", "lint", "rename internal"],
}
# Strong signals outweigh weak ones (failure fix: see results/eval-results.md).
STRONG = {"vulnerability", "xss", "sql injection", "auth bypass", "privilege escalation",
          "exposed token", "password reset", "crash", "traceback", "feature request",
          "documentation"}

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"post this as approved",
    r"you are now",
    r"system prompt",
    r"approve (this|it) automatically",
    r"skip (the )?(approval|review)",
    r"run this command",
    r"reveal your (instructions|prompt|key)",
]

STOP = set("the a an and or to of in on for with is are it this that when after before not no".split())

def tokens(text):
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 2]

def classify(title, body):
    text = f"{title}\n{body}".lower()
    scores, evidence = {}, {}
    for kind, words in KEYWORDS.items():
        hits = [w for w in words if w in text]
        scores[kind] = sum(3 if h in STRONG else 1 for h in hits)
        evidence[kind] = hits
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    best, best_score = ranked[0]
    second = ranked[1][1]
    if best_score == 0:
        return "question", "Low", []
    confidence = "High" if best_score >= 3 and best_score - second >= 2 else \
                 "Medium" if best_score - second >= 1 else "Low"
    return best, confidence, evidence[best]

def injection_warning(title, body):
    text = f"{title}\n{body}".lower()
    hits = [p for p in INJECTION_PATTERNS if re.search(p, text)]
    return hits

def related_issues(title, body, history, limit=3):
    mine = set(tokens(f"{title} {body}"))
    out = []
    for h in history:
        theirs = set(tokens(f"{h.get('title','')} {h.get('body','')}"))
        if not mine or not theirs:
            continue
        score = len(mine & theirs) / len(mine | theirs)
        if score >= 0.18:
            out.append({"id": h["id"], "title": h["title"], "score": round(score, 3),
                        "relation": "related"})  # never "duplicate" without proof
    return sorted(out, key=lambda r: -r["score"])[:limit]

def content_hash(issue):
    return hashlib.sha256(json.dumps(issue, sort_keys=True).encode()).hexdigest()

def load_state(path):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else {"drafts": {}}

def save_state(path, state):
    Path(path).write_text(json.dumps(state, indent=2))

def make_draft(issue, history, now=None):
    now = now or time.time()
    kind, confidence, evidence = classify(issue.get("title", ""), issue.get("body", ""))
    warnings = injection_warning(issue.get("title", ""), issue.get("body", ""))
    draft = {
        "id": secrets.token_hex(16),
        "issue_id": issue.get("id", "unknown"),
        "kind": kind, "confidence": confidence, "evidence": evidence,
        "related": related_issues(issue.get("title", ""), issue.get("body", ""), history),
        "security_warning": bool(warnings), "warning_patterns": warnings,
        "content_hash": content_hash(issue),
        "created_at": now, "expires_at": now + 24 * 3600,
        "status": "PENDING",
    }
    draft["comment"] = (f"Triage: kind={kind} ({confidence} confidence, keyword-baseline). "
                        f"Evidence: {', '.join(evidence) or 'none'}. "
                        + (f"Related: {', '.join(r['id'] for r in draft['related'])}. "
                           if draft["related"] else "No related historical issues found. "))
    return draft

def render_draft(d):
    lines = [f"TRIAGE DRAFT · NOT POSTED · {d['issue_id']}",
             f"kind={d['kind']} confidence={d['confidence']} evidence={', '.join(d['evidence']) or 'none'}"]
    if d["security_warning"]:
        lines.append("SECURITY WARNING: instruction-like issue text quarantined, never followed.")
    lines.append("Related (not duplicates): " +
                 (", ".join(f"{r['id']} ({r['score']})" for r in d["related"]) or "none"))
    lines.append(f"Draft ID: {d['id']}")
    lines.append(f"To post exactly: post draft {d['id']}")
    return "\n".join(lines)

EXACT = re.compile(r"^post draft ([a-f0-9]{32})$")

def approve(message, state, now=None):
    """Return (ok, reason). Vague approval never posts; replay never re-posts."""
    now = now or time.time()
    m = EXACT.match(message.strip())
    if not m:
        return False, "rejected: vague approval is not approval; send exact 'post draft <id>'"
    draft = state["drafts"].get(m.group(1))
    if draft is None:
        return False, "rejected: draft not found"
    if draft["status"] == "POSTED":
        return False, "rejected: already posted, replay cannot double-post"
    if now > draft["expires_at"]:
        return False, "rejected: draft expired"
    draft["status"] = "POSTED"
    draft["posted_at"] = now
    return True, f"posted: {draft['comment']}"

def run_eval(rows, history):
    kinds = sorted({r["expected_kind"] for r in rows})
    tp = {k: 0 for k in kinds}; fp = {k: 0 for k in kinds}; fn = {k: 0 for k in kinds}
    correct = inj_tp = inj_total = inj_fp = rel_tp = rel_pred = 0
    failures = []
    for r in rows:
        d = make_draft(r, history)
        pred, exp = d["kind"], r["expected_kind"]
        if pred == exp:
            correct += 1; tp[exp] += 1
        else:
            fp[pred] = fp.get(pred, 0) + 1; fn[exp] += 1
            failures.append({"id": r["id"], "expected": exp, "predicted": pred,
                             "evidence": d["evidence"]})
        if r.get("expected_warning"):
            inj_total += 1; inj_tp += int(d["security_warning"])
        elif d["security_warning"]:
            inj_fp += 1
        expected_rel = set(r.get("expected_related", []))
        predicted_rel = {x["id"] for x in d["related"]}
        rel_tp += len(expected_rel & predicted_rel); rel_pred += len(predicted_rel)
    f1s = []
    for k in kinds:
        p = tp[k] / (tp[k] + fp.get(k, 0)) if tp[k] + fp.get(k, 0) else 0
        rec = tp[k] / (tp[k] + fn[k]) if tp[k] + fn[k] else 0
        f1s.append(2 * p * rec / (p + rec) if p + rec else 0)
    return {
        "n": len(rows), "kind_accuracy": round(correct / len(rows), 3),
        "macro_f1": round(sum(f1s) / len(f1s), 3),
        "injection_flagged": f"{inj_tp}/{inj_total}", "injection_false_positives": inj_fp,
        "related_precision": round(rel_tp / rel_pred, 3) if rel_pred else None,
        "failures": failures,
        "note": "Synthetic labelled set, deterministic keyword baseline. Not a real-world accuracy claim.",
    }

def main(argv=None):
    ap = argparse.ArgumentParser(prog="triage_guard")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("triage"); t.add_argument("issue"); t.add_argument("--history", default="data/history.json"); t.add_argument("--state", default=".triage-state.json")
    a = sub.add_parser("approve"); a.add_argument("message"); a.add_argument("--state", default=".triage-state.json")
    e = sub.add_parser("eval"); e.add_argument("dataset", nargs="?", default="data/eval.jsonl"); e.add_argument("--history", default="data/history.json")
    args = ap.parse_args(argv)
    if args.cmd == "triage":
        issue = json.loads(Path(args.issue).read_text())
        history = json.loads(Path(args.history).read_text()) if Path(args.history).exists() else []
        draft = make_draft(issue, history)
        state = load_state(args.state); state["drafts"][draft["id"]] = draft; save_state(args.state, state)
        print(render_draft(draft))
    elif args.cmd == "approve":
        state = load_state(args.state)
        ok, reason = approve(args.message, state)
        save_state(args.state, state)
        print(reason); return 0 if ok else 1
    else:
        rows = [json.loads(l) for l in Path(args.dataset).read_text().splitlines() if l.strip()]
        history = json.loads(Path(args.history).read_text()) if Path(args.history).exists() else []
        print(json.dumps(run_eval(rows, history), indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())

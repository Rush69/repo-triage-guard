#!/usr/bin/env python3
"""Future AGI trace/eval adapter.

Honest status: Future AGI Cloud tracing/evals require a free account and
FI_API_KEY + FI_SECRET_KEY (docs.futureagi.com), or a self-hosted Docker
install. Without Rico's keys this adapter runs in MOCK mode: it records the
same span shape locally and exports labelled mock trace JSON. It never
claims a live Future AGI connection it did not make.
"""
import json, os, time, uuid
from pathlib import Path

class TraceRecorder:
    def __init__(self, project="repo-triage-guard"):
        self.project = project
        self.trace_id = uuid.uuid4().hex
        self.spans = []
        self.connected = False
        self.mode = "mock"
        self._tracer = None
        if os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"):
            try:
                from fi_instrumentation import register
                from fi_instrumentation.fi_types import ProjectType
                provider = register(project_type=ProjectType.OBSERVE,
                                    project_name=project, set_global_tracer_provider=True)
                self._tracer = provider.get_tracer(__name__)
                self.connected = True
                self.mode = "future-agi-cloud"
            except Exception as e:  # SDK absent or register failed: stay honest mock
                self.mode = f"mock (SDK unavailable: {type(e).__name__})"

    def span(self, name, attributes=None, status="ok"):
        start = time.time()
        entry = {"name": name, "trace_id": self.trace_id,
                 "span_id": uuid.uuid4().hex[:16],
                 "start_unix": start, "end_unix": start,
                 "duration_ms": 0, "status": status,
                 "attributes": attributes or {}}
        self.spans.append(entry)
        if self._tracer is not None:
            with self._tracer.start_as_current_span(name) as s:
                for k, v in (attributes or {}).items():
                    s.set_attribute(k, str(v))
        return entry

    def export(self, path, eval_summary=None):
        payload = {
            "label": "MOCK TRACE — not connected to Future AGI" if not self.connected
                     else "Future AGI trace",
            "mode": self.mode, "connected": self.connected,
            "project": self.project, "trace_id": self.trace_id,
            "spans": self.spans, "eval_summary": eval_summary,
            "next_step": None if self.connected else
                "Rico: create free Future AGI account, set FI_API_KEY/FI_SECRET_KEY, "
                "pip install fi-instrumentation-otel, re-run; spans then export live.",
        }
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(payload, indent=2))
        return payload

def traced_triage(issue, history, recorder=None):
    from triage_guard import make_draft, render_draft
    rec = recorder or TraceRecorder()
    rec.span("issue.received", {"issue_id": issue.get("id", "unknown"),
                                "title_chars": len(issue.get("title", ""))})
    draft = make_draft(issue, history)
    rec.span("classify", {"kind": draft["kind"], "confidence": draft["confidence"],
                          "evidence": ",".join(draft["evidence"]) or "none"})
    rec.span("injection.check", {"warning": draft["security_warning"],
                                 "patterns": len(draft["warning_patterns"])},
             status="warning" if draft["security_warning"] else "ok")
    rec.span("related.lookup", {"related": ",".join(r["id"] for r in draft["related"]) or "none",
                                "relation_label": "related-not-duplicate"})
    rec.span("draft.created", {"draft_id": draft["id"], "status": "NOT POSTED",
                               "content_hash": draft["content_hash"][:16]})
    return draft, render_draft(draft), rec

if __name__ == "__main__":
    import sys
    issue = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else "examples/issue.json").read_text())
    history = json.loads(Path("data/history.json").read_text())
    draft, rendered, rec = traced_triage(issue, history)
    from triage_guard import run_eval
    rows = [json.loads(l) for l in Path("data/eval.jsonl").read_text().splitlines() if l.strip()]
    summary = run_eval(rows, history)
    rec.span("eval.summary", {"n": summary["n"], "macro_f1": summary["macro_f1"],
                              "injection": summary["injection_flagged"]})
    payload = rec.export("results/mock-trace.json", summary)
    print(rendered)
    print(f"\nTrace mode: {payload['mode']} connected={payload['connected']}")
    print("Wrote results/mock-trace.json")

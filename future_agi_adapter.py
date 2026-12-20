#!/usr/bin/env python3
"""Future AGI trace adapter — stdlib-only OTLP/HTTP JSON, no SDK needed.

Official docs (docs.futureagi.com/docs/integrations/opentelemetry):
POST https://api.futureagi.com/tracer/v1/traces
Headers X-Api-Key + X-Secret-Key, Content-Type application/json.
Resource attributes project_name (required) + project_type=observe.
Keys resolve to org/workspace. Without keys: labelled MOCK, no network.
"""
import json, os, time, urllib.request, urllib.error, uuid
from pathlib import Path

DEFAULT_ENDPOINT = "https://api.futureagi.com/tracer/v1/traces"

def _attr(v):
    if isinstance(v, bool): return {"boolValue": v}
    if isinstance(v, int): return {"intValue": str(v)}
    if isinstance(v, float): return {"doubleValue": v}
    return {"stringValue": str(v)}

def build_otlp_payload(project, trace_id, spans):
    return {"resourceSpans": [{
        "resource": {"attributes": [
            {"key": "project_name", "value": {"stringValue": project}},
            {"key": "project_type", "value": {"stringValue": "observe"}},
            {"key": "service.name", "value": {"stringValue": project}},
        ]},
        "scopeSpans": [{
            "scope": {"name": "repo-triage-guard", "version": "0.2.0"},
            "spans": [{
                "traceId": trace_id, "spanId": s["span_id"],
                "name": s["name"], "kind": 1,
                "startTimeUnixNano": str(int(s["start_unix"] * 1e9)),
                "endTimeUnixNano": str(int(s["end_unix"] * 1e9)),
                "attributes": [{"key": k, "value": _attr(v)} for k, v in s["attributes"].items()],
                "status": {"code": 2 if s["status"] == "warning" else 1},
            } for s in spans],
        }],
    }]}

def send_otlp(project, trace_id, spans, api_key, secret_key, endpoint=DEFAULT_ENDPOINT, timeout=30):
    body = json.dumps(build_otlp_payload(project, trace_id, spans)).encode()
    req = urllib.request.Request(endpoint, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "X-Api-Key": api_key, "X-Secret-Key": secret_key,
        "X-Project-Name": project,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode(errors="replace")[:500]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:500]

class TraceRecorder:
    def __init__(self, project=None, endpoint=None):
        self.project = project or os.environ.get("FI_PROJECT_NAME", "repo-triage-guard")
        self.endpoint = endpoint or os.environ.get("FI_OTLP_ENDPOINT", DEFAULT_ENDPOINT)
        self.trace_id = uuid.uuid4().hex
        self.spans = []
        self.connected = False
        self.mode = "mock"
        self.http_status = None

    def span(self, name, attributes=None, status="ok"):
        now = time.time()
        entry = {"name": name, "trace_id": self.trace_id,
                 "span_id": uuid.uuid4().hex[:16],
                 "start_unix": now, "end_unix": now,
                 "duration_ms": 0, "status": status,
                 "attributes": attributes or {}}
        self.spans.append(entry)
        return entry

    def flush(self):
        """Send spans if both keys present. Returns (mode, http_status)."""
        api_key = os.environ.get("FI_API_KEY")
        secret_key = os.environ.get("FI_SECRET_KEY")
        if not api_key or not secret_key:
            self.mode = "mock (FI_API_KEY/FI_SECRET_KEY not set)"
            return self.mode, None
        try:
            status, _body = send_otlp(self.project, self.trace_id, self.spans,
                                      api_key, secret_key, self.endpoint)
        except Exception as e:
            self.mode = f"otlp-send-failed ({type(e).__name__})"
            return self.mode, None
        self.http_status = status
        if 200 <= status < 300:
            self.connected = True
            self.mode = "future-agi-otlp-http-json"
        else:
            self.mode = f"otlp-rejected-http-{status}"
        return self.mode, status

    def export(self, path, eval_summary=None):
        payload = {
            "label": "MOCK TRACE — not connected to Future AGI" if not self.connected
                     else "Future AGI trace (OTLP/HTTP JSON, stdlib only)",
            "mode": self.mode, "connected": self.connected,
            "http_status": self.http_status, "endpoint": self.endpoint,
            "project": self.project, "trace_id": self.trace_id,
            "spans": self.spans, "eval_summary": eval_summary,
            "next_step": None if self.connected else
                "Set FI_API_KEY/FI_SECRET_KEY in your own shell (never commit/chat them), "
                "re-run: python3 future_agi_adapter.py examples/issue.json — no pip install needed.",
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
    mode, status = rec.flush()
    out = "results/trace.json" if rec.connected else "results/mock-trace.json"
    payload = rec.export(out, summary)
    print(rendered)
    print(f"\nTrace mode: {mode} connected={rec.connected} http={status}")
    print(f"Trace ID: {rec.trace_id}  Project: {rec.project}")
    print(f"Wrote {out}")
    if not rec.connected and os.environ.get("FI_API_KEY"):
        sys.exit(1)

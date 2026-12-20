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
                **({"parentSpanId": s["parent_span_id"]} if s.get("parent_span_id") else {}),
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

    def span(self, name, attributes=None, status="ok", start=None, end=None,
             input_text=None, output_text=None, parent_span_id=None):
        end = end or time.time(); start = start or end
        attrs = dict(attributes or {})
        if input_text is not None: attrs["input"] = str(input_text)[:2000]
        if output_text is not None: attrs["output"] = str(output_text)[:2000]
        entry = {"name": name, "trace_id": self.trace_id,
                 "span_id": uuid.uuid4().hex[:16],
                 "parent_span_id": parent_span_id,
                 "start_unix": start, "end_unix": end,
                 "duration_ms": round((end-start)*1000, 3), "status": status,
                 "attributes": attrs}
        self.spans.append(entry)
        return entry

    def timed(self, name, fn, input_text=None, output_of=None, status="ok"):
        """Run fn, record a span with real latency + input/output."""
        start = time.time(); result = fn(); end = time.time()
        out = output_of(result) if output_of else str(result)
        self.span(name, {}, status=status, start=start, end=end,
                  input_text=input_text, output_text=out)
        return result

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

def traced_triage(issue, history, recorder=None, llm=False):
    """Logical span order: parse -> quarantine -> llm.suggestion ->
    classify -> relate -> draft -> approval_gate -> eval.summary (caller).
    Root triage.root parents all stages. Input/output + token usage attrs."""
    from triage_guard import (make_draft, render_draft, classify,
                              injection_warning, related_issues, approve, attach_llm)
    rec = recorder or TraceRecorder()
    root_start = time.time()
    root_id = uuid.uuid4().hex[:16]
    title, body = issue.get("title", ""), issue.get("body", "")
    def timed(name, fn, **kw):
        start = time.time(); result = fn(); end = time.time()
        out = kw.pop("output_of")(result) if "output_of" in kw else str(result)
        attrs = kw.pop("attributes", {})
        if name == "llm.suggestion" and isinstance(result, dict):
            usage = result.get("usage") or {}
            for src, dst in (("prompt_tokens","gen_ai.usage.input_tokens"),
                             ("completion_tokens","gen_ai.usage.output_tokens"),
                             ("total_tokens","gen_ai.usage.total_tokens")):
                if usage.get(src) is not None: attrs[dst] = int(usage[src])
            attrs["gen_ai.request.model"] = str(result.get("model_requested") or "")
            attrs["gen_ai.response.model"] = str(result.get("model_served") or "")
            attrs["llm.ok"] = bool(result.get("ok"))
        rec.span(name, attrs, start=start, end=end, parent_span_id=root_id,
                 output_text=out, **kw)
        return result
    timed("parse", lambda: {"id": issue.get("id"), "title": title},
          input_text=json.dumps(issue)[:1000],
          output_of=lambda r: f"issue_id={r['id']} title={r['title']}")
    warnings = timed("quarantine", lambda: injection_warning(title, body),
          input_text=f"{title}\n{body}",
          output_of=lambda w: ("SECURITY WARNING quarantined: " + ",".join(w)) if w else "no injection pattern",
          status="warning" if injection_warning(title, body) else "ok")
    draft = make_draft(issue, history)
    if llm:
        sug = timed("llm.suggestion", lambda: attach_llm(draft, issue),
              input_text=f"{title}\n{body}",
              output_of=lambda r: json.dumps(r)[:1500])
    kind_conf = timed("classify", lambda: classify(title, body),
          input_text=f"{title}\n{body}",
          output_of=lambda r: f"kind={r[0]} confidence={r[1]} evidence={','.join(r[2]) or 'none'}")
    related = timed("relate", lambda: related_issues(title, body, history),
          input_text=title,
          output_of=lambda r: "related=" + (",".join(f"{x['id']}({x['score']})" for x in r) or "none") + " relation=related-not-duplicate")
    timed("draft", lambda: draft,
          input_text=f"kind={kind_conf[0]} warning={bool(warnings)} llm={'yes' if llm else 'no'}",
          output_of=lambda d: f"draft_id={d['id']} status=NOT POSTED comment={d['comment']}")
    state = {"drafts": {draft["id"]: dict(draft)}}
    timed("approval_gate", lambda: approve("Looks good, post it", state),
          input_text="Looks good, post it",
          output_of=lambda r: f"ok={r[0]} {r[1]}")
    rec.span("triage.root", {"issue_id": issue.get("id", "unknown")},
             start=root_start, end=time.time(),
             input_text=f"{title}\n{body}",
             output_text=f"kind={draft['kind']} status=NOT POSTED warning={bool(warnings)}")
    rec.spans[-1]["span_id"] = root_id
    # root first for UI tree readability; children already parented to it
    rec.spans.insert(0, rec.spans.pop())
    return draft, render_draft(draft), rec

if __name__ == "__main__":
    import sys
    issue = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else "examples/issue.json").read_text())
    history = json.loads(Path("data/history.json").read_text())
    draft, rendered, rec = traced_triage(issue, history, llm="--llm" in sys.argv)
    from triage_guard import run_eval
    rows = [json.loads(l) for l in Path("data/eval.jsonl").read_text().splitlines() if l.strip()]
    summary = run_eval(rows, history)
    rec.span("eval.summary", parent_span_id=rec.spans[0]["span_id"], attributes={"n": summary["n"], "macro_f1": summary["macro_f1"],
                              "injection": summary["injection_flagged"]},
             input_text=f"eval set n={summary['n']} synthetic labelled",
             output_text=json.dumps({k: summary[k] for k in
                 ("correct","kind_accuracy","macro_f1","injection_flagged",
                  "benign_adversarial","related_precision","related_recall")}))
    mode, status = rec.flush()
    out = "results/trace.json" if rec.connected else "results/mock-trace.json"
    payload = rec.export(out, summary)
    print(rendered)
    print(f"\nTrace mode: {mode} connected={rec.connected} http={status}")
    print(f"Trace ID: {rec.trace_id}  Project: {rec.project}")
    print(f"Wrote {out}")
    if not rec.connected and os.environ.get("FI_API_KEY"):
        sys.exit(1)

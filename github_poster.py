#!/usr/bin/env python3
"""GitHub sandbox posting, dry-run by default.

Real posting requires ALL of: exact approval already recorded by
triage_guard.approve(), --execute flag, and GITHUB_TOKEN in Rico's own
environment (never chat/commit). Records HTTP status; 201 = comment
created. Without token/execute it only prints the exact request it
would send (token redacted). No posting happens in tests/CI.
"""
import argparse, json, os, urllib.request, urllib.error
from pathlib import Path
from triage_guard import load_state

def build_request(repo, issue_number, body):
    return {"method": "POST",
            "url": f"https://api.github.com/repos/{repo}/issues/{issue_number}/comments",
            "headers": {"Accept": "application/vnd.github+json",
                        "Authorization": "Bearer <GITHUB_TOKEN from env, redacted>",
                        "Content-Type": "application/json"},
            "json": {"body": body}}

def post_comment(repo, issue_number, body, execute=False, token=None, opener=None):
    req_spec = build_request(repo, issue_number, body)
    if not execute:
        return {"dry_run": True, "http_status": None, "request": req_spec,
                "note": "dry-run default; nothing sent"}
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        return {"dry_run": False, "http_status": None,
                "error": "GITHUB_TOKEN not set in your environment; nothing sent",
                "request": req_spec}
    req = urllib.request.Request(req_spec["url"], data=json.dumps({"body": body}).encode(),
                                 method="POST", headers={
                                     "Accept": "application/vnd.github+json",
                                     "Authorization": f"Bearer {token}",
                                     "Content-Type": "application/json",
                                     "User-Agent": "repo-triage-guard"})
    try:
        open_fn = opener or urllib.request.urlopen
        with open_fn(req, timeout=30) as r:
            data = json.loads(r.read().decode() or "{}")
            return {"dry_run": False, "http_status": r.status,
                    "comment_url": data.get("html_url"), "request": req_spec}
    except urllib.error.HTTPError as e:
        return {"dry_run": False, "http_status": e.code,
                "error": e.read().decode(errors="replace")[:300], "request": req_spec}

def main(argv=None):
    ap = argparse.ArgumentParser(prog="github_poster")
    ap.add_argument("--repo", default="Rush69/repo-triage-guard")
    ap.add_argument("--issue", type=int, required=True)
    ap.add_argument("--draft-id", required=True)
    ap.add_argument("--state", default=".triage-state.json")
    ap.add_argument("--execute", action="store_true",
                    help="actually POST (needs GITHUB_TOKEN env); default dry-run")
    args = ap.parse_args(argv)
    state = load_state(args.state)
    draft = state["drafts"].get(args.draft_id)
    if draft is None:
        print(json.dumps({"error": "draft not found; nothing sent"})); return 1
    if draft["status"] != "POSTED":
        print(json.dumps({"error": "draft not approved via exact command; nothing sent",
                          "status": draft["status"]})); return 1
    result = post_comment(args.repo, args.issue, draft["comment"], execute=args.execute)
    print(json.dumps(result, indent=2))
    return 0 if result.get("http_status") in (None, 201) else 1

if __name__ == "__main__":
    raise SystemExit(main())

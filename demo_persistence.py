#!/usr/bin/env python3
"""Persistence/expiry demo: state survives a fresh load (restart),
replay after reload is rejected, expired draft after reload is rejected."""
import json, tempfile, time
from pathlib import Path
from triage_guard import make_draft, approve, load_state, save_state

def run():
    history = json.loads(Path("data/history.json").read_text())
    issue = json.loads(Path("examples/issue.json").read_text())
    with tempfile.TemporaryDirectory() as td:
        path = str(Path(td) / "state.json")
        draft = make_draft(issue, history)
        state = {"drafts": {draft["id"]: draft}}
        save_state(path, state)
        print(f"draft saved to disk: {draft['id']} status=PENDING")
        # Simulate restart: brand-new load from disk.
        state2 = load_state(path)
        ok, reason = approve(f"post draft {draft['id']}", state2)
        save_state(path, state2)
        print(f"after restart, exact approval: ok={ok} {reason}")
        state3 = load_state(path)  # another restart
        ok2, reason2 = approve(f"post draft {draft['id']}", state3)
        print(f"after 2nd restart, replay: ok={ok2} {reason2}")
        # Expiry: draft created 25h ago, reloaded, approval rejected.
        old = make_draft(issue, history, now=time.time() - 25 * 3600)
        state4 = {"drafts": {old["id"]: old}}
        save_state(path, state4)
        state5 = load_state(path)
        ok3, reason3 = approve(f"post draft {old['id']}", state5)
        print(f"expired draft (25h, after reload): ok={ok3} {reason3}")
        assert ok and not ok2 and not ok3
        print("PERSISTENCE DEMO OK")
    return 0

if __name__ == "__main__":
    raise SystemExit(run())

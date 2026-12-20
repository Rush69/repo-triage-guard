#!/usr/bin/env python3
"""Upload results/future-agi-evals-dataset.csv to Future AGI Evals.
Run in YOUR environment (Termux/laptop) with your own keys:
  export FI_API_KEY=... FI_SECRET_KEY=...   # never paste in chat
  pip install futureagi==0.9.0
  python3 make_evals_dataset.py && python3 upload_evals.py
Uses official SDK: fi.platform.Client().datasets.create_from_file
(docs.futureagi.com/docs/cookbook/quickstart/dataset-management).
If SDK install fails on Termux (Rust deps), use dashboard instead:
Dataset -> Add Dataset -> Upload a file (JSON, CSV) -> pick the CSV,
name repo-triage-guard-evals, then add an evaluation template mapping
input/output/context and run it. Screenshot rows+scores after."""
import os, sys, time
from uuid import uuid4
if not (os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY")):
    sys.exit("Set FI_API_KEY and FI_SECRET_KEY in your own shell first (never in chat).")
from fi.platform import Client
name=f"repo-triage-guard-evals-{uuid4().hex[:8]}"
with Client() as client:
    ds=client.datasets.create_from_file(file="results/future-agi-evals-dataset.csv",
        new_dataset_name=name, model_type="GenerativeLLM")
    print("Dataset:", ds.dataset_id, name)
    for _ in range(120):
        t=client.datasets.get(ds.dataset_id)
        if len(t.table or [])>=35 and not t.is_processing_data: break
        time.sleep(1)
    print("Rows ready. Open dashboard Dataset ->", name,
          "-> add evaluation (map input/output/context) -> run -> screenshot.")

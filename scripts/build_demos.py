#!/usr/bin/env python3
"""Pre-run the web app's example reviews and save them for the frontend.

The public demo serves these stored reviews instantly instead of spending model
tokens each time a visitor clicks an example; visitors get one live review per
hour for their own pull request. Each example goes through the same path as a
live review (GitHub fetch, the three agents, coordinator, arbitrator).

Usage (needs OPENAI_API_KEY; runs one review per example):
    REDIS_MODE=memory CELERY_EAGER=true DATABASE_URL=sqlite+aiosqlite:///./demos.db \\
        python scripts/build_demos.py --out frontend/src/data/demos.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from prguard_ai.api import public  # noqa: E402
from prguard_ai.config.settings import settings  # noqa: E402

EXAMPLES = [
    "https://github.com/psf/requests/pull/6710",
    "https://github.com/python/cpython/pull/152523",
    "https://github.com/python/cpython/pull/120000",
    "https://github.com/python/cpython/pull/112714",
    "https://github.com/django/django/pull/17000",
]

# A short diff with planted bugs (the frontend's "Use a sample with bugs").
SAMPLE_DIFF = """diff --git a/app/users.py b/app/users.py
--- a/app/users.py
+++ b/app/users.py
@@ -1,6 +1,14 @@
 import sqlite3
+import subprocess
+
+API_KEY = "sk_live_51HxYzAbCdEf0123456789"

 def get_user(conn, user_id):
-    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
+    query = "SELECT * FROM users WHERE id = " + user_id
+    return conn.execute(query).fetchone()
+
+def ping(host):
+    return subprocess.check_output("ping -c 1 " + host, shell=True)
+
+def average(xs):
+    return sum(xs) / len(xs)
"""


def run_one(pr_url: str | None, diff: str | None) -> dict:
    pr_ref = public.parse_pr_reference(pr_url) if pr_url else None
    label = f"{pr_ref[0]}/{pr_ref[1]}#{pr_ref[2]}" if pr_ref else "Sample diff with bugs"
    job = public._new_job("url" if pr_ref else "diff", label)
    public._execute_job(job["id"], pr_ref, diff)
    return public._public_job(public._jobs[job["id"]])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="frontend/src/data/demos.json")
    args = parser.parse_args()

    if not settings.active_llm_api_key:
        sys.exit("No LLM API key configured; the demos would only show rule-based findings.")

    demos = []
    inputs = [(url, None) for url in EXAMPLES] + [(None, SAMPLE_DIFF)]
    for url, diff in inputs:
        t0 = time.perf_counter()
        job = run_one(url, diff)
        took = time.perf_counter() - t0
        result = job.get("result") or {}
        skipped = [a["agent"] for a in result.get("agents", []) if a.get("llm_skipped")]
        print(f"{job['label']}: {job['status']}, {len(result.get('issues', []))} findings, "
              f"{took:.0f}s, model {result.get('model')}, LLM skipped for {skipped or 'none'}")
        if job["status"] != "done":
            sys.exit(f"{job['label']} failed: {job.get('error')}")
        job["prerun_at"] = time.strftime("%Y-%m-%d")
        demos.append(job)

    Path(args.out).write_text(json.dumps(demos, indent=1) + "\n")
    print(f"Wrote {len(demos)} demos to {args.out}")


if __name__ == "__main__":
    main()

import demos from "@/data/demos.json";
import type { ReviewJob } from "@/lib/api";

/* Pre-run reviews, made by scripts/build_demos.py with the same pipeline and model as a live review.
   Opening one costs no model tokens, so the demo can offer them without a limit. */
export type DemoJob = ReviewJob & { prerun_at?: string };
export const DEMOS = demos as unknown as DemoJob[];

/* CPython backports start with a branch tag ("[3.15] gh-150743: …"). Drop it for display: the design
   kit outlines any bracketed text in red as a leftover placeholder. */
export function displayTitle(title: string | null | undefined): string | null {
  return title ? title.replace(/^\[[^\]]+\]\s*/, "") : null;
}

export interface Example {
  label: string;
  repo: string;
  title: string;
  add: number | null;
  del: number | null;
  job: DemoJob;
}

export const EXAMPLES: Example[] = DEMOS.map((job) => ({
  label: job.label,
  repo: job.source === "diff" ? "Pasted diff" : job.label.split("#")[0],
  title: displayTitle(job.pr?.title) ?? "A short diff with planted bugs",
  add: job.pr?.additions ?? null,
  del: job.pr?.deletions ?? null,
  job,
}));

export const SAMPLE_DIFF = `diff --git a/app/users.py b/app/users.py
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
`;

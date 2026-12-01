/* Real public pull requests (checked on GitHub) offered as one-click examples. */
export interface Example {
  url: string;
  repo: string;
  number: number;
  title: string;
  author: string;
  add: number;
  del: number;
}

export const EXAMPLES: Example[] = [
  { url: "https://github.com/psf/requests/pull/6710", repo: "psf/requests", number: 6710, title: "Move _get_connection to get_connection_with_tls_context", author: "nateprewitt", add: 31, del: 6 },
  { url: "https://github.com/python/cpython/pull/152523", repo: "python/cpython", number: 152523, title: "Limit trailer lines and interim responses read by http.client", author: "miss-islington", add: 123, del: 1 },
  { url: "https://github.com/python/cpython/pull/120000", repo: "python/cpython", number: 120000, title: "Fix potential race condition in _Py_ExplicitMergeRefcount", author: "colesbury", add: 11, del: 8 },
  { url: "https://github.com/python/cpython/pull/112714", repo: "python/cpython", number: 112714, title: "Add support for 'partitioned' attribute in http.cookies", author: "giles-v", add: 28, del: 1 },
  { url: "https://github.com/django/django/pull/17000", repo: "django/django", number: 17000, title: "Updated asgiref dependency for 5.0 release series", author: "felixxm", add: 6, del: 3 },
];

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

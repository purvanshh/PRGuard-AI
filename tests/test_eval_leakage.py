from prguard_ai.evaluation.leakage import has_leak, strip_changelog_files

DIFF = """diff --git a/Lib/http/cookies.py b/Lib/http/cookies.py
--- a/Lib/http/cookies.py
+++ b/Lib/http/cookies.py
@@ -1,2 +1,3 @@
 import re
+_bad = re.compile(r"[\\x00-\\x1f]")
diff --git a/Misc/NEWS.d/next/Security/2026-01-01.gh-1.rst b/Misc/NEWS.d/next/Security/2026-01-01.gh-1.rst
--- /dev/null
+++ b/Misc/NEWS.d/next/Security/2026-01-01.gh-1.rst
@@ -0,0 +1 @@
+Reject control characters in Morsel.update() (CVE-2026-3644).
"""


def test_has_leak_spots_cve_text_in_added_lines():
    assert has_leak(DIFF)


def test_strip_changelog_files_removes_news_entries_and_keeps_code():
    stripped = strip_changelog_files(DIFF)
    assert "Lib/http/cookies.py" in stripped
    assert "Misc/NEWS.d" not in stripped
    assert not has_leak(stripped)

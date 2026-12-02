"""Label-leakage checks for the real CVE-fix evaluation.

The evaluation diffs are the fix PRs themselves, and CPython fixes ship a
``Misc/NEWS.d`` changelog entry that often names the CVE or says "security".
If that text reaches the model, the run measures reading comprehension, not
vulnerability detection. These helpers measure that leak and strip it.
"""

from __future__ import annotations

import re

# Files whose content describes the change instead of being the change.
_CHANGELOG_PATH = re.compile(r"^(Misc/NEWS\.d/|Doc/whatsnew/|CHANGELOG|CHANGES|NEWS)", re.I)
_LEAK_WORDS = re.compile(r"^\+.*(CVE-|security|vulnerab)", re.I | re.M)


def has_leak(diff_text: str) -> bool:
    """True when an added line mentions a CVE, "security" or "vulnerab…"."""
    return bool(_LEAK_WORDS.search(diff_text))


def strip_changelog_files(diff_text: str) -> str:
    """Drop the per-file sections of changelog/NEWS files from a unified diff.

    Code comments that mention a CVE stay in; ``has_leak`` on the result shows
    how much leak remains.
    """
    sections = re.split(r"(?m)^(?=diff --git )", diff_text)
    kept = []
    for section in sections:
        match = re.match(r"diff --git a/(\S+) b/", section)
        if match and _CHANGELOG_PATH.match(match.group(1)):
            continue
        kept.append(section)
    return "".join(kept)


__all__ = ["has_leak", "strip_changelog_files"]

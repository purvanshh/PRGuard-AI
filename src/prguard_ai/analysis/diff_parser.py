"""Utilities for parsing Git diffs for PRGuard AI.

This module parses unified Git diffs into structured hunks with precise
line-number tracking for additions and removals. It is intentionally
lightweight but robust enough for typical pull request diffs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


@dataclass
class DiffLine:
    """Represents a single line in a diff hunk."""

    content: str
    line_type: str  # one of: "add", "remove", "context"
    old_lineno: int | None
    new_lineno: int | None


@dataclass
class DiffHunk:
    """Represents a single unified diff hunk for a file."""

    file_path: str
    header: str
    old_start: int
    old_lines: int
    new_start: int
    new_lines: int
    lines: List[DiffLine] = field(default_factory=list)


def _parse_hunk_header(header: str) -> Tuple[int, int, int, int]:
    """
    Parse a unified diff hunk header.

    Example: @@ -1,3 +1,4 @@
    """
    # Strip leading/trailing markers.
    header = header.strip()
    if not header.startswith("@@"):
        raise ValueError(f"Invalid hunk header: {header!r}")

    # Remove @@ prefix/suffix and split the range parts.
    without_markers = header.strip("@").strip()
    # Now we expect something like: "-1,3 +1,4" or "-1 +1"
    parts = without_markers.split(" ")
    old_part = next(p for p in parts if p.startswith("-"))
    new_part = next(p for p in parts if p.startswith("+"))

    def _parse_range(part: str) -> Tuple[int, int]:
        # part like "-1,3" or "+10" (implicit length 1)
        part = part[1:]  # drop leading +/-.
        if "," in part:
            start_s, length_s = part.split(",", 1)
            return int(start_s), int(length_s)
        return int(part), 1

    old_start, old_len = _parse_range(old_part)
    new_start, new_len = _parse_range(new_part)
    return old_start, old_len, new_start, new_len


def _header_path(line: str) -> str:
    path = line[4:].strip()
    if path.startswith(("a/", "b/")):
        path = path[2:]
    return path


def split_diff_by_file(diff_text: str) -> List[Tuple[str | None, List[str]]]:
    """Split a unified diff into per-file chunks of raw lines.

    Structure-aware: inside a hunk, exactly the number of body lines announced by
    the ``@@ -a,b +c,d @@`` header are consumed before any header is recognised
    again. An added source line whose text starts with ``++ `` (rendered as
    ``+++ x``) therefore stays content instead of being mistaken for a new file.
    """
    chunks: List[Tuple[str | None, List[str]]] = []
    path: str | None = None
    current: List[str] = []
    old_rem = new_rem = 0

    def flush() -> None:
        if current:
            chunks.append((path, list(current)))

    for line in diff_text.splitlines():
        in_body = old_rem > 0 or new_rem > 0
        if in_body:
            current.append(line)
            if line.startswith("\\"):
                continue
            tag = line[:1]
            if tag == "+":
                new_rem -= 1
            elif tag == "-":
                old_rem -= 1
            else:
                old_rem -= 1
                new_rem -= 1
            old_rem, new_rem = max(old_rem, 0), max(new_rem, 0)
            continue
        if line.startswith("diff --git"):
            flush()
            current, path = [line], None
            continue
        if line.startswith("+++ "):
            if path is not None and any(l.startswith("@@") for l in current):
                # A new file without a "diff --git" line (plain `diff -u` output).
                flush()
                current = []
            path = _header_path(line)
            current.append(line)
            continue
        if line.startswith("@@"):
            try:
                _, old_rem, _, new_rem = _parse_hunk_header(line)
            except (ValueError, IndexError):
                old_rem = new_rem = 0
        current.append(line)
    flush()
    return chunks


def parse_diff(diff_text: str) -> Dict[str, List[DiffHunk]]:
    """
    Parse a unified diff string into a mapping of file path to diff hunks.

    Supports standard ``git diff --unified`` output and tracks exact line
    numbers for each hunk line. Every hunk of every file is returned; hunk
    bodies are bounded by their header line counts.
    """
    files: Dict[str, List[DiffHunk]] = {}
    for path, lines in split_diff_by_file(diff_text):
        if path is None:
            continue
        hunks = files.setdefault(path, [])
        current_hunk: DiffHunk | None = None
        old_lineno: int | None = None
        new_lineno: int | None = None
        for line in lines:
            if line.startswith("@@"):
                if current_hunk is not None:
                    hunks.append(current_hunk)
                old_start, old_len, new_start, new_len = _parse_hunk_header(line)
                current_hunk = DiffHunk(
                    file_path=path, header=line, old_start=old_start, old_lines=old_len,
                    new_start=new_start, new_lines=new_len, lines=[],
                )
                old_lineno, new_lineno = old_start, new_start
                continue
            if current_hunk is None or line.startswith("\\"):
                continue  # "\ No newline at end of file" is metadata, not a line
            prefix = line[:1]
            if prefix == "+":
                current_hunk.lines.append(DiffLine(content=line[1:], line_type="add", old_lineno=None, new_lineno=new_lineno))
                new_lineno = (new_lineno or 0) + 1
            elif prefix == "-":
                current_hunk.lines.append(DiffLine(content=line[1:], line_type="remove", old_lineno=old_lineno, new_lineno=None))
                old_lineno = (old_lineno or 0) + 1
            else:
                current_hunk.lines.append(DiffLine(content=line, line_type="context", old_lineno=old_lineno, new_lineno=new_lineno))
                old_lineno = (old_lineno or 0) + 1
                new_lineno = (new_lineno or 0) + 1
        if current_hunk is not None:
            hunks.append(current_hunk)
    return files


def extract_changed_files(diff: str | Dict[str, List[DiffHunk]]) -> List[str]:
    """
    Extract a list of file paths that were changed in the diff.

    Accepts either a raw diff string or the parsed diff mapping.
    """
    if isinstance(diff, str):
        parsed = parse_diff(diff)
    else:
        parsed = diff
    return list(parsed.keys())


def chunk_diff_by_file(diff_text: str, max_files_per_chunk: int = 100) -> List[str]:
    """Split a large unified diff into file-bounded chunks."""
    if max_files_per_chunk <= 0:
        raise ValueError("max_files_per_chunk must be positive")

    chunks: List[List[str]] = []
    current_chunk: List[str] = []
    files_in_chunk = 0

    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            if files_in_chunk >= max_files_per_chunk and current_chunk:
                chunks.append(current_chunk)
                current_chunk = []
                files_in_chunk = 0
            files_in_chunk += 1
        current_chunk.append(line)

    if current_chunk:
        chunks.append(current_chunk)
    return ["\n".join(chunk) for chunk in chunks]


def extract_hunks(file_diff: str | List[DiffHunk] | Dict[str, List[DiffHunk]]) -> Iterable[DiffHunk]:
    """
    Yield all hunks from the diff.

    Accepts:
    - raw diff string
    - parsed mapping of file -> hunks
    - list of hunks for a single file
    """
    if isinstance(file_diff, str):
        mapping = parse_diff(file_diff)
        for hunks in mapping.values():
            for h in hunks:
                yield h
    elif isinstance(file_diff, dict):
        for hunks in file_diff.values():
            for h in hunks:
                yield h
    else:
        for h in file_diff:
            yield h


def extract_context_lines(file_path: str | Path, start_line: int, window: int = 20) -> List[str]:
    """
    Extract surrounding context lines from a file on disk.

    Args:
        file_path: Path to the source file.
        start_line: 1-based line number around which to capture context.
        window: Number of lines before and after the start_line to include.
    """
    path = Path(file_path)
    if not path.exists():
        return []

    if not path.is_file() or path.stat().st_size > 2_000_000:
        return []
    try:
        all_lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []

    idx = max(start_line - 1, 0)
    begin = max(idx - window, 0)
    end = min(idx + window + 1, len(all_lines))
    return all_lines[begin:end]


__all__ = [
    "DiffLine",
    "DiffHunk",
    "parse_diff",
    "split_diff_by_file",
    "extract_changed_files",
    "extract_hunks",
    "extract_context_lines",
    "chunk_diff_by_file",
]

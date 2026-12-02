#!/usr/bin/env python3
"""Analyze PRGuard evaluation results against ground truth labels.

Usage:
    python scripts/analyze_real_results.py                          # default: batch1
    python scripts/analyze_real_results.py --labels dataset/real_cve_prs/labels.jsonl --results dataset/real_cve_prs/evaluation_results.json
    python scripts/analyze_real_results.py --labels dataset/real_cve_prs_batch2/labels.jsonl --results dataset/real_cve_prs_batch2/results.json
    python scripts/analyze_real_results.py --summary               # summary only, no labels needed
    python scripts/analyze_real_results.py --combined              # both batches, with intervals and leakage

Scoring is per PR: a labelled-vulnerable PR counts as a hit when the security
agent raises any finding, with no check that the finding is the CVE's file or
line. Intervals are 95% Wilson score intervals.
"""

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from prguard_ai.evaluation.leakage import has_leak  # noqa: E402

BATCHES = [
    ("dataset/real_cve_prs/labels.jsonl", "dataset/real_cve_prs/evaluation_results.json"),
    ("dataset/real_cve_prs_batch2/labels.jsonl", "dataset/real_cve_prs_batch2/results.json"),
]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def load_labels(path: str) -> list:
    text = Path(path).read_text().strip()
    return [json.loads(line) for line in text.split("\n") if line.strip()]


def main():
    parser = argparse.ArgumentParser(description="Evaluate PRGuard results")
    parser.add_argument("--labels", default="dataset/real_cve_prs/labels.jsonl")
    parser.add_argument("--results", default="dataset/real_cve_prs/evaluation_results.json")
    parser.add_argument("--summary", action="store_true", help="Summary only (no ground truth needed)")
    parser.add_argument("--combined", action="store_true", help="Evaluate both batches together")
    args = parser.parse_args()

    if args.combined:
        rows = []
        for labels_path, results_path in BATCHES:
            rows += score_rows(load_labels(labels_path), json.loads(Path(results_path).read_text()), Path(labels_path).parent)
        print_metrics(rows, verbose=False)
        return

    results = json.loads(Path(args.results).read_text())

    if args.summary:
        print_summary(results)
        return

    labels = load_labels(args.labels)
    print_evaluation(results, labels, Path(args.labels).parent)


def print_summary(results: list):
    print("=== PRGuard Review Summary ===\n")
    ok = [r for r in results if "error" not in r]
    errors = [r for r in results if "error" in r]

    print(f"Total PRs:       {len(results)}")
    print(f"Successful:      {len(ok)}")
    print(f"Errors:          {len(errors)}")
    print()

    if ok:
        total_style = sum(r["style"]["issue_count"] for r in ok)
        total_logic = sum(r["logic"]["issue_count"] for r in ok)
        total_security = sum(r["security"]["issue_count"] for r in ok)
        with_sec = sum(1 for r in ok if r["security"]["issue_count"] > 0)
        total_tokens = sum(r.get("tokens_used", 0) for r in ok)
        avg_time = sum(r.get("elapsed_s", 0) for r in ok) / len(ok)

        print(f"Style issues:    {total_style}")
        print(f"Logic issues:    {total_logic}")
        print(f"Security issues: {total_security}")
        print(f"PRs w/ security: {with_sec}")
        print(f"Total tokens:    {total_tokens}")
        print(f"Avg time/PR:     {avg_time:.0f}s")
        print()

        for r in ok:
            sec = r["security"]
            top = sec["issues"][0]["message"][:70] if sec["issues"] else "(none)"
            print(f"  {r['pr_id']:30s}  S:{r['style']['issue_count']}  L:{r['logic']['issue_count']}  C:{sec['issue_count']}  [{top}]")

    if errors:
        print(f"\nErrors ({len(errors)}):")
        for r in errors:
            print(f"  {r['pr_id']}: {r.get('error', 'Unknown')}")


def score_rows(labels: list, results: list, diff_dir: Path | None = None) -> list[dict]:
    """One row per labelled PR: its label, whether security flagged it, and whether its diff leaks the label."""
    rows = []
    for label in labels:
        pr_id = label["pr_id"]
        result = next((r for r in results if r["pr_id"] == pr_id), None)
        diff_path = diff_dir / f"{pr_id}.diff" if diff_dir else None
        rows.append(
            {
                "pr_id": pr_id,
                "positive": bool(label.get("expected_issues")),
                "expected": len(label.get("expected_issues", [])),
                "result": result,
                "flagged": None if not result or "error" in result else result["security"]["issue_count"] > 0,
                "leak": has_leak(diff_path.read_text(encoding="utf-8")) if diff_path and diff_path.exists() else None,
            }
        )
    return rows


def print_evaluation(results: list, labels: list, diff_dir: Path | None = None):
    print("=== Real PR Evaluation ===\n")
    rows = score_rows(labels, results, diff_dir)
    for row in rows:
        result = row["result"]
        if row["flagged"] is None:
            print(f"PR #{row['pr_id']}: ERROR - {(result or {}).get('error', 'Not found')}")
            continue
        status = {
            (True, True): "HIT",
            (False, True): "FALSE POSITIVE",
            (True, False): "MISS",
            (False, False): "CORRECT (no issues)",
        }[(row["positive"], row["flagged"])]
        print(f"PR #{row['pr_id']}: {status}")
        print(f"  Expected: {row['expected']} | Found: {result['security']['issue_count']}")
        if result["security"]["issues"]:
            print(f"  Top finding: {result['security']['issues'][0]['message'][:80]}")
        print()
    print_metrics(rows)


def print_metrics(rows: list[dict], verbose: bool = True) -> None:
    scored = [r for r in rows if r["flagged"] is not None]
    tp = sum(r["positive"] and r["flagged"] for r in scored)
    fp = sum(not r["positive"] and r["flagged"] for r in scored)
    fn = sum(r["positive"] and not r["flagged"] for r in scored)
    tn = sum(not r["positive"] and not r["flagged"] for r in scored)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

    def ci(k: int, n: int) -> str:
        lo, hi = wilson(k, n)
        return f"(95% CI {lo:.2f}-{hi:.2f})"

    print("=== Metrics (per PR: any security finding on a labelled PR) ===")
    print(f"PRs scored:      {len(scored)} of {len(rows)}")
    print(f"True Positives:  {tp}")
    print(f"False Positives: {fp}")
    print(f"False Negatives: {fn}")
    print(f"True Negatives:  {tn}")
    print(f"Precision:       {precision:.2f} {ci(tp, tp + fp)}")
    print(f"Recall:          {recall:.2f} {ci(tp, tp + fn)}")
    print(f"Specificity:     {tn / (tn + fp) if tn + fp else 0:.2f} {ci(tn, tn + fp)}")
    print(f"F1:              {f1:.2f}")

    leak_known = [r for r in scored if r["leak"] is not None]
    if leak_known:
        pos = [r for r in leak_known if r["positive"]]
        neg = [r for r in leak_known if not r["positive"]]
        print("\n=== Label leakage (added lines mention CVE / security / vulnerab) ===")
        print(f"Vulnerable PRs whose diff leaks the label: {sum(r['leak'] for r in pos)} of {len(pos)}")
        print(f"Safe PRs whose diff mentions it:           {sum(r['leak'] for r in neg)} of {len(neg)}")
        clean = [r for r in pos if not r["leak"]]
        print(f"Hits on vulnerable PRs without leaked text: {sum(r['flagged'] for r in clean)} of {len(clean)}")


if __name__ == "__main__":
    main()

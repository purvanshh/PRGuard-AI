"use client";

import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, Finding, getReview, ReviewJob, StageName, startReview } from "@/lib/api";
import { DemoJob, EXAMPLES, Example, SAMPLE_DIFF, displayTitle } from "./examples";

const STAGES: { id: StageName; label: string }[] = [
  { id: "fetch", label: "Fetch" },
  { id: "security", label: "Security" },
  { id: "logic", label: "Logic" },
  { id: "style", label: "Style" },
  { id: "coordinator", label: "Coordinator" },
  { id: "arbitrator", label: "Ranking" },
];

const POLL_MS = 1200;
const FIRST_DEMO = EXAMPLES[0].job;

interface HistoryItem {
  id: string;
  label: string;
  status: ReviewJob["status"];
  job: ReviewJob;
}

// Org logos for the example repositories ship with the site; anything else falls back to initials.
const LOCAL_AVATARS = new Set(["psf", "python", "django"]);

function Avatar({ repo }: { repo: string }) {
  const owner = (repo.split("/")[0] ?? repo).replace(/[^a-z0-9-]/gi, "").toLowerCase();
  if (repo !== "Pasted diff" && LOCAL_AVATARS.has(owner)) {
    return <img className="rv-avatar" src={`/assets/avatars/${owner}.png`} alt="" width={24} height={24} loading="lazy" />;
  }
  const label = repo === "Pasted diff" ? "DF" : owner.slice(0, 2).toUpperCase() || "PR";
  return <span className="ui-avatar rv-avatar--text" aria-hidden="true">{label}</span>;
}

function sourceLabel(src: string) {
  return src
    .split("+")
    .map((s) => (s === "llm_reasoning" ? "LLM-reasoned" : s === "rule_based" ? "rule-based" : s.replace(/_/g, " ")))
    .join(" and ");
}

function clip(text: string, max = 30) {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text;
}

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

export default function ReviewApp() {
  const [mode, setMode] = useState<"url" | "diff">("url");
  const [url, setUrl] = useState("");
  const [diff, setDiff] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [job, setJob] = useState<ReviewJob>(FIRST_DEMO);
  // True while a pre-run example is open (no live job, no polling).
  const [isSample, setIsSample] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [view, setView] = useState<"examples" | "visit">("examples");
  const [copied, setCopied] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeId = useRef<string | null>(null);
  const reportRef = useRef<HTMLDivElement>(null);

  const stopPolling = () => {
    if (pollRef.current) clearTimeout(pollRef.current);
    pollRef.current = null;
  };
  useEffect(() => stopPolling, []);

  const remember = useCallback((next: ReviewJob) => {
    setHistory((items) => {
      const rest = items.filter((i) => i.id !== next.id);
      return [{ id: next.id, label: next.label, status: next.status, job: next }, ...rest].slice(0, 12);
    });
  }, []);

  const poll = useCallback(
    (id: string) => {
      pollRef.current = setTimeout(async () => {
        if (activeId.current !== id) return;
        try {
          const next = await getReview(id);
          if (activeId.current !== id) return;
          setJob(next);
          remember(next);
          if (next.status === "queued" || next.status === "running") poll(id);
        } catch (err) {
          if (activeId.current !== id) return;
          setRequestError(err instanceof ApiError ? err.message : "Lost contact with the review server.");
        }
      }, POLL_MS);
    },
    [remember],
  );

  const run = useCallback(
    async (input: { pr_url: string } | { diff: string }) => {
      stopPolling();
      setRequestError(null);
      setFieldError(null);
      setSubmitting(true);
      try {
        const created = await startReview(input);
        activeId.current = created.id;
        setIsSample(false);
        setJob(created);
        setCopied(false);
        setExpanded(true);
        remember(created);
        reportRef.current?.scrollTo({ top: 0 });
        poll(created.id);
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
        if (err instanceof ApiError && ["invalid_pr_url", "invalid_diff", "diff_too_large", "invalid"].includes(err.code)) {
          setFieldError(message);
        } else {
          setRequestError(message);
        }
      } finally {
        setSubmitting(false);
      }
    },
    [poll, remember],
  );

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (mode === "url") {
      if (!url.trim()) return setFieldError("Write a pull request link, like https://github.com/owner/repo/pull/123.");
      run({ pr_url: url.trim() });
    } else {
      if (!diff.trim()) return setFieldError("Paste a unified diff, the output of git diff.");
      run({ diff });
    }
  };

  // Examples are pre-run: open the stored review instead of starting a live one.
  const tryExample = (ex: Example) => {
    stopPolling();
    activeId.current = null;
    setRequestError(null);
    setFieldError(null);
    setIsSample(true);
    setCopied(false);
    setExpanded(true);
    setJob(ex.job);
    reportRef.current?.scrollTo({ top: 0 });
  };

  const showHistory = (item: HistoryItem) => {
    stopPolling();
    activeId.current = item.id;
    setIsSample(false);
    setExpanded(true);
    setJob(item.job);
    if (item.status === "queued" || item.status === "running") poll(item.id);
  };

  const busy = submitting || job.status === "queued" || job.status === "running";
  const result = job.result;

  const counts = useMemo(() => {
    const issues = result?.issues ?? [];
    return {
      high: issues.filter((i) => i.severity === "high").length,
      medium: issues.filter((i) => i.severity === "medium").length,
      low: issues.filter((i) => i.severity === "low").length,
    };
  }, [result]);

  const copyMarkdown = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(result.markdown);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setRequestError("Your browser blocked the clipboard. Select the report text instead.");
    }
  };

  const rowStatus = (ex: Example) =>
    isSample && job.id === ex.job.id ? { cls: "is-done", text: "Open" } : { cls: "", text: "Pre-run" };

  return (
    <div className="ui ui-app app fill" data-review-app>
      {/* list pane: example pull requests and this visit's reviews */}
      <div className="app__pane app__pane--list">
        <div className="ui-panel ui-win ui-win--compact rv-list">
          <div className="ui-win__bar">
            <span className="ui-win__crumb">
              <span className="mark rv-mark" data-mark="ring" aria-hidden="true" />
              PRGuard <i>/</i> <b>{view === "examples" ? "Examples" : "This visit"}</b>
            </span>
          </div>
          <div className="ui-win__body">
            <nav className="ui-win__side" aria-label="Review lists">
              <button type="button" className={`ui-win__nav ${view === "examples" ? "is-on" : ""}`} aria-pressed={view === "examples"} onClick={() => setView("examples")}>
                Examples<em>{EXAMPLES.length}</em>
              </button>
              <button type="button" className={`ui-win__nav ${view === "visit" ? "is-on" : ""}`} aria-pressed={view === "visit"} onClick={() => setView("visit")}>
                This visit<em>{history.length}</em>
              </button>
            </nav>
            <div className="ui-win__main">
              <ul className="ui-win__rows">
                {view === "examples" &&
                  EXAMPLES.map((ex) => {
                    const st = rowStatus(ex);
                    const selected = isSample && job.id === ex.job.id;
                    return (
                      <li key={ex.job.id}>
                        <button type="button" className={`ui-win__row rv-row ${selected ? "is-sel" : ""}`} onClick={() => tryExample(ex)} disabled={busy} aria-label={`Open the pre-run review of ${ex.label}: ${ex.title}`}>
                          <Avatar repo={ex.repo} />
                          <span className="ui-win__who">{ex.label}</span>
                          <span className="ui-win__sub" title={ex.title}>{clip(ex.title)}</span>
                          <span className={`ui-win__st ${st.cls}`}>{st.text}</span>
                        </button>
                      </li>
                    );
                  })}
                {view === "visit" &&
                  (history.length ? (
                    history.map((item) => (
                      <li key={item.id}>
                        <button type="button" className={`ui-win__row rv-row ${job.id === item.id ? "is-sel" : ""}`} onClick={() => showHistory(item)}>
                          <Avatar repo={item.label} />
                          <span className="ui-win__who">{item.label}</span>
                          <span className="ui-win__sub">{item.job.result ? plural(item.job.result.issues.length, "finding") : item.status === "failed" ? "Did not finish" : "In progress"}</span>
                          <span className={`ui-win__st ${item.status === "done" ? "is-done" : item.status === "failed" ? "is-you" : "is-work"}`}>
                            {item.status === "done" ? "Reviewed" : item.status === "failed" ? "Failed" : "Reviewing"}
                          </span>
                        </button>
                      </li>
                    ))
                  ) : (
                    <li className="rv-empty">Your live review appears here until you close the tab.</li>
                  ))}
              </ul>
            </div>
          </div>
        </div>
      </div>

      {/* open pane: the form, progress and the report */}
      <div className="app__pane app__pane--open">
        <div className="ui-panel rv">
          <form className="rv__form" onSubmit={onSubmit} noValidate>
            <div className="rv__modes" role="group" aria-label="Input">
              <button type="button" className={mode === "url" ? "is-on" : ""} aria-pressed={mode === "url"} onClick={() => { setMode("url"); setFieldError(null); }}>Pull request link</button>
              <button type="button" className={mode === "diff" ? "is-on" : ""} aria-pressed={mode === "diff"} onClick={() => { setMode("diff"); setFieldError(null); }}>Paste a diff</button>
            </div>
            {mode === "url" ? (
              <div className="rv__field">
                <label htmlFor="rv-url">GitHub pull request</label>
                <div className="rv__row">
                  <input id="rv-url" name="pr_url" type="url" inputMode="url" autoComplete="off" spellCheck={false} placeholder="https://github.com/owner/repo/pull/123" value={url} onChange={(e) => setUrl(e.target.value)} aria-invalid={!!fieldError} aria-describedby={fieldError ? "rv-err" : undefined} />
                  <button className="ui-btn rv__go" type="submit" disabled={busy}>{busy ? "Reviewing…" : "Run live review"}</button>
                </div>
              </div>
            ) : (
              <div className="rv__field">
                <div className="rv__labelrow">
                  <label htmlFor="rv-diff">Unified diff</label>
                  <button type="button" className="ui-btn ui-btn--sm ui-btn--quiet" onClick={() => setDiff(SAMPLE_DIFF)}>Use a sample with bugs</button>
                </div>
                <textarea id="rv-diff" name="diff" rows={6} spellCheck={false} placeholder={"diff --git a/app.py b/app.py\n…"} value={diff} onChange={(e) => setDiff(e.target.value)} aria-invalid={!!fieldError} aria-describedby={fieldError ? "rv-err" : undefined} />
                <button className="ui-btn rv__go rv__go--block" type="submit" disabled={busy}>{busy ? "Reviewing…" : "Run live review"}</button>
              </div>
            )}
            {fieldError && <p className="rv__error" id="rv-err">{fieldError}</p>}
            <p className="rv__live-note">
              One live review per hour, on GPT-5.4 mini. The examples on the left are pre-run and free to open.
              Don&rsquo;t paste private code: diffs go to OpenAI with data sharing on, so OpenAI may train on them.
            </p>
          </form>

          <div className="rv__scroll" ref={reportRef} aria-live="polite">
            <div className="rv__phone-examples">
              {EXAMPLES.slice(0, 3).map((ex) => (
                <button key={ex.job.id} type="button" className="ui-btn ui-btn--sm rv-chip" onClick={() => tryExample(ex)} disabled={busy}>{ex.label}</button>
              ))}
            </div>

            {!isSample && <ol className="rv__stages" aria-label="Progress">
              {STAGES.map((s) => {
                const st = job.stages?.[s.id]?.status ?? "pending";
                return (
                  <li key={s.id} className={`rv-stage is-${st}`}>
                    <span className="rv-stage__dot" aria-hidden="true" />
                    {s.label}
                    <span className="rv-sr">{st === "running" ? " running" : st === "done" ? " done" : st === "failed" ? " failed" : st === "skipped" ? " skipped" : " waiting"}</span>
                  </li>
                );
              })}
            </ol>}

            {requestError && (
              <div className="rv__notice" role="alert">
                <p>{requestError}</p>
              </div>
            )}

            {job.status === "failed" && job.error && (
              <div className="rv__notice" role="alert">
                <b>The review did not finish</b>
                <p>{job.error.message}</p>
              </div>
            )}

            <header className="rv__head">
              <p className="rv__eyebrow">
                {isSample ? `Pre-run example${(job as DemoJob).prerun_at ? `, ${(job as DemoJob).prerun_at}` : ""}` : job.source === "diff" ? "Pasted diff" : job.label}
                {result ? ` · ${result.duration_seconds.toFixed(1)} s · ${result.model}` : ""}
              </p>
              <p className="rv__title">
                {displayTitle(job.pr?.title) || (isSample ? job.label : job.source === "diff" ? "Your diff" : job.label)}
              </p>
              {job.pr && (
                <p className="rv__meta">
                  {job.label}{job.pr.author ? ` by ${job.pr.author}` : ""} · <span className="rv-add">+{job.pr.additions ?? 0}</span> <span className="rv-del">−{job.pr.deletions ?? 0}</span> · {plural(job.pr.changed_files ?? 0, "file")}
                </p>
              )}
            </header>

            {busy && !result && <ReviewSkeleton />}

            {result && (
              <>
                <div className="rv__summary">
                  <span className="rv-count is-high"><b>{counts.high}</b> high</span>
                  <span className="rv-count is-medium"><b>{counts.medium}</b> medium</span>
                  <span className="rv-count is-low"><b>{counts.low}</b> low</span>
                  {expanded && result.issues.length > 0 && <span className="rv__tier">
                    Evidence: {result.tier} · {result.tier_breakdown.rule_based ?? 0} rule-based, {result.tier_breakdown.llm_reasoning ?? 0} LLM-reasoned, {result.tier_breakdown.verified ?? 0} verified
                  </span>}
                </div>

                {result.issues.length === 0 ? (
                  <p className="rv__clean">No issues found. The agents read {plural(result.files_changed.length, "changed file")} and agreed it looks clean.</p>
                ) : (
                  <>
                    {expanded && (
                      <ul className="rv__findings">
                        {result.issues.map((f, i) => <FindingRow key={`${f.file_path}:${f.line}:${i}`} f={f} />)}
                      </ul>
                    )}
                    {!expanded && result.issues.length > 1 && (
                      <button type="button" className="ui-btn ui-btn--sm rv__more" onClick={() => setExpanded(true)}>
                        Show the {result.issues.length} findings
                      </button>
                    )}
                  </>
                )}

                {expanded && result.coordinator_notes.length > 0 && (
                  <details className="rv__notes">
                    <summary>Coordinator&rsquo;s questions ({result.coordinator_notes.length})</summary>
                    <ul>{result.coordinator_notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
                  </details>
                )}

                {expanded && <div className="rv__actions">
                  <button type="button" className="ui-btn ui-btn--sm" onClick={copyMarkdown}>{copied ? "Copied" : "Copy as PR comment"}</button>
                  {job.pr?.url && <a className="ui-btn ui-btn--sm ui-btn--quiet" href={job.pr.url} target="_blank" rel="noreferrer">Open on GitHub</a>}
                </div>}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function FindingRow({ f, compact = false }: { f: Finding; compact?: boolean }) {
  const where = f.file_path ? `${f.file_path}:${f.line}` : `line ${f.line}`;
  return (
    <li className={`rv-find is-${f.severity}`}>
      <div className="rv-find__top">
        <span className={`rv-sev is-${f.severity}`}>{f.severity}</span>
        <span className="rv-find__agent">{f.agent === "multiple" ? "Several agents" : f.agent}</span>
        <code className="rv-find__where">{where}</code>
      </div>
      <p className="rv-find__msg">{f.message}</p>
      {f.evidence && !compact && <pre className="rv-find__code"><code>{f.evidence.trim()}</code></pre>}
      <p className="rv-find__basis">{sourceLabel(f.confidence_source)}{f.verified ? ", checked against the source" : ""}</p>
    </li>
  );
}

function ReviewSkeleton() {
  return (
    <div className="rv__skeleton" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className="rv-skel">
          <span className="ui-skel" style={{ width: "30%" }} />
          <span className="ui-skel" style={{ width: "92%" }} />
          <span className="ui-skel" style={{ width: "70%" }} />
        </div>
      ))}
    </div>
  );
}

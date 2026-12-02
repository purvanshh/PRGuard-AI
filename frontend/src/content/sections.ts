/*
  Static page markup, written as the design kit writes it (class, data-* attributes), so the kit's own
  scripts own these nodes after load. React renders each block once with dangerouslySetInnerHTML and
  never reconciles inside it. The live reviewer (ReviewApp) is the one React-owned island, in #review.

  Voice: a student's project page. "I" is the maker; the architecture is the subject, the demo second.
  Every figure comes from the project's README (evaluation, with its caveats) or its code (rule count, limits).
*/

const ARROW = `<svg class="m-arrow" viewBox="0 0 12 12" aria-hidden="true"><path class="m-arrow__stem" d="M1 6h8"/><path class="m-arrow__head" d="M4.5 2.5 8 6l-3.5 3.5"/></svg>`;
export const MAIN_ACTION = "Try the demo";
export const REPO_URL = "https://github.com/purvanshh/PRGuard-AI";

/* nav-centre (dealt): the words in the middle, the logo left, the main action right */
export const NAV = `
  <div class="wrap nav__bar">
    <a class="skip-link" href="#top">Skip to content</a>
    <a class="nav__logo" href="#top"><span class="mark" data-mark="ring" aria-hidden="true"></span>PRGuard AI</a>
    <nav class="nav__links" aria-label="Main">
      <div class="nav__item"><a class="nav__link" href="#agents">Architecture</a></div>
      <div class="nav__item"><a class="nav__link" href="#story">Story</a></div>
      <div class="nav__item"><a class="nav__link" href="#review">Demo</a></div>
      <div class="nav__item"><a class="nav__link" href="#results">Results</a></div>
      <div class="nav__item"><a class="nav__link" href="#questions">Questions</a></div>
    </nav>
    <div class="nav__actions">
      <a class="btn btn--primary" href="#review">${MAIN_ACTION}</a>
    </div>
    <button class="nav__toggle" type="button" aria-expanded="false" aria-label="Menu">
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M2 5h14M2 13h14" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>
    </button>
  </div>`;

/* hero: centred (dealt). The window is a real result: PRGuard's review of psf/requests#6710. Its loop
   (data-ly-steps) brings in the agents' line, the finding and its actions, as the review does. */
export const HERO = `
    <div class="wrap"><div class="hero-text">
      <div class="hero__c">
        <a class="pill" href="#questions"><span>A student project</span><span class="muted pill__more">The demo runs GPT-5.4 mini</span></a>
        <h1 id="hero-h" aria-label="A multi-agent pull request reviewer"><span class="ly-mark" aria-hidden="true"></span> A multi-agent pull request reviewer</h1>
        <p class="hero__lead">I built PRGuard to learn how agents split a job: security, logic and style read a diff in parallel, then a coordinator and an arbitrator merge what they find.</p>
        <div class="btn-row"><a class="btn btn--primary" href="#agents">See the architecture${ARROW}</a><a class="btn btn--secondary" href="#review">${MAIN_ACTION}</a></div>
      </div>
      <div class="hero__window" data-fx="painterly-landscape" data-fx-seed="11" role="img" aria-label="PRGuard's review of psf/requests pull request 6710: the logic agent flags that send() now skips subclasses overriding _get_connection()">
        <div class="ly-piece d-win d-win--dark" aria-hidden="true">
          <div class="d-win__bar"><span class="d-win__dots"><i></i><i></i><i></i></span><span><b>psf/requests</b> · #6710</span><span class="sp"></span><span>GitHub · gpt-5.4-mini</span></div>
          <div class="d-win__body">
            <div class="inbox">
              <div class="q">Search pull requests</div>
              <div class="t is-on"><i>PS</i><b>#6710</b><time>+31 &minus;6</time><span>Move _get_connection to get_connection_with_tls_context</span></div>
              <div class="t"><i>PY</i><b>#152523</b><time>+123 &minus;1</time><span>Limit trailer lines read by http.client</span></div>
              <div class="t"><i>DJ</i><b>#17000</b><time>+6 &minus;3</time><span>Updated asgiref dependency</span></div>
            </div>
            <div class="convo">
              <div class="d-diff">
                <div class="ln"><i>551</i><code>try:</code></div>
                <div class="ln is-del"><i>552</i><code>  conn = self._get_connection(request, verify, proxies, cert)</code></div>
                <div class="ln is-add"><i>552</i><code>  conn = self.get_connection_with_tls_context(</code></div>
                <div class="ln is-add"><i>553</i><code>      request, verify, proxies=proxies, cert=cert)</code></div>
              </div>
              <div class="d-chat" data-ly-steps="900">
                <div class="d-tool" data-step>Security, logic and style agents reading adapters.py</div>
                <div class="d-msg d-msg--bot" data-step><b class="sev">High</b> send() now calls the new helper, so adapters that override _get_connection() are skipped.<small>Logic agent · rule-based and LLM-reasoned</small></div>
                <div class="acts" data-step><span>Copy as PR comment</span><span>Open file</span></div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div></div>`;

export const REVIEW_HEAD = `
          <h2 id="review-h" class="span-5">Open a pre-run review</h2>
          <p class="span-6 start-7">Each example on the left was reviewed ahead of time by the same pipeline and model as a live run, so opening one is instant and free. You also get one live review an hour, for a public pull request or a pasted diff. <a class="link" href="#agents">How it works</a></p>`;

const LANES = JSON.stringify({
  layout: "lanes",
  alt: "A pull request's diff goes to PRGuard, which hands it to the security, logic and style agents at once.",
  input: { label: "Diff", icon: "github", sub: "From GitHub" },
  core: { label: "PRGuard", icon: "ui:shield" },
  lanes: [
    { label: "Security", icon: "ui:lock", done: true, sub: "16 rules, then the model" },
    { label: "Logic", icon: "ui:git-branch", done: true, sub: "AST checks, then the model" },
    { label: "Style", icon: "ui:pen-line", done: true, sub: "Lint rules, then the model" },
  ],
});

/* split-text-left on the dark band (the page's one inverse ground) */
export const AGENTS = `
    <div class="wrap">
      <div class="grid">
        <div class="span-5">
          <h2 id="agents-h">How the agents split a review</h2>
          <p class="t-lead split-copy">Security, logic and style each read the whole diff, rules first and the model second. A coordinator asks for evidence on shaky claims, and the arbitrator merges duplicates and ranks the rest.</p>
          <p class="split-fact">39 rule checks run before any model call.</p>
          <p class="split-copy agents__deploy">That is the design. The full system runs each agent as a Celery task, with Redis for shared context, Postgres for the audit log and a refinement loop between rounds. The demo here is cut down to fit a free Hugging Face Space: one process, SQLite, in-memory Redis, a thread pool and a single round, with the Semgrep scanner switched off.</p>
          <a class="link" href="${REPO_URL}/tree/main/src/prguard_ai/agents">Read the agent code</a>
        </div>
        <div class="frame frame--split span-6 start-7" data-visual>
          <div class="dg" data-diagram><script type="application/json">${LANES}</script></div>
        </div>
      </div>
    </div>`;

/* the statement, with the dealt letters-assemble moment */
export const STATEMENT = `
    <div class="wrap">
      <h2 id="statement-h" class="mo-la__type">Scores you can check</h2>
      <p class="mo-la__sub">Most AI reviewers hand you a confidence like 0.87, and I never knew what that number meant. PRGuard shows its evidence instead: which finding came from a rule, which from the model, and which was checked against your code.</p>
      <p class="statement__sign">Purvansh Sahu, who builds PRGuard</p>
    </div>`;

const EVAL_RUN = `
<div class="ui ui-panel ui-term" data-ui="terminal-run">
  <div class="ui-term__head">
    <span class="ui-dots" aria-hidden="true"><i></i><i></i><i></i></span>
    <span class="ui-term__title">real_cve_prs</span>
    <span class="ui-meta">evaluation</span>
    <span class="ui-spacer"></span>
  </div>
  <div class="ui-term__screen" data-term-screen>
    <div class="ui-term__track" data-term-track>
      <div class="ui-term__ln ui-term__cmd"><span class="ui-term__cwd">~</span><span class="ui-term__sig">$</span><span class="ui-term__typed" data-term-cmd>analyze_real_results.py</span></div>
      <div class="ui-term__ln ui-term__meter" data-term-out data-term-meter><span class="ui-term__bar" style="--p:1"><i></i></span><span class="ui-term__count" data-term-count>50 of 50 PRs</span></div>
      <div class="ui-term__ln ui-term__log" data-term-out data-term-step><svg class="ui-term__tick" viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 8.4 2.8 2.8 6.2-6.4"/></svg><span class="ui-term__path">25 vulnerable</span><span class="ui-term__n">flagged</span><span class="ui-term__t">23</span></div>
      <div class="ui-term__ln ui-term__log" data-term-out data-term-step><svg class="ui-term__tick" viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 8.4 2.8 2.8 6.2-6.4"/></svg><span class="ui-term__path">25 safe</span><span class="ui-term__n">flagged</span><span class="ui-term__t">2</span></div>
      <div class="ui-term__ln ui-term__gap" data-term-out aria-hidden="true"></div>
      <div class="ui-term__ln ui-term__sum" data-term-out><span class="ui-term__key">Precision</span><span class="ui-term__val">0.92</span><span class="ui-term__dim">95% CI 0.75-0.98</span></div>
      <div class="ui-term__ln ui-term__sum" data-term-out><span class="ui-term__key">Label leak</span><span class="ui-term__val">24 of 25</span><span class="ui-term__dim">diffs name the CVE</span></div>
      <div class="ui-term__ln ui-term__done" data-term-out data-term-done><span class="ui-term__ok"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4.5 8.3 2.4 2.4 4.6-5"/></svg></span><b>Done</b><span class="ui-term__dim">deepseek-chat, not the demo model</span></div>
      <div class="ui-term__ln ui-term__cmd" data-term-next><span class="ui-term__cwd">~</span><span class="ui-term__sig">$</span><span class="ui-term__typed"></span><i class="ui-term__caret" aria-hidden="true"></i></div>
    </div>
  </div>
</div>`;

/* results: the evaluation, the figures in sentences, beside the run that produced them */
export const RESULTS = `
    <div class="wrap">
      <div class="grid">
        <div class="span-5">
          <h2 id="results-h">What the evaluation does and doesn&rsquo;t show</h2>
          <p class="t-lead split-copy">I labelled 50 merged CPython pull requests myself, 25 that fixed a CVE and 25 that didn&rsquo;t, and checked whether the security agent flagged each one.</p>
          <p class="results__line">It flagged 23 of the 25 fixes and 2 of the 25 others. With 25 of each, that 0.92 could be anywhere from 0.75 to 0.98.</p>
          <p class="results__line">The number flatters it. These are the fixes, not the bugs, and 24 of the 25 diffs name the CVE in their own changelog text, so the model could read the answer. It also ran on DeepSeek, not the GPT-5.4 mini this demo uses. On my synthetic benchmark, about 3 in 10 findings are wrong.</p>
        </div>
        <div class="frame frame--split fill span-6 start-7 results__frame" data-fx="painterly-landscape" data-fx-seed="23" data-visual>
          <div class="stage"><div class="at-rise fit" style="--fit-max:480px;--ax:max(32px, 50% - 240px);--ay:48px;--ay-sm:24px" data-ui-still>${EVAL_RUN}</div></div>
        </div>
      </div>
    </div>`;

const FAQ_ITEMS: [string, string][] = [
  ["Which model does the demo use?", "GPT-5.4 mini, through OpenAI. The evaluation above ran earlier on DeepSeek (deepseek-chat), so its numbers don&rsquo;t describe the deployed model."],
  ["Is it ready to review real code?", "No. It&rsquo;s a student project for learning multi-agent architecture. On the synthetic benchmark about 3 in 10 findings are wrong, and the real-world test above is too small and too easy to say more."],
  ["Which languages does the reviewer know best?", "Python. The rule checks and the syntax parsing are written for it; Go, TypeScript and Rust lean on the model with lighter rule support."],
  ["Does it review private pull requests?", "Not by link. Paste the output of git diff instead, up to 300 KB."],
  ["Is my pull request stored?", "A live review stays in memory for one hour, then it&rsquo;s dropped. The diff goes to OpenAI with data sharing on, so OpenAI may use it to train models: don&rsquo;t paste private code."],
  ["Can it comment on my pull requests?", "Yes, when you host it as a GitHub App with a webhook."],
  ["Why only one live review an hour?", "Each review makes several model calls, and the demo runs on a small free daily token allowance. The pre-run examples cost nothing, so they have no limit."],
];

export const FAQ = `
    <div class="wrap">
      <div class="grid">
        <div class="span-5 stack-4">
          <h2 id="questions-h">Questions</h2>
          <p>Something missing? The issue tracker is open, and I read every one.</p>
          <a class="link" href="${REPO_URL}/issues">Open an issue on GitHub</a>
          <div class="built-on">
            <p class="t-label muted">Built on</p>
            <ul class="built-on__row">
              <li><img data-icon="github" src="/assets/icons/github.svg" alt="GitHub" width="36" height="36" loading="lazy"></li>
              <li><img data-icon="openai" src="/assets/icons/openai.svg" alt="OpenAI" width="36" height="36" loading="lazy"></li>
              <li><img data-icon="python" src="/assets/icons/python.svg" alt="Python" width="36" height="36" loading="lazy"></li>
              <li><img data-icon="fastapi" src="/assets/icons/fastapi.svg" alt="FastAPI" width="36" height="36" loading="lazy"></li>
              <li><img data-icon="hugging-face" src="/assets/icons/hugging-face.svg" alt="Hugging Face" width="36" height="36" loading="lazy"></li>
            </ul>
          </div>
        </div>
        <div class="faq span-6 start-7">
          ${FAQ_ITEMS.map(([q, a]) => `<div class="faq__item"><h3>${q}</h3><p>${a}</p></div>`).join("")}
        </div>
      </div>
    </div>`;

export const ACTIONBAR = `<a class="btn btn--primary" href="#review">${MAIN_ACTION}</a>`;

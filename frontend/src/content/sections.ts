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
      <div class="nav__item"><a class="nav__link" href="#claude">Claude</a></div>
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
  curve: "curve",
  alt: "A pull request's diff passes the injection guard, goes to the security, logic and style agents at once, and their findings join in the arbitrator, which writes one ranked report.",
  input: { label: "Diff", icon: "github", sub: "From GitHub" },
  core: { label: "Guard", icon: "ui:shield" },
  lanes: [
    { label: "Security", icon: "ui:lock", done: true, sub: "16 rules, then the model" },
    { label: "Logic", icon: "ui:git-branch", done: true, sub: "AST checks, then the model" },
    { label: "Style", icon: "ui:pen-line", done: true, sub: "Lint rules, then the model" },
  ],
  output: { label: "Arbitrator", icon: "ui:git-merge", done: true, sub: "One ranked report" },
});

/* split-text-left on the dark band (the page's one inverse ground) */
export const AGENTS = `
    <div class="wrap">
      <div class="grid">
        <div class="span-5">
          <h2 id="agents-h">How the agents split a review</h2>
          <p class="t-lead split-copy">Security, logic and style each read the whole diff, rules first and the model second. A coordinator asks for evidence on shaky claims, and the arbitrator merges duplicates and ranks the rest.</p>
          <p class="split-fact">39 rule checks run before any model call.</p>
          <p class="split-copy">A finding the model invents has to get past a second tool check and the coordinator&rsquo;s questions. If nothing backs it, the report says so.</p>
          <a class="link" href="#pipeline">Follow a review stage by stage</a>
        </div>
        <div class="frame frame--split span-6 start-7" data-visual>
          <div class="dg" data-diagram><script type="application/json">${LANES}</script></div>
        </div>
      </div>
    </div>`;

/* pipeline: the architecture in depth. Every claim is read off the code: agents/base_agent.py (guard, ReAct loop,
   sandbox re-read), agents/coordinator.py (critiques, stopping rules), agents/arbitrator_agent.py (dedupe, same-line
   disagreements), confidence/scoring_engine.py (evidence tiers). */
const STAGES: { n: string; title: string; body: string; kind: string }[] = [
  {
    n: "01", title: "Guard", kind: "No model",
    body: "The diff is scanned for prompt-injection text first. A high-risk diff never reaches the model: it is flagged for a person instead. Otherwise the risky lines are neutralised and paths the repo&rsquo;s policy ignores are dropped.",
  },
  {
    n: "02", title: "Three agents, in parallel", kind: "Rules, tools, model",
    body: "Each agent plans the tools its slice of the diff needs, runs them, then asks the model with the tool output in hand. Suspicious claims trigger another tool, for up to three passes.",
  },
  {
    n: "03", title: "Coordinator", kind: "Model, with a fallback",
    body: "It reads every agent&rsquo;s findings and sends each one a targeted critique, such as asking security whether a line is reachable with attacker input. Agents re-run the tools the critique points at before they revise.",
  },
  {
    n: "04", title: "Arbitrator", kind: "No model",
    body: "Findings at the same file and line merge into one, keeping the most severe and best-evidenced, with a note when agents agreed. A same-line severity split between security and logic is kept as a disagreement.",
  },
  {
    n: "05", title: "Report", kind: "No model",
    body: "Each finding says where it came from: a rule, the model, or the model checked by a tool. The overall tier is high only when every top finding is backed by a rule or a tool. It is a label, not a probability.",
  },
];

const AGENT_CARDS: { name: string; icon: string; rules: string; finds: string; tools: string[] }[] = [
  {
    name: "Security", icon: "ui-lock", rules: "16 rules",
    finds: "SQL built from strings, shell=True, eval, hard-coded secrets, credentials in logs, requests without a timeout, weak auth checks.",
    tools: ["Dependency scan", "CVE lookup", "Secret scan", "Auth patterns", "Semgrep"],
  },
  {
    name: "Logic", icon: "ui-git-branch", rules: "AST checks",
    finds: "Changed behaviour callers rely on, unhandled errors, dead code and broken contracts, like the skipped override in the hero&rsquo;s requests review.",
    tools: ["AST summary", "Type info", "Test run", "Symbolic execution", "Dead-code check"],
  },
  {
    name: "Style", icon: "ui-pen-line", rules: "Lint rules",
    finds: "Naming, formatting and readability against the repo&rsquo;s own conventions, plus low-contrast colours and tiny type in frontend changes.",
    tools: ["Linter", "Formatter check", "Repo style guide", "Nearby code"],
  },
];

const MODES: [string, string, string][] = [
  ["Agents run as", "Celery tasks", "A thread pool, one process"],
  ["Shared context", "Redis", "In-memory Redis"],
  ["Audit log", "Postgres", "SQLite"],
  ["Coordinator rounds", "Up to 3, while a high-severity split is open", "1"],
  ["Semgrep", "On", "Off"],
];

export const PIPELINE = `
    <div class="wrap">
      <div class="grid">
        <div class="span-6">
          <p class="t-label pl-eyebrow">Inside a review</p>
          <h2 id="pipeline-h">Five stages, from diff to report</h2>
        </div>
        <p class="span-5 start-8 pl-lead">Three of the five stages never call a model. That is on purpose: the parts that decide what you see, what merges and how sure the report sounds are plain code you can read and test.</p>
      </div>

      <ol class="pl-steps">
        ${STAGES.map((s) => `<li class="pl-step"><div class="pl-step__top"><span class="pl-step__n">${s.n}</span><span class="pl-tag${s.kind === "No model" ? " is-det" : ""}">${s.kind}</span></div><h3>${s.title}</h3><p>${s.body}</p></li>`).join("")}
      </ol>

      <div class="pl-agents">
        ${AGENT_CARDS.map((a) => `<article class="pl-agent"><header><img src="/assets/icons/${a.icon}.svg" alt="" width="20" height="20"><h3>${a.name}</h3><span class="pl-agent__rules">${a.rules}</span></header><p class="pl-agent__label">Looks for</p><p>${a.finds}</p><p class="pl-agent__label">Tools it can call</p><ul>${a.tools.map((t) => `<li>${t}</li>`).join("")}</ul></article>`).join("")}
      </div>

      <div class="grid pl-modes">
        <div class="span-4">
          <h3>The full system and this demo</h3>
          <p>The repo&rsquo;s Docker Compose and Helm files run the whole design. The demo is cut down to fit a free Hugging Face Space.</p>
          <a class="link" href="${REPO_URL}/tree/main/src/prguard_ai/agents">Read the agent code</a>
        </div>
        <div class="span-7 start-6 pl-table" role="table" aria-label="Full system compared with the demo">
          <div class="pl-row pl-row--head" role="row"><span role="columnheader"></span><span role="columnheader">Full system</span><span role="columnheader">This demo</span></div>
          ${MODES.map(([k, full, demo]) => `<div class="pl-row" role="row"><span role="rowheader">${k}</span><span role="cell">${full}</span><span role="cell">${demo}</span></div>`).join("")}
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

/* the Claude run: the same pipeline on claude-opus-5-5, figures from the README's "Running on Claude" (smoke test, 2026-12-23) */
const CLAUDE_RUN = `
<div class="ui ui-panel ui-term" data-ui="terminal-run">
  <div class="ui-term__head">
    <span class="ui-dots" aria-hidden="true"><i></i><i></i><i></i></span>
    <span class="ui-term__title">sample_diff.txt</span>
    <span class="ui-meta">claude-opus-5-5</span>
    <span class="ui-spacer"></span>
  </div>
  <div class="ui-term__screen" data-term-screen>
    <div class="ui-term__track" data-term-track>
      <div class="ui-term__ln ui-term__cmd"><span class="ui-term__cwd">~</span><span class="ui-term__sig">$</span><span class="ui-term__typed" data-term-cmd>demo_full_pipeline.py</span></div>
      <div class="ui-term__ln ui-term__meter" data-term-out data-term-meter><span class="ui-term__bar" style="--p:1"><i></i></span><span class="ui-term__count" data-term-count>3 of 3 agents</span></div>
      <div class="ui-term__ln ui-term__log" data-term-out data-term-step><svg class="ui-term__tick" viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 8.4 2.8 2.8 6.2-6.4"/></svg><span class="ui-term__path">style</span><span class="ui-term__n">$0.019</span><span class="ui-term__t">8.4 s</span></div>
      <div class="ui-term__ln ui-term__log" data-term-out data-term-step><svg class="ui-term__tick" viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 8.4 2.8 2.8 6.2-6.4"/></svg><span class="ui-term__path">logic</span><span class="ui-term__n">$0.011</span><span class="ui-term__t">4.1 s</span></div>
      <div class="ui-term__ln ui-term__log" data-term-out data-term-step><svg class="ui-term__tick" viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 8.4 2.8 2.8 6.2-6.4"/></svg><span class="ui-term__path">security</span><span class="ui-term__n">$0.009</span><span class="ui-term__t">2.1 s</span></div>
      <div class="ui-term__ln ui-term__gap" data-term-out aria-hidden="true"></div>
      <div class="ui-term__ln ui-term__sum" data-term-out><span class="ui-term__key">Findings</span><span class="ui-term__val">5</span><span class="ui-term__dim">2 high, 3 low</span></div>
      <div class="ui-term__ln ui-term__sum" data-term-out><span class="ui-term__key">Agent cost</span><span class="ui-term__val">$0.040</span><span class="ui-term__dim">a 12-line diff</span></div>
      <div class="ui-term__ln ui-term__done" data-term-out data-term-done><span class="ui-term__ok"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4.5 8.3 2.4 2.4 4.6-5"/></svg></span><b>Done</b><span class="ui-term__dim">self-hosted, not the demo</span></div>
      <div class="ui-term__ln ui-term__cmd" data-term-next><span class="ui-term__cwd">~</span><span class="ui-term__sig">$</span><span class="ui-term__typed"></span><i class="ui-term__caret" aria-hidden="true"></i></div>
    </div>
  </div>
</div>`;

/* claude: the same split as the results, picture first, so the two runs read as a pair */
export const CLAUDE = `
    <div class="wrap">
      <div class="grid">
        <div class="frame frame--split fill span-6 results__frame" data-fx="painterly-landscape" data-fx-seed="41" data-visual>
          <div class="stage"><div class="at-rise fit" style="--fit-max:480px;--ax:max(32px, 50% - 240px);--ay:48px;--ay-sm:24px" data-ui-still>${CLAUDE_RUN}</div></div>
        </div>
        <div class="span-5 start-8">
          <h2 id="claude-h">It also runs on Claude</h2>
          <p class="t-lead split-copy">Set <code>LLM_PROVIDER=anthropic</code> and every agent calls Claude through Anthropic&rsquo;s SDK. Nothing else in the pipeline changes.</p>
          <p class="results__line">I smoke-tested the full pipeline on Claude Opus 5.5, at low effort, on the 12-line sample diff (last run December 23). All three agents, the coordinator and the arbitrator finished. The report had five findings: the inverted zero check that always divides by zero and the hardcoded API key at high, and three low notes.</p>
          <p class="results__line">The three agent calls took 14.6 seconds together and cost $0.040. Then I ran it on five merged security fixes from repositories it had never seen: Starlette, urllib3, aiohttp, Werkzeug and PyYAML. All five finished, for $0.39, and each time the security agent named the flaw the fix closes. Those are fix diffs, so it reads the patched code: this shows the pipeline works on new codebases, not a detection rate. The CVE numbers above have not been rerun on Claude, and the live demo still uses GPT-5.4 mini.</p>
        </div>
      </div>
    </div>`;

const FAQ_ITEMS: [string, string][] = [
  ["Which model does the demo use?", "GPT-5.4 mini, through OpenAI. The evaluation above ran earlier on DeepSeek (deepseek-chat), so its numbers don&rsquo;t describe the deployed model."],
  ["Can I run it on Claude?", "Yes. Set LLM_PROVIDER=anthropic, LLM_MODEL=claude-opus-5-5 and ANTHROPIC_API_KEY when you host it yourself. Effort replaces temperature, and costs are tracked at Claude&rsquo;s list prices, so the daily dollar caps apply."],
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
              <li><img data-icon="anthropic" src="/assets/icons/anthropic.svg" alt="Anthropic" width="36" height="36" loading="lazy"></li>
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

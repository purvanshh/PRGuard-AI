<div align="center">

# PRGuard AI

**A research-grade, multi-agent pull request reviewer: a student project about agent architecture.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Celery](https://img.shields.io/badge/Celery-5.x-37814A?logo=celery&logoColor=white)](https://docs.celeryq.dev)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-336791?logo=postgresql&logoColor=white)](https://postgresql.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/purvanshh/PRGuard-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/purvanshh/PRGuard-AI/actions)

<br>

**[▶ Watch the 30-second launch video](https://frontend-chi-three-97.vercel.app/#story)** &nbsp;·&nbsp; **[Try the live app](https://frontend-chi-three-97.vercel.app)** &nbsp;·&nbsp; [API status](https://purvanshh-prguard-ai.hf.space/api/status)

</div>

---

I built PRGuard AI to learn how a multi-agent system splits one job. Three agents read a pull request
for style, logic and security, each running rule-based checks and AST analysis before asking a model.
A coordinator questions their disagreements, and an arbitrator merges duplicate findings and labels
how much of the evidence is checkable. The interesting part is the architecture, not the reviewer's
accuracy: on its own synthetic benchmark about 3 in 10 findings are wrong, and the real-world test
below is too small and too easy to support a stronger claim (see [Evaluation](#evaluation)).

The webhook path is built the way a hosted service would be: Celery task queues with retries,
PostgreSQL audit logging, circuit breakers on model calls, Redis-backed token budgets, HMAC webhook
verification, replay protection, rate limiting, sandboxed repository clones and structured JSON logs
with OpenTelemetry traces. The public demo runs a cut-down version of it in one process (see
[Architecture](#architecture)).

---

## Live Demo

| | |
|---|---|
| **Web app** | [frontend-chi-three-97.vercel.app](https://frontend-chi-three-97.vercel.app): Next.js static export on Vercel |
| **API** | [purvanshh-prguard-ai.hf.space](https://purvanshh-prguard-ai.hf.space/api/status): FastAPI in a single Hugging Face Docker Space |
| **Launch video** | [frontend-chi-three-97.vercel.app/#story](https://frontend-chi-three-97.vercel.app/#story): 30 s, 1080p60, in the Story section of the app, with chapters |

The demo runs **GPT-5.4 mini** (OpenAI). It offers two things:

- **Pre-run examples.** Six reviews (five public pull requests and a diff with planted bugs) were run
  ahead of time through the same pipeline and model, with
  [`scripts/build_demos.py`](scripts/build_demos.py), and ship with the frontend. Opening one makes no
  server call and spends no tokens, so there is no limit on them.
- **One live review per hour per visitor**, for a public pull request link or a pasted `git diff` up to
  300 KB. Live reviews are kept in memory for one hour.

**Privacy warning.** The demo's OpenAI key has data sharing turned on, so OpenAI may use submitted diffs
to train its models. Don't paste private code; the page and the [privacy page](https://frontend-chi-three-97.vercel.app/privacy/)
say so too. To review private code, host your own copy with your own key.

**Capacity.** The Space caps model usage at 2M tokens a day (`GLOBAL_DAILY_TOKEN_LIMIT`). The public
pipeline makes four model calls per review (one per agent, plus the coordinator); the planted-bugs
sample used about 3,900 tokens in its three agent calls, and a larger pull request uses proportionally
more, up to the per-review cap. That is a few hundred small reviews a day at most, which is why the examples are
pre-run and live reviews are limited to one an hour.

What happens when you press **Run live review**:

1. The browser sends `POST /api/reviews` with `{"pr_url": ...}` or `{"diff": ...}`.
2. The API checks, in order, the per-IP rate limit, the diff size, and the client's daily token allowance, then queues a job and answers `202` with its id.
3. A thread pool fetches the diff from GitHub (skipped for pasted diffs) and runs the Security, Logic and Style agents in parallel. Each runs its rule checks and tools first, then the model.
4. The coordinator questions disagreements, and the arbitrator de-duplicates findings and assigns a confidence tier.
5. The frontend polls `GET /api/reviews/{id}` and renders each stage as it finishes, then the ranked report.

`GET /api/status` reports the model in use and whether an LLM key is configured. Without one, the agents
run only their rule-based passes and the report says so (for example "7 rule-based, 0 LLM-reasoned").

---

## Table of Contents

- [Live Demo](#live-demo)
- [Architecture](#architecture)
- [Example Output](#example-output)
- [Agent Breakdown](#agent-breakdown)
- [Confidence Scoring](#confidence-scoring)
- [Setup](#setup)
- [Deploy (Hugging Face + Vercel)](#deploy-hugging-face--vercel)
- [GitHub Webhook Configuration](#github-webhook-configuration)
- [Environment Variables](#environment-variables)
- [API Endpoints](#api-endpoints)
- [Repository Structure](#repository-structure)
- [Security](#security)
- [Evaluation](#evaluation)
- [Incidents](#incidents)
- [Known Limitations](#known-limitations)
- [Contributing](#contributing)
- [License](#license)

---

## Architecture

This is the full, webhook-driven design. It needs Celery workers, two Redis instances and PostgreSQL,
and it is what `docker compose up` runs. The [public demo](#what-the-demo-runs) does not run all of it.

```mermaid
flowchart TD
    GH["GitHub (PR opened / updated)"]
    GH -->|"POST /webhook"| FW

    subgraph FW["FastAPI Server"]
        direction LR
        HMAC["HMAC Sig\nVerification"] --> REPLAY["Replay\nProtection"]
        REPLAY --> TS["Timestamp\nValidation"]
        TS --> RL["Rate Limiter\n(repo + inst.)"]
        RL --> CLONE["Repo Cache\n& Sandbox"]
        CLONE --> IDX["ChromaDB\nIndexing"]
    end

    FW -->|"enqueue review_pr"| CQ

    subgraph CQ["Celery + Redis Task Queue"]
        direction TB
        ORCH["Orchestrator Task"] -->|"round 0 parallel run"| INIT["Style / Logic / Security Agents"]
        ORCH -->|"parallel run"| SEMGREP["Semgrep Scanner"]
        INIT -->|"store context"| REDIS[("Redis Context Store")]
        SEMGREP -->|"store findings"| REDIS
        REDIS -->|"refinement loop (rounds 1-3)"| REF["Refinement & Dialogue Pass"]
        REF -->|"stopping conditions check"| COORD["Coordinator Agent"]
        COORD -->|"if converged"| ARB["Confidence Arbitrator"]
    end

    ARB --> C1["PR Comment"]
    ARB --> C2["Inline Comments"]
    ARB --> C3["Audit Log (PostgreSQL)"]
```

The Semgrep scanner in the diagram is **off by default**: `PRGUARD_FLAG_SEMGREP_INTEGRATION=false` with a
0% rollout. It runs only when you turn the flag on.

### What the demo runs

The free Hugging Face Space can't host workers, a broker and a database, so the public API runs a cut-down
pipeline in one container ([`src/prguard_ai/api/pipeline.py`](src/prguard_ai/api/pipeline.py)):

| | Full system (webhook) | Public demo (Hugging Face Space) |
|---|---|---|
| Task execution | Celery workers, one queue per agent, retries | A thread pool inside the web process; Celery in eager mode |
| Shared state | Redis | fakeredis, in memory |
| Audit log | PostgreSQL | SQLite |
| Rounds | Round 0, then a refinement loop (rounds 1-3) until the coordinator's stopping conditions hold | One round: agents, coordinator notes, arbitrator |
| Semgrep | Optional, behind a feature flag | Off |
| Repository context | Clone, sandbox and ChromaDB index | None: the diff only |
| Output | PR comment, inline comments, audit row | JSON report in the web app |

---

## Example Output

The planted-bugs sample from the demo, reviewed by the public pipeline on GPT-5.4 mini (the full report
is the last entry in [`frontend/src/data/demos.json`](frontend/src/data/demos.json); model output varies
from run to run):

> **PRGuard AI Review**
>
> **Confidence:** High (10 rule-based, 6 LLM-reasoned, 7 verified by tool)
>
> - `HIGH` `app/users.py:4`: Hardcoded API key is embedded in source code (3 agents/findings corroborated this).
> - `HIGH` `app/users.py:7`: Concatenating `user_id` into the SQL query breaks parameterization and can enable SQL injection (2 agents/findings corroborated this).
> - `HIGH` `app/users.py:8`: SQL injection risk from concatenating untrusted `user_id` directly into the query string.
> - `HIGH` `app/users.py:11`: Command injection via `shell=True` with interpolated input (3 agents/findings corroborated this).
> - `HIGH` `app/users.py:12`: Command injection via shell invocation with untrusted `host` input.
> - `MEDIUM` `app/users.py:14`: `average()` divides by `len(xs)` without checking for an empty sequence.
> - `LOW` (4 more): missing docstrings, spacing, and the same division by zero rated as a denial-of-service risk.
>
> **Disagreement Summary:** No major disagreements detected between agents.

Two things this output shows honestly:

- **Corroboration works only on exact locations.** The Security and Logic agents both reported the SQL
  injection and the command injection, but one anchored each to the line before the other. The
  arbitrator merges findings on the same file and line, so the pairs at lines 7/8 and 11/12 stay
  separate. Merging nearby lines with matching messages is an open improvement.
- **No false disagreement.** Style reports only style problems, so it staying silent about an injection is
  not a disagreement. A disagreement is counted only when agents with overlapping scope (Security, Logic,
  Semgrep) rate the same line differently.

Medium and high-severity findings are additionally posted as inline comments on the specific diff lines (up to 10 per review) in webhook mode.

---

## Agent Breakdown

In webhook mode each agent runs as an independent Celery task on a dedicated queue with automatic retry (`autoretry_for=(Exception,)`, `retry_backoff=True`, `max_retries=1`) and a hard 5-minute task timeout.

### Style Agent

Checks for consistency with the repository's existing conventions using a two-pass approach:

| Pass | Method | What It Catches |
|------|--------|-----------------|
| Rule-based | Deterministic string matching | Tab indentation, lines exceeding 120 characters |
| LLM-guided | Prompt + ChromaDB code examples | Naming conventions, docstring consistency, file structure |

The agent retrieves semantically similar code from the repository's ChromaDB index to ground the LLM analysis in project-specific conventions.

### Logic Agent

Detects logical defects using AST analysis, pattern matching, and contextual LLM reasoning:

| Pass | Method | What It Catches |
|------|--------|-----------------|
| Rule-based | Pattern matching on added lines | Bare `except:` clauses, unresolved `TODO` markers |
| AST-informed | tree-sitter parse tree summary | Function structure, variable usage, control flow across Python, Go, TypeScript, and Rust |
| LLM-guided | Prompt + AST summary + context lines | Off-by-one errors, null dereferences, boundary conditions, unhandled exceptions |

The agent builds a per-file AST summary via `analysis/ast_parser.py` and provides it alongside surrounding diff context as structured input to the LLM.

### Security Agent

Detects vulnerabilities using pattern matching and security-focused LLM prompting:

| Pass | Method | What It Catches |
|------|--------|-----------------|
| Rule-based | Regex and string detection | `eval()`/`exec()` usage, SQL injection patterns, hardcoded secrets and API keys |
| LLM-guided | Security-specific prompt | Command injection, unsafe deserialization, privilege escalation, SSRF, path traversal |

Each rule-based detection function (`detect_sql_injection`, `detect_eval_usage`, `detect_hardcoded_secrets`) is independently exported and testable.

### Semgrep Scanner (optional, off by default)

When enabled, Semgrep runs as a fourth Celery chord task alongside the Style, Logic, and Security agents.
It is **disabled by default** (`PRGUARD_FLAG_SEMGREP_INTEGRATION=false`, rollout 0%) and never runs in the
public demo. Unlike the LLM-based agents, Semgrep is deterministic and needs no refinement rounds.

| Pass | Method | What It Catches |
|------|--------|-----------------|
| AST Pattern Matching | Semgrep OSS engine | `shell=True` in subprocess, unsafe `eval()`/`pickle`, hardcoded secrets, SQL injection patterns |
| Custom Rules | `rules/python/*.yaml` (test-first) | Project-specific anti-patterns (e.g., missing timeout on requests, credential logging) |
| Diff-Aware | `--baseline-ref origin/main` | Only scans changed files in PRs, keeping scan time < 60 seconds |

Semgrep findings count as deterministic evidence for the confidence tier (below) and are deduplicated
with model findings by file and line.

---

## Confidence Scoring

PRGuard reports a **tier** (High, Medium or Low), not a probability. The tier says how much of the
evidence behind the most serious findings can be checked, decided in
[`confidence/scoring_engine.py`](src/prguard_ai/confidence/scoring_engine.py):

| Tier | Rule |
|------|------|
| **High** | Every finding at the top severity was raised by a rule or Semgrep, verified by a tool against the source, or sits on a line a rule, Semgrep or a tool also flagged. A review with no findings is also High. |
| **Low** | A high-severity finding rests on model reasoning alone, or fewer than 1 in 5 findings are backed as above. |
| **Medium** | Everything else. |

Each finding also carries its `confidence_source` (`rule_based`, `semgrep`, `llm_reasoning`, `inferred`,
or a `+`-joined mix after merging) and a `verified` flag, and the report prints the counts, for example
"10 rule-based, 6 LLM-reasoned, 7 verified by tool".

The tiers are thresholds I chose, **not calibrated** against outcomes: nobody has checked that High-tier
findings are right more often by a known margin. The `overall_confidence` number in the JSON is only the
tier mapped to 0.9, 0.6 or 0.3 for sorting and metrics. The code also keeps per-finding source weights
(0.88 rule-based, 0.62 model, 0.9 Semgrep) to order findings inside an agent; those are hand-picked
constants too.

**Disagreement detection:** a disagreement is counted only when two agents with overlapping scope
(Security, Logic, Semgrep) flag the same file and line at different severities. Style is left out because
it judges a different kind of problem. In webhook mode an unresolved high-severity disagreement keeps the
refinement loop going for another round.

---

## Setup

### Prerequisites

- Python 3.11+
- Docker and Docker Compose
- A GitHub account with a repository to monitor
- An LLM API key: OpenAI (GPT-5.4 mini, the default), Anthropic Claude (`LLM_PROVIDER=anthropic`, see [Running on Claude](#running-on-claude)), or DeepSeek (`LLM_PROVIDER=deepseek`)

### Docker (Recommended)

```bash
git clone https://github.com/purvanshh/PRGuard-AI.git
cd PRGuard-AI

cp .env.example .env
# Edit .env with your credentials

docker compose up --build
```

This starts five containers:

| Container | Role | Port |
|-----------|------|------|
| `prguard-api` | FastAPI webhook server | 8000 |
| `prguard-worker` | Celery agent worker | — |
| `prguard-redis-data` | Redis data store (context, cache) | 6379 |
| `prguard-redis-broker` | Redis Celery broker and result backend | 6380 |
| `prguard-db` | PostgreSQL audit database | 5432 |

### Local Development

```bash
git clone https://github.com/purvanshh/PRGuard-AI.git
cd PRGuard-AI

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .

cp .env.example .env
# Edit .env with your credentials

# Start Redis and PostgreSQL
docker run -d -p 6379:6379 redis:7
docker run -d -p 5432:5432 \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=prguard \
  postgres:15-alpine

# Start the Celery worker
celery -A prguard_ai.task_queue.celery_app.celery_app worker \
  --loglevel=INFO --concurrency=1 \
  -Q style,logic,security,arbitrator,celery

# In a separate terminal, start the API server
python -m prguard_ai.main
```

The server runs on `http://localhost:8000`.

### Running Tests

```bash
pytest
```

The test suite enforces a minimum coverage threshold of 70%. 414 tests cover diff parsing, agent analysis, confidence scoring, evaluation infrastructure, model routing, scalability controls, evaluation label-leakage checks, distributed tracing, security hardening, human-in-the-loop review, circuit breaker behaviour, token budgeting, health checks, sanitization, repository caching, task registry, Celery task execution, Pydantic schemas, structured logging, tool executor (including all 14 per-agent tools), policy engine, feedback loop, prompt management, batch review scripts, the public web API, and the end-to-end pipeline. Current coverage is 79%.

---

### Running on Claude

PRGuard can run every agent on Claude through the official `anthropic` SDK. Set three variables in `.env`:

```bash
LLM_PROVIDER=anthropic
LLM_MODEL=claude-opus-5-5          # or claude-sonnet-5-5 / claude-haiku-5-5 for lower cost
ANTHROPIC_API_KEY=sk-ant-...
```

How the Claude path differs from the OpenAI one:

- **Thinking and effort.** Current Claude models think adaptively and do not accept `temperature`. `LLM_REASONING_EFFORT` becomes Claude's `effort` (`low`, `medium`, `high`, `xhigh`, `max`; `none` is treated as `low`). Thinking tokens count against `max_tokens`, so `LLM_REASONING_HEADROOM` is added to each agent's answer budget.
- **JSON output.** Claude has no `json_object` mode. The system prompt asks for JSON only, and the existing parser removes any Markdown fences.
- **Refusals.** On Opus 5.5, Sonnet 5.5 and Fable models, requests use server-side refusal fallbacks (`fallbacks: "default"`). If the whole chain still declines, the agent gets an empty result instead of an error.
- **Cost tracking.** With `LLM_INPUT_PRICE_PER_M` / `LLM_OUTPUT_PRICE_PER_M` left at `0`, PRGuard uses Claude's list prices (Opus 5.5: $4 / $20 per 1M tokens). `DAILY_LIMIT_USD` and `GLOBAL_DAILY_LIMIT_USD` therefore apply to real spend.
- **Health check.** `/health` checks the key by looking up the model, which is free, instead of sending a prompt.

**Smoke test, 2026-12-23**, with `claude-opus-5-5` at `low` effort on `fixtures/sample_diff.txt` (`LLM_PROVIDER=anthropic LLM_MODEL=claude-opus-5-5 python scripts/demo_full_pipeline.py --pr fixtures/sample_diff.txt`). The full pipeline completed: three agents, a coordinator critique round, and arbitration. It matches the first run on 2026-12-18 to within a second and a cent.

| Step | Time | Tokens in / out | Cost |
|------|------|-----------------|------|
| Style agent | 8.4 s | 754 / 785 | $0.019 |
| Logic agent | 4.1 s | 838 / 402 | $0.011 |
| Security agent | 2.1 s | 1,649 / 140 | $0.009 |
| Coordinator | ~8 s | 1,840 / 760 | $0.023 |

The final report had five findings and an overall confidence of 0.90. Two were high severity: the inverted `if new_value == 0` guard that divides by zero, and the hardcoded API key. Three were low: a whitespace-only line change, generic naming, and the dead branch that leaves `result` undefined. These timings and costs come from a 12-line diff. Real PRs send far more tokens, so measure on your own diffs before you set budgets. The public demo still runs GPT-5.4 mini.

#### New repositories on Claude

The CVE evaluation above uses CPython only, and the site's examples come from CPython, requests and Django. To check that the agents work on code they had not been tested on, I ran `scripts/batch_review.py --strip-changelog` on Opus 5.5 over five merged security fixes from five other projects (`dataset/new_repos_claude/`, with the manifest, raw results and per-call usage). After changelog stripping, none of the diffs mention a CVE in added lines.

| PR | Fix | Time | Cost | What the security agent said |
|----|-----|------|------|------------------------------|
| [Kludex/starlette#3832](https://github.com/Kludex/starlette/pull/3832) | Reject colon paths in StaticFiles on Windows | 17 s | $0.062 | Medium: before the fix, `lookup_path` accepted paths containing `:` on Windows, i.e. drive-qualified paths |
| [urllib3/urllib3#5029](https://github.com/urllib3/urllib3/pull/5029) | `is_ipaddress` detects non-standard IPv4 forms | 27 s | $0.077 | Medium: the old regex missed IPv4 forms that `socket` still connects to |
| [aio-libs/aiohttp#13897](https://github.com/aio-libs/aiohttp/pull/13897) | Normalize Content-Encoding case | 26 s | $0.088 | Low: the membership check ignored case but the stored value did not, in both the C and Python parsers |
| [pallets/werkzeug#3020](https://github.com/pallets/werkzeug/pull/3020) | Check debugger timeout consistently | 25 s | $0.070 | High: `check_pin_trust` ignored the failed-PIN counter; medium: off-by-one in the lockout |
| [yaml/pyyaml#1036](https://github.com/yaml/pyyaml/pull/1036) | Limit sexagesimal int construction | 29 s | $0.093 | Medium: unbounded sexagesimal (base-60) integers in attacker-controlled YAML; low: sexagesimal floats still split on every `:` with no limit |

All five reviews completed, 19 Claude calls in all, for $0.39. In each one the security agent named the flaw the fix closes, and on PyYAML it also pointed out the related float path the PR leaves alone. These are fix diffs, so the model sees the patched code and the tests. That makes this a check that the pipeline runs on unfamiliar codebases, not a detection rate. The logic agent also raised specific points, for example that the new urllib3 regex accepts out-of-range octets and that Werkzeug reads the failure counter without its lock. On aiohttp, though, its three findings were generic heuristics such as "potential None dereference", which are noise. The style agent filled PyYAML with 14 low notes, mostly missing docstrings.

## Deploy (Hugging Face + Vercel)

The repo ships a public web app: a Next.js frontend (`frontend/`, static export for Vercel) that calls
the FastAPI backend running as a single-container Hugging Face Docker Space. In that mode the backend
needs no Postgres, Redis or Celery workers: it uses SQLite, in-memory fakeredis and eager tasks, and
runs the three agents in a thread pool per review.

### 1. Backend on Hugging Face Spaces

```bash
hf auth login                                  # a token with write access
scripts/deploy_hf.sh <your-hf-user>/prguard-ai  # stages src/, prompts/, rules/ and uploads
```

Then in the Space's **Settings → Variables and secrets** add `OPENAI_API_KEY` (secret),
`PUBLIC_GITHUB_TOKEN` (secret, recommended; a token with no private-repo access) and `CORS_ORIGINS`
(your Vercel URL). The API lives at
`https://<your-hf-user>-prguard-ai.hf.space` (check `/api/status`). The Space image is
[`deploy/huggingface/Dockerfile`](deploy/huggingface/Dockerfile).

### 2. Frontend on Vercel

Import the repo in Vercel with **Root Directory** `frontend`, and set
`NEXT_PUBLIC_API_URL=https://<your-hf-user>-prguard-ai.hf.space`. Or from the CLI:

```bash
cd frontend && npx vercel --prod   # set NEXT_PUBLIC_API_URL when prompted or in the dashboard
```

### Run both locally

```bash
# backend (single-container mode, port 7860)
REDIS_MODE=memory CELERY_EAGER=true DATABASE_URL=sqlite+aiosqlite:///./prguard.db \
  PYTHONPATH=src uvicorn prguard_ai.main:app --port 7860
# frontend (http://localhost:3000)
cd frontend && npm install && NEXT_PUBLIC_API_URL=http://localhost:7860 npm run dev
```

---

## GitHub Webhook Configuration

1. Navigate to your repository **Settings** > **Webhooks** > **Add webhook**.

2. Configure the webhook:

   | Field | Value |
   |-------|-------|
   | Payload URL | `https://your-server.com/webhook` |
   | Content type | `application/json` |
   | Secret | Value of `GITHUB_WEBHOOK_SECRET` in your `.env` |
   | Events | Pull requests only |
   | Active | Enabled |

3. PRGuard AI processes these PR actions: `opened`, `synchronize`, `ready_for_review`.

4. For local development, expose your server with a tunnel:
   ```bash
   ngrok http 8000
   ```
   Use the generated HTTPS URL as the Payload URL.

### GitHub App Authentication (Optional)

PRGuard AI supports GitHub App authentication for fine-grained, installation-scoped permissions:

```env
GITHUB_APP_ID=your_app_id
GITHUB_APP_INSTALLATION_ID=your_installation_id
GITHUB_APP_PRIVATE_KEY=/path/to/private-key.pem
```

The client falls back to `GITHUB_TOKEN` if App credentials are not provided.

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENAI_API_KEY` | Yes | — | OpenAI API key (when `LLM_PROVIDER=openai`, the default) |
| `LLM_PROVIDER` | No | `openai` | `openai`, `anthropic` or `deepseek` |
| `ANTHROPIC_API_KEY` | With Claude | — | Anthropic API key (when `LLM_PROVIDER=anthropic`) |
| `LLM_MODEL` | No | `gpt-5.4-mini` | Model used by every agent |
| `LLM_REASONING_EFFORT` | No | `low` | GPT-5: `none`, `low`, `medium`, `high`. Claude: `low`, `medium`, `high`, `xhigh`, `max` |
| `DEEPSEEK_API_KEY` | No | — | Only when `LLM_PROVIDER=deepseek` |
| `GITHUB_TOKEN` | Webhook mode | — | Repository credential for webhook reviews (diff fetch, review comments). Never used for anonymous public-API requests |
| `PUBLIC_GITHUB_TOKEN` | Recommended | — | Token used only for public-API PR fetches (60 → 5,000 calls/hour). Give it no private-repository access |
| `TRUSTED_PROXIES` | Behind a proxy | — | Comma-separated proxy IPs/CIDRs allowed to set `X-Forwarded-For` (with `TRUST_PROXY_HEADERS=true`) |
| `PUBLIC_DAILY_TOKENS_PER_IP` | No | `600000` | Estimated daily LLM token allowance per client on the public API |
| `GITHUB_WEBHOOK_SECRET` | For webhooks | — | HMAC-SHA256 secret; when empty, `/webhook` refuses every delivery |
| `PUBLIC_API_ENABLED` | No | `true` | Enables `/api/reviews` for the web frontend |
| `CORS_ORIGINS` | No | `http://localhost:3000` | Comma-separated frontend origins |
| `CORS_ORIGIN_REGEX` | No | `https://.*\.vercel\.app` | Extra allowed origins (Vercel previews) |
| `PUBLIC_REVIEWS_PER_HOUR` | No | `1` | Live public reviews per client IP per hour (the site's examples are pre-run) |
| `PUBLIC_MAX_DIFF_BYTES` | No | `300000` | Largest diff the public API accepts |
| `GLOBAL_DAILY_LIMIT_USD` | No | `10.0` | Hard cap on total LLM spend per day (only matters when prices are set) |
| `GLOBAL_DAILY_TOKEN_LIMIT` | No | `2000000` | Hard cap on total LLM tokens per day; keep it under your OpenAI data-sharing free allowance (`0` = off) |
| `LLM_INPUT_PRICE_PER_M` / `LLM_OUTPUT_PRICE_PER_M` | No | `0` | USD per 1M tokens for cost tracking; 0 for free data-sharing usage (Claude models then use their list prices) |
| `REDIS_URL` | No | `redis://redis:6379/0` | Redis connection URL |
| `DATABASE_URL` | No | `postgresql+asyncpg://postgres:postgres@localhost:5432/prguard` | PostgreSQL connection URL |
| `CHROMA_PERSIST_DIR` | No | `.chroma` | ChromaDB vector index persistence directory |
| `REDIS_FALLBACK_TO_MEMORY` | No | `false` | Allow in-memory Redis fallback (for local development only) |
| `REPO_CACHE_DIR` | No | `.repo_cache` | Directory for persistent shallow repository clones |
| `REPO_CACHE_MAX_SIZE_GB` | No | `10.0` | Maximum repository cache size before LRU eviction |
| `MAX_FILES_PER_PR` | No | `50` | Maximum number of files analyzed per pull request |
| `DAILY_LIMIT_USD` | No | `5.0` | Daily LLM spend limit in USD |
| `MAX_TOKENS_PER_PR` | No | `400000` | Maximum tokens (prompt + completion) per review |
| `LLM_CIRCUIT_FAIL_MAX` | No | `5` | Failure threshold before the LLM circuit breaker opens |
| `LLM_CIRCUIT_RESET_TIMEOUT` | No | `60` | Seconds before the circuit breaker attempts recovery |
| `PRGUARD_OFFLINE_MODE` | No | `false` | Disable external calls for offline testing |
| `GITHUB_APP_ID` | No | — | GitHub App ID |
| `GITHUB_APP_INSTALLATION_ID` | No | — | GitHub App installation ID |
| `GITHUB_APP_PRIVATE_KEY` | No | — | PEM private key string or file path |
| `ADMIN_TOKEN` | For `/config` | — (no default) | Bearer token for the `/config` admin endpoint. When unset, `/config` is disabled and answers 503 |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | No | `http://localhost:4317` | OpenTelemetry OTLP collector endpoint |
| `PRGUARD_FLAG_SEMGREP_INTEGRATION` | No | `false` | Master feature flag for the Semgrep integration |
| `PRGUARD_FLAG_SEMGREP_INTEGRATION_ROLLOUT_PERCENT` | No | `0` | Per-repo gradual rollout (0–100). E.g., `10` means 10% of repos get scanned |
| `SEMGREP_BINARY` | No | `semgrep` | Semgrep binary path/name used by the scanner |
| `SEMGREP_CONFIGS` | No | `p/owasp-top-ten` | Comma-separated Semgrep configs/rulesets |
| `SEMGREP_TIMEOUT_SECONDS` | No | `90` | Max execution time for a Semgrep scan per PR |
| `SEMGREP_MAX_TARGET_BYTES` | No | `2000000` | Skip files larger than this many bytes during a scan |
| `SEMGREP_BASELINE_REF` | No | `origin/main` | Git ref for diff-aware (PR-time) scanning |
| `SEMGREP_PERSIST_LOGS` | No | `true` | Persist each Semgrep run to `agent_logs` for historical FP tracking |
| `PRGUARD_FLAG_SEMGREP_AUTOFIX` | No | `false` | Enable applying + pushing Semgrep autofix commits to PR branches |

*Required unless GitHub App authentication is configured.*

Reference: [`.env.example`](.env.example)

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/webhook` | GitHub webhook receiver: HMAC-verified, replay-protected |
| `GET` | `/review/{pr_id}` | Retrieve agent outputs and analysis trace for a given PR |
| `GET` | `/health` | Aggregated dependency health check |
| `GET` | `/health/ready` | Kubernetes readiness probe |
| `GET` | `/health/live` | Kubernetes liveness probe |
| `GET` | `/metrics` | Prometheus metrics endpoint |
| `GET` | `/api/status` | Public: model, limits, configuration status |
| `POST` | `/api/reviews` | Public: start a review from `{"pr_url": ...}` or `{"diff": ...}`; returns a job |
| `GET` | `/api/reviews/{id}` | Public: poll a job's stage-by-stage progress and final report |
| `GET` | `/config` | Admin-only configuration view (bearer token required) |
| `WS` | `/stream/{pr_id}` | WebSocket stream for live agent progress events |

---

## Repository Structure

```
prguard-ai/
├── src/
│   └── prguard_ai/
│       ├── agents/          # Style, Logic, Security, Coordinator, Arbitrator agents and their tool executor
│       ├── analysis/        # Diff parsing, tree-sitter AST analysis, repo cache, sandbox, ChromaDB indexing
│       ├── api/             # Public web API (/api/reviews) and the single-process review pipeline
│       ├── confidence/      # Weighted confidence scoring engine
│       ├── config/          # Pydantic Settings with environment-driven configuration
│       ├── cost/            # LLM budget manager and token tracking
│       ├── dashboard/       # Optional human-review web dashboard
│       ├── db/              # SQLAlchemy models and async session
│       ├── evaluation/      # Evaluator, benchmark dataset tooling, online feedback signals
│       ├── gh_client/       # Webhook server, GitHub API client, App authentication
│       ├── llm/             # LLM client (OpenAI-compatible and Claude), model router, token budgeting
│       ├── observability/   # Structured JSON logging, OpenTelemetry tracing, Prometheus metrics, event streaming
│       ├── policy/          # Per-repository review policy engine
│       ├── reliability/     # Circuit breaker implementation
│       ├── schemas/         # Pydantic models (AgentOutput, Issue, PullRequestReport, ReviewContext)
│       ├── security/        # Rate limiting, prompt-injection guards, secret redaction
│       ├── semgrep/         # Semgrep scanner, result parser, rule weights, autofix
│       └── task_queue/      # Celery app, orchestrator, task definitions, task registry, Redis client
├── frontend/                # Next.js web app: review app, Story section with the launch video (Vercel)
├── alembic/                 # Database migration environment and revisions
├── dataset/                 # Real CVE-fix pull requests used for evaluation
├── deploy/                  # Production Compose, Prometheus, Grafana, Alertmanager, Hugging Face Space image
├── docs/                    # Architecture, ADRs, runbook, SLOs, example reviews
├── fixtures/                # Test fixtures and sample diff data
├── helm/                    # Helm chart for Kubernetes
├── prompts/                 # Agent prompt templates
├── rules/                   # Custom Semgrep rules (Python, JavaScript, Go, Rust)
├── scripts/                 # Demo, evaluation, benchmark and deploy scripts
├── terraform/               # Infrastructure as code
├── tests/                   # Unit and integration test suite (414 tests, 79% coverage)
├── .github/workflows/       # GitHub Actions CI pipeline
├── Dockerfile               # Python 3.11-slim container image
├── docker-compose.yml       # Multi-service orchestration (API, worker, Redis, PostgreSQL)
├── pyproject.toml           # Project metadata and packaging configuration
├── requirements.txt         # Python runtime dependencies
└── .env.example             # Environment variable reference template
```

---

## Security

- **HMAC-SHA256 verification** on every incoming webhook payload
- **Replay protection** via `X-GitHub-Delivery` deduplication backed by Redis with a 5-minute TTL
- **Timestamp validation** rejecting payloads older than 2 minutes
- **Payload size limit** of 5 MB enforced at the HTTP layer
- **Rate limiting** applied per repository and per GitHub App installation
- **Global concurrency control** preventing worker queue saturation
- **Sandboxed repository clones** with guaranteed cleanup on completion
- **LLM output sanitization**: HTML escaping, non-printable character stripping, and per-agent issue caps
- **Secrets never logged**: structured logging masks all sensitive configuration values
- **No default admin credential**: `/config` stays disabled (503) until `ADMIN_TOKEN` is set, and the token is compared in constant time

---

## Evaluation

Read these numbers as a sanity check on a student project, not as evidence that PRGuard catches
vulnerabilities before they merge.

### Synthetic Benchmark (200 fixtures, CI/regression)

| Metric | Value |
|--------|-------|
| Precision | 0.71 |
| Recall | 0.96 |
| F1 | 0.82 |

This is the closest number to what a user sees: high recall, and about **3 in 10 findings wrong**.

### Real-World CVE Evaluation (50 PRs, python/cpython)

50 merged pull requests from `python/cpython`, found through GitHub search: 25 that fix a CVE or
security issue and 25 that don't. **I labelled them myself** from the CVE descriptions and commit
messages; nobody else checked the labels. The run used DeepSeek (`deepseek-chat`), **not the GPT-5.4 mini
the demo runs**, so these numbers don't describe the deployed model.

Scoring is per pull request: a vulnerable PR counts as a hit when the Security agent raises *any* finding,
with no check that the finding points at the CVE's file or line.

| | Batch 1 (10 PRs) | Batch 2 (40 PRs) | Combined (50) |
|---|---|---|---|
| True Positives | 6 | 17 | 23 |
| False Positives | 1 | 1 | 2 |
| False Negatives | 2 | 0 | 2 |
| True Negatives | 1 | 22 | 23 |
| **Precision** | 0.86 | 0.94 | **0.92** (95% CI 0.75-0.98) |
| **Recall** | 0.75 | 1.00 | **0.92** (95% CI 0.75-0.98) |
| **F1** | 0.80 | 0.97 | **0.92** |

Intervals are 95% Wilson intervals. With 25 positives and 25 negatives, the true precision and recall
could each be anywhere from about 0.75 to 0.98.

**Why the 0.92 overstates the system:**

- **Label leakage.** These are the fix PRs, and CPython fixes ship a `Misc/NEWS.d` changelog entry. In 24 of
  the 25 vulnerable PRs, the diff's added lines mention "CVE", "security" or "vulnerab…", against 5 of the
  25 safe ones. The PR title never reached the model, but this text did, so the run largely measures
  whether the model can read the answer. `batch_review.py --strip-changelog` removes changelog files;
  that brings the leak down to 9 of 25 (the rest are CVE mentions in code comments and tests). I haven't
  re-run the evaluation on stripped diffs yet.
- **The wrong task.** Flagging a security concern in the PR that *fixes* a bug is not catching the bug
  before it merges, which is what a reviewer is for. A fair test would review the vulnerable code, for
  example the parent commit of each fix.
- **Easy and small.** One repository, one language, and 50 PRs. The real-world F1 beating the synthetic
  F1 doesn't show the system generalizes; the real set is smaller and, with the leak, easier.

**Errors:** the 2 false positives are one per batch: PR 115164 (XML parser test fixes, flagged for XML bomb
/ XXE) and PR 100373 (flagged a DER certificate concern that isn't CVE-tagged). The 2 false negatives in
batch 1 (PRs 146026 and 146027) came back as empty model responses during a fast batch run; retry with
backoff at the model-call level is a known gap.

### Running Evaluation

```bash
# Synthetic benchmark
python -m prguard_ai.evaluation.evaluator --dataset src/prguard_ai/evaluation/dataset/

# Scrape and review CVE PRs (requires DEEPSEEK_API_KEY + gh CLI)
python scripts/scrape_cve_prs.py --repos python/cpython --total 40 --out dataset/real_cve_prs_batch2
python scripts/batch_review.py --input dataset/real_cve_prs_batch2 --parallel 4 \
  --output dataset/real_cve_prs_batch2/results.json --strip-changelog   # drop NEWS entries that leak the label

# Generate labels template and evaluate one batch
python scripts/generate_labels_template.py --results dataset/real_cve_prs_batch2/results.json --manifest dataset/real_cve_prs_batch2/manifest.json --output dataset/real_cve_prs_batch2/labels.jsonl
python scripts/analyze_real_results.py --labels dataset/real_cve_prs_batch2/labels.jsonl --results dataset/real_cve_prs_batch2/results.json

# Both batches together, with true negatives, 95% intervals and the leakage counts
python scripts/analyze_real_results.py --combined
```

---

## Incidents

Both happened while running the evaluation batches, not in a hosted deployment.

### The Batch Review That Vanished

Running 40 PRs through the pipeline was supposed to be automated. Instead it was 3 AM, two terminals deep, chasing a process that refused to finish.

**What happened:** The batch review script launched 4 parallel workers. 20 minutes later — no output, no errors, no results file. `ps aux` showed nothing. The process had been silently killed. No crash log, no traceback, nothing.

**Root cause chain:**
1. The `ThreadPoolExecutor` context manager exits on any unhandled exception in a worker thread
2. The security agent's `_parse_llm_issues` calls `json.loads()` on the LLM response
3. DeepSeek occasionally truncates its JSON mid-string (one response ended with `"Unlimited chunked trailer` — no closing quote, no closing brace)
4. `json.JSONDecodeError` propagated uncaught out of the worker thread
5. The `with ThreadPoolExecutor() as pool:` block killed the remaining workers on exit
6. No `try/except` around the parse call, no `finally:` block to flush partial results

**The fix that held:**
- Wrapped `json.loads()` in a `try/except` that records the raw response for debugging instead of crashing
- Changed from writing results once at the end to saving after every completed PR (incremental checkpoint)
- Added `--resume` flag that skips already-completed PRs by reading the partial results file

**The detail that still bothers me:** The `TokenBudget.used` property returned 0 for every single one of the 40 PRs. The token counter was wired up — `LLMClient.__init__` accepts a `token_budget` parameter, `generate()` calls `check_and_consume()` before every API call — but the agents construct their own `LLMClient` internally instead of using the one passed in. So the `token_budget` the batch runner creates never gets wired to anything. The evaluation report shows "Total tokens: 0" — a useless number. I left this unfixed because fixing it means refactoring three agent constructors to forward the client, and the token tracking doesn't affect correctness. It just means I can't answer "how many tokens did 40 PRs cost?" without running the billing report instead.

### The "suspicious LLM response for PR None" Warning

Every PR that went through tripped a log line: `Style agent: suspicious LLM response for PR None — possible prompt injection`.

The `pr_id` was `None` because the prompt injection detector reads the PR number from the review context, and the batch runner passes the diff text directly to agents without building a `ReviewContext` first. The injection detector worked exactly as coded — it just got `None` for the PR number and flagged it anyway. No actual injection, just noisy logs that eroded trust in the monitoring.

**Lesson:** When you have 6 monitoring signals all firing at once, you stop believing any of them. Fewer, quieter, meaningful alerts beat a dashboard full of red.

---

## Known Limitations

PRGuard AI is a research-grade student project with the following known gaps:

- **Rule-based detectors are shallow**: Pattern-matched detections (`detect_off_by_one`, `detect_none_dereference`, etc.) use simple regex heuristics that produce false positives on complex code. They are a complement to the LLM, not a replacement for static analysis tools like Semgrep or CodeQL.
- **LLM cost and latency**: In webhook mode a review makes 12+ model calls (3 agents x up to 3 refinement rounds, plus coordinator and arbitrator); the public demo's single round makes about 4. The circuit breaker and token budgets prevent runaway cost, but when they trip an agent skips its model pass (the report shows it as rule-based only).
- **Multi-language support is uneven**: AST parsing and rule detectors are Python-heavy. Go, TypeScript, Rust, and other languages rely almost entirely on the LLM pass without strong static checks.
- **No incremental analysis**: Every PR is fully re-analysed; there is no diff-aware caching of file-level analysis results across sequential PRs.
- **Chunked PR analysis is not yet implemented**: For PRs exceeding 50 files or 5000 lines, the system truncates rather than chunking and merging.
- **CVE lookup is a stub**: `cve_lookup` shells out to `pip-audit` when `requirements.txt` is present; it does not query the GitHub Advisory Database or NVD directly.
- **Secret scanning is regex-only**: `secret_scan` uses hand-written regex patterns with no entropy analysis or pre-commit hook integration. It will miss obfuscated or structured secrets like JWT tokens with low entropy.
- **Symbolic execution is path-counting, not constraint solving**: `symbolic_execute` enumerates AST branches but does not solve path constraints; it cannot prove reachability or detect contradictions.
- **Confidence tiers are uncalibrated**: the High/Medium/Low thresholds and the per-source weights are hand-picked; they describe how checkable the evidence is, not how likely a finding is to be right.
- **Deduplication is location-exact**: two agents reporting the same bug one line apart produce two findings.
- **The demo is not the full system**: see [What the demo runs](#what-the-demo-runs).

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines, branching conventions, and pull request requirements.

---

## License

[MIT](LICENSE)

---

<div align="center">

Built by [Purvansh Sahu](https://github.com/purvanshh) &nbsp;|&nbsp; 4th Year CS at Scaler School of Technology + BITS Pilani &nbsp;|&nbsp; ML Research Intern at IIT Madras

LLM backend: OpenAI GPT-5.4 mini (Claude supported via `LLM_PROVIDER=anthropic`, DeepSeek via `LLM_PROVIDER=deepseek`)

</div>

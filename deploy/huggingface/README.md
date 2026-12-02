---
title: PRGuard AI
emoji: 🛡️
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Multi-agent pull request reviewer API
---

# PRGuard AI — backend

API for the PRGuard AI web app. Three agents (security, logic, style) review a
GitHub pull request or a pasted unified diff; a coordinator and an arbitrator
merge their findings into one report.

- `GET  /api/status` — model and limits
- `POST /api/reviews` — `{"pr_url": "https://github.com/o/r/pull/1"}` or `{"diff": "..."}`
- `GET  /api/reviews/{id}` — poll progress and the final report
- `GET  /docs` — OpenAPI

Configure in **Settings → Variables and secrets**:

| Name | Kind | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | secret | required |
| `PUBLIC_GITHUB_TOKEN` | secret | recommended (5,000 vs 60 GitHub API calls/hour). Use a token with no private-repo access |
| `CORS_ORIGINS` | variable | your Vercel URL, e.g. `https://prguard.vercel.app` |
| `GLOBAL_DAILY_TOKEN_LIMIT` | variable | daily token cap, keep it under your free data-sharing allowance (default 2,000,000) |
| `PUBLIC_REVIEWS_PER_HOUR` | variable | live reviews per IP per hour (default 1; the site's examples are pre-run and cost nothing) |

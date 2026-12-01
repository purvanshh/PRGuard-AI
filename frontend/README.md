# PRGuard AI — web app

The public site for PRGuard AI: a landing page with the live reviewer built in. Paste a GitHub pull
request link or a diff, watch the security, logic and style agents run, and read the ranked report.

- Next.js 16, static export (`output: "export"`), so Vercel serves plain files from `out/`.
- The page markup and motion come from the design kit in `public/assets` (system.css, UI fragments,
  diagrams, the marquee moment); the reviewer (`src/components/ReviewApp.tsx`) is the one React island.
- It talks to the backend's public API: `POST /api/reviews`, `GET /api/reviews/{id}`.

## Develop

```bash
npm install
NEXT_PUBLIC_API_URL=http://localhost:7860 npm run dev
```

## Deploy on Vercel

Root Directory `frontend`, framework Next.js, env `NEXT_PUBLIC_API_URL` = your Hugging Face Space URL
(e.g. `https://you-prguard-ai.hf.space`). Add the Vercel domain to the Space's `CORS_ORIGINS`
(`*.vercel.app` preview URLs are allowed by default).

`src/data/sample-review.json` is a real review of psf/requests#6710, shown before a visitor runs one.

<p align="center"><img src="docs/banner.svg" alt="Marketing Agents" width="100%"></p>

<p align="center">
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="typescript" src="https://img.shields.io/badge/TypeScript-React%20%2B%20Vite-3178C6?logo=typescript&logoColor=white">
  <img alt="fastapi" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="claude" src="https://img.shields.io/badge/Claude-vision%20%2B%20copy-D97757">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-blue">
</p>

A company adds **product photos and facts** once. The agents read the photos with Claude vision, then write
**social posts, product descriptions and SEO copy, email campaigns, and Google and Meta ad copy**, and build
**branded post graphics from the company's own photos**. A person reviews everything; only approved assets can be exported.

Every company is its own workspace: its own brand kit, photos, outputs, database and API key.

<p align="center">
  <img src="docs/app-review.png" width="48%" alt="Review screen">
  <img src="docs/app-products.png" width="48%" alt="Products screen">
</p>
<p align="center">
  <img src="docs/sample-instagram.png" width="32%" alt="Instagram graphic">
  <img src="docs/sample-linkedin.png" width="64%" alt="LinkedIn graphic">
</p>
<sub>Graphics are real renderer output on synthetic sample photos of a fictional brand (Lumen &amp; Oak). The headline text in these two images is placeholder copy, not model output.</sub>

## How it works

```mermaid
flowchart LR
  A[Product facts + photos]:::in --> B[Sanitize upload<br/>strip EXIF, re-encode]:::sec
  B --> C[Claude vision<br/>per-photo analysis, cached]:::llm
  C --> D{4 agents in parallel}:::llm
  D --> S[Social]:::llm
  D --> E[SEO]:::llm
  D --> M[Email]:::llm
  D --> G[Ads]:::llm
  S & E & M & G --> R[Rule check + repair loop<br/>limits, banned words, risky claims]:::chk
  R --> F[Claim check<br/>unsupported facts flagged]:::chk
  F --> T[Graphics from templates<br/>real photo + brand colors]:::out
  T --> H[Human review<br/>approve / revise / reject]:::hum
  H --> X[Export approved only]:::out
  classDef in fill:#dbeafe,stroke:#2563eb,color:#111
  classDef sec fill:#ede9fe,stroke:#7c3aed,color:#111
  classDef llm fill:#ffedd5,stroke:#ea580c,color:#111
  classDef chk fill:#fef3c7,stroke:#d97706,color:#111
  classDef out fill:#dcfce7,stroke:#16a34a,color:#111
  classDef hum fill:#fce7f3,stroke:#db2777,color:#111
```

- **No image generation.** Claude reads images but does not create them. Graphics are composed with Pillow from the customer's real photo, brand colors, logo and the agent's headline, so what is shown is what the product really looks like.
- **Rules are code, not hope.** Platform limits, banned words and risky claims are checked in Python. A failing draft is sent back to the model with the exact violations (up to 3 attempts); anything still failing is shown to the reviewer as a flag.
- **Facts are checked.** A second pass flags claims the product data does not support (specific numbers, awards, discounts...). Companies list provable facts under *approved claims*.
- **Emails get the legal footer from code**: unsubscribe placeholder, postal address and disclaimer.

## Run it (VS Code terminal)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # then edit .env: add ANTHROPIC_API_KEY and a long random ADMIN_API_KEY
.venv/bin/python -m pytest -q
```

Start the server (the web app is already built into the repo):

```bash
.venv/bin/marketing-agent serve        # http://127.0.0.1:8000
```

Create a company (keep the key it prints, it is shown once):

```bash
curl -s -X POST http://127.0.0.1:8000/admin/companies \
  -H "X-Admin-Key: $ADMIN_API_KEY" -H "Content-Type: application/json" \
  -d "{\"company_id\":\"lumen-oak\",\"brand\":$(cat examples/lumen-oak/brand.json)}"
```

Open <http://127.0.0.1:8000>, connect with the company id and key, add a product with photos, press **Generate**, then review.

Prefer the terminal only? `marketing-agent --help` covers `init-company`, `add-product`, `generate`, `review`, `approve`, `revise`, `export`.

### Frontend development

```bash
cd web && npm install
npm run dev          # http://localhost:5173, proxies the API on :8000
npm run typecheck    # strict TypeScript
npm run build        # writes into src/market_agents/static/app (commit it)
```

## Project layout

```
src/market_agents/   Python backend
  workspace.py       per-company folders, hashed keys, sanitized uploads
  vision.py          Claude vision analysis (cached per photo)
  agents.py          social / SEO / email / ads + rule checks + repair loop
  compliance.py      banned words, risky claims, LLM claim check
  graphics.py        Pillow templates (Instagram 1080x1080, LinkedIn 1200x627, X 1600x900)
  pipeline.py        parallel run, persistence, per-agent failure isolation
  review.py          approve / reject / revise / export, audit log
  api.py  cli.py     FastAPI service and command line
web/src/             TypeScript React app (strict mode)
tests/               74 tests, fake LLM, no network
docs/SECURITY.md     what is built in and what is NOT done
```

## What has and has not been verified

- **Verified here:** 74 backend tests (isolation, upload sanitizing, rule checks, repair loop, approvals, export, API auth), ruff, strict `tsc`, the production build, and a scripted browser run through the whole app (login, product + photo upload, generate, review, flagged-approval gate, revise, reject, bulk approve, export, brand, activity, mobile width). Those runs use a **fake LLM**.
- **Not verified:** any live call to Claude. Copy quality, the claim checker's accuracy and vision quality on real photos still need a run with your API key. All 10 output schemas do build for the Claude client with `method="json_schema"`. If a live call complains about structured output, try `STRUCTURED_METHOD=function_calling` in `.env`.
- **Not verified:** the Docker build.
- Read `docs/SECURITY.md` before using real client material.

## Limits and next steps

Photos with a very busy bottom area can make the headline harder to read (the gradient helps but is not magic). Non-Latin scripts need a brand font file, since the default system fonts may lack glyphs. Next: per-user accounts and roles, a job queue, scheduling and publishing to the platforms, A/B performance feedback.

MIT licensed.

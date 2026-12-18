# Security notes

This project handles other companies' brand assets and product photos, so the defaults lean strict. It is a
solid base for a product, **not** a finished, audited SaaS. Read "What is not done" before onboarding a real client.

## What is built in

| Area | What the code does |
|---|---|
| Tenant isolation | Each company has its own folder and its own SQLite file. No query can reach another company's rows because they are in a different database. Company and product ids are validated (`^[a-z0-9][a-z0-9-]{1,39}$`) and every path is checked to stay inside the workspace root. Tests cover cross-tenant reads. |
| Authentication | One API key per company (`mk_...`, 256-bit random). Only its SHA-256 is stored; comparison uses `hmac.compare_digest`. Wrong key and unknown company return the same `403`, so company names cannot be probed. Creating companies needs a separate `X-Admin-Key`; with `ADMIN_API_KEY` unset the admin API is disabled. Keys can be rotated. |
| Uploads | Only JPEG/PNG/WEBP, size-capped, pixel-capped, per-product count cap. Every upload is decoded and **re-encoded**, which removes EXIF and GPS data and any payload appended to the file. Stored filenames are content hashes, never client-supplied names, and image reads are allow-listed against the product's own list. |
| Prompt injection | Company text and text visible in photos are passed to the model as JSON data inside tagged blocks (closing tags are escaped) and the system prompt says to treat them as data. The model has no tools, so the worst outcome is bad copy, and every asset still passes rule checks, a claim check and a human approval. |
| Brand safety | Banned words, risky claims ("guaranteed", "clinically proven", "100%"...) unless listed as approved claims, platform length limits, and an LLM pass that flags factual claims not supported by the product data. Violations that survive the repair loop are shown as flags, never hidden. |
| Human approval | Nothing is exported unless approved. Flagged assets need an explicit acknowledgement, which is written to the audit log with the flags. |
| Audit log | Approvals, rejections, revisions, brand and product changes, exports and run results are recorded per company. |
| Browser app | The API key is kept in `sessionStorage` (cleared when the tab closes). All generated text is rendered through React, which escapes it; there is no `dangerouslySetInnerHTML`. |

## What is NOT done (do this before real clients)

1. **Data leaves your machine.** Product text and photos are sent to Anthropic for every run. Use an organization
   agreement with the retention terms your clients need, and tell clients this plainly.
2. **TLS and a reverse proxy.** The dev server speaks plain HTTP on localhost. Put it behind HTTPS.
3. **Rate limiting and cost caps.** Runs cost real money. Add per-company quotas and request limits.
4. **User accounts.** There is one shared key per company and a free-text reviewer name. For real use add SSO or
   per-user logins and roles (editor, approver, admin), so approvals are tied to verified people.
5. **Secrets management and backups.** Keys live in `.env`; workspaces are plain files. Use a secret manager,
   encrypted storage and tested backups.
6. **Scaling.** SQLite and background tasks inside the web process suit one server. A job queue and Postgres are the next step.
7. **Compliance review.** Platform limits and risky-claim lists are starting points. Have the client's legal team
   review them for their industry (health, finance and children's products need extra rules).
8. **Independent security review** before onboarding anyone with sensitive material.

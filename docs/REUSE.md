# Reuse before building

Rule: if a maintained, permissively licensed tool does the job, we use it instead of writing our
own. Each adoption is recorded in `DECISIONS.md`. Licences below are as known at time of writing —
**confirm the licence and current version when adopting** (CLAUDE.md §4).

## Resume ingestion and parsing

| Need | Use | Licence | Replaces / why |
|---|---|---|---|
| PDF text | **pdfplumber** (already installed) + **pypdfium2** for speed | MIT / Apache-2.0 | Keep pdfplumber, add a `(cid:NNN)` glyph clean-up step. |
| ⚠ PDF text (current) | PyMuPDF (`fitz`) | **AGPL-3.0** or paid licence | Already in `requirements.txt`. AGPL is risky for a hosted product → remove or buy a licence (D-008). |
| Hard layouts (two columns, tables) | **Docling** (IBM) | MIT | Optional second extractor when text extraction looks scrambled. Heavier; run only in the worker. |
| DOCX | python-docx (already) | MIT | — |
| Scanned PDFs / images | **OCRmyPDF** + Tesseract | MPL-2.0 / Apache-2.0 | Only when a PDF has no text layer. |
| Layout / reading order (no AI) | pdfplumber `extract_words()` with coordinates and font sizes | MIT | Detects two-column layouts and headings — the biggest accuracy lever without AI. |
| Dates (no AI) | **dateparser** | BSD-3 | "Sep 2022 – June 2026", "08/2024 – Present" → start/end/current. Drives entry splitting. |
| Phone numbers (no AI) | **phonenumbers** (port of Google libphonenumber) | Apache-2.0 | Validates and formats phones per country; fixes the `1319518045548` class of bug. |
| Fuzzy matching (no AI) | **RapidFuzz** | MIT | Section-heading synonyms, skill aliases, golden-set fuzzy scoring. |
| Names / organisations (no AI) | spaCy `en_core_web_sm` (already installed) | MIT | Already a dependency; use it in one place only. |
| Text → structured resume (Phase AI) | **`anthropic` SDK** structured output (D-002); **instructor** optional for Pydantic retries | MIT | LLM parsing as the upgrade; rule-based parser stays as fallback and free plan. |
| Resume data model | **JSON Resume** schema (basics, work, education, projects, skills, certificates, awards) | MIT | Becomes our canonical `ResumeDocument` (D-003); lets us use existing themes and import/export. |
| Skill names | **ESCO** skills taxonomy (EU open data) or Lightcast Open Skills | free, check attribution | Map "React.js"/"ReactJS" → "React" with a lookup table + embeddings, no LLM call needed. |
| Reference only | OpenResume parser (open-source resume builder/parser) | AGPL-3.0 | Read its section-detection ideas; **do not copy code**. |

## Embeddings, search and matching

| Need | Use | Licence | Why |
|---|---|---|---|
| Embeddings | **fastembed** (ONNX, no PyTorch) with `BAAI/bge-small-en-v1.5` or `all-MiniLM-L6-v2` | Apache-2.0 | Drops PyTorch (~2 GB) from the image; loads in ~1 s instead of ~30 s. Or use the LLM provider's embedding API. |
| Vector store | **pgvector** (+ `pgvector` Python package) | PostgreSQL / MIT | One database instead of Postgres + Chroma; joins with job filters in SQL. |
| Keyword search | PostgreSQL full-text search (`tsvector`) | — | Hybrid ranking = FTS score + vector similarity. No Elasticsearch needed at our scale. |

## Job data

| Source | Cost | Status |
|---|---|---|
| Greenhouse, Lever, Ashby, Workable, SmartRecruiters public job-board APIs | free, per company | Code exists in `services/job_sources/`; needs a company list + schedule. |
| Arbeitnow, The Muse, Remotive | free | Arbeitnow/Muse exist; Remotive is easy to add. |
| Adzuna | free tier with key | Code exists; best broad coverage (India/UK/US). |
| Jooble, TheirStack | key / paid | Optional later. |
| ✗ LinkedIn/Indeed scrapers (e.g. JobSpy) | — | **Not used**: against those sites' terms; breaks often. |

## Rendering and export

| Need | Use | Licence | Why |
|---|---|---|---|
| Resume → PDF | **WeasyPrint** (HTML/CSS → PDF) with Jinja2 templates | BSD-3 | Same HTML for preview and PDF, so they can't differ. Replaces `window.print()`. |
| Templates | JSON Resume themes as a starting point | mostly MIT (check each) | 2–3 ATS-safe single-column templates to start. |

## Frontend

| Need | Use | Licence | Why |
|---|---|---|---|
| Server state | **TanStack Query** | MIT | Fetching, caching, invalidation and polling in one place; replaces hand-written `useEffect` + `setInterval`. |
| Forms | **react-hook-form + zod** | MIT | Resume editor validation against the same schema shape. |
| Components | **shadcn/ui** (Tailwind) | MIT | Consistent UI; lets us remove Bootstrap. |
| Live updates | Server-Sent Events (`EventSource`); backend **sse-starlette** | BSD-3 | Pipeline progress + streamed chat; simpler than WebSockets. |

## Platform services

| Need | Use | Why |
|---|---|---|
| Payments | **Stripe Checkout + Customer Portal + webhooks** | Stripe collects the card and handles invoices, retries and cancellations; we only store the subscription state. |
| Email | Resend, Postmark or any SMTP provider | Templates already exist in `Backend/templates/emails/`. |
| Errors | **Sentry** (SDK MIT; free tier) | `SENTRY_DSN` is already in config. |
| LLM tracing, prompt versions, cost | **Langfuse** (MIT, self-host or cloud) | See every parse/feedback call, its cost and failures; compare prompt versions on the golden set. |
| Background jobs | Celery + Celery Beat (already) | Keep; add the beat schedule for ingestion. |

## Testing and quality

| Need | Use | Why |
|---|---|---|
| Parsing / AI quality | **Golden set**: 25–40 real, anonymised resumes with hand-checked expected JSON + a field-level scorer (`Backend/eval/`) | The only honest accuracy number. Runs in CI with recorded LLM responses, and live on demand. |
| End-to-end | **Playwright** | Scripts the real user journeys (ROADMAP Phase 6). |
| Load | **Locust** (MIT) | Python, fits the team. |
| Lint/format | **ruff** (Python), ESLint + Prettier, run by **pre-commit** | Catches problems before commit. |

## Bots for the development process

| Bot | Role |
|---|---|
| **GitHub Actions CI** (exists) | Tests, lint, build, migration check on every PR; add the golden eval. |
| **Dependabot or Renovate** | Weekly dependency update PRs; security alerts. |
| **Claude Code** with this repo's `CLAUDE.md` | Implements one ROADMAP task per branch; `/code-review` before merge. |
| **Claude Code GitHub Action** (optional) | Reviews PRs automatically against `CLAUDE.md`. |
| **Claude Code hooks** (optional) | Run `pytest` / `npm run lint` automatically before a session ends. |

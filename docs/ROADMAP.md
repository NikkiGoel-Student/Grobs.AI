# Roadmap

The only work queue (CLAUDE.md §1). Work top to bottom inside a phase. A phase starts when the
previous phase's **exit criteria** are met and its **human test** has been done.

Task format: `- [ ] ID · title (size)`, followed by acceptance criteria. Sizes: S ≤ ½ day,
M ≈ 1 day, L ≈ 2–3 days (split anything larger). When a task is done, tick it and add
`— done YYYY-MM-DD, <evidence>`. When blocked, add `Notes:` with what was tried (two-strike rule).

**Strategy (D-013):** build a product that is complete and reliable **without AI** (Phases F0–P6,
~9 weeks), launchable on its own. Then add Anthropic AI as an upgrade (Phase AI, ~2 weeks) once
tokens are bought. J3 can run in parallel with R2 if a second person joins.

---

## Phase F0 — Foundation (3–4 days)

- [x] **F0.1 · Git + GitHub (S)** — repo under git with history; `.gitignore` keeps `.env`, `*.db`,
  `uploads/`, logs, `chroma_db/`, crash dumps out. — done 2026-11-28: pushed to
  `github.com/NikkiGoel-Student/Grobs.AI` (`origin`); GitHub `main` matches local, no secrets or
  personal files on GitHub. Earlier history from `NisRajVats/Grobs-AI-COmplete` kept (remote `nisraj`).
- [x] **F0.2 · Remaining human decisions (S, human)** — accept/reject D-001, D-003 – D-011 in
  DECISIONS.md (D-011 scope cuts is the important one). In GitHub settings: protect `main`,
  require CI to pass. — done 2026-11-28: all decisions accepted by owner. Branch protection still
  to be set by the repo owner (needs admin access).
- [x] **F0.3 · Dev services (M)** — `docker-compose.dev.yml` with `pgvector/pgvector:pg16` and
  Redis; `Backend/.env` created from the example; the app refuses to start if DB/Redis are
  unreachable; the per-request Redis probe is removed.
  *Accept:* `POST /api/auth/register` < 1 s; `GET /health/ready` green.
  — done 2026-11-28: register 0.71 s first / 0.41 s warm (was 5.6 s); `/health/ready` green with
  worker count; API exits with instructions when Redis is down or SQLite is configured;
  `alembic upgrade head` + `alembic check` clean on Postgres; 283 tests pass. Root cause of most
  of the delay: `localhost` on Windows tries IPv6 first (+2 s per connection) → URLs use 127.0.0.1.
- [x] **F0.4 · AI status contract (S)** — `app/ai/__init__.py` exposes `available()` and an
  `AIUnavailable` result; every existing LLM caller goes through it and returns
  `status="unavailable"` instead of placeholder text. (The real Anthropic client comes in Phase AI.)
  — done 2026-11-29: `llm_service` raises `AIUnavailableError`/`AIFailedError` instead of placeholder
  text; fake `local` provider and 3 disguised heuristic substitutes removed (1,620 → 1,199 lines); all
  10 call sites handled (chat/feedback → 503 `unavailable`, no invented score; job-specific questions
  report status; optimizer output labelled `engine`; parsers report `heuristic`). Live: chat answers
  503 in 0.18 s. 297 tests pass (12 new). Found and fixed a blocking crash on the way: Analytics
  raised on `InterviewSession.job_role` for every user with a mock interview (regression test added).
- [ ] **F0.5 · Golden set + eval harness (L)** — `Backend/tests/golden/`: 25+ anonymised resumes
  (one-column, two-column, tables, DOCX, scanned, fresher, senior, Indian and US formats) with
  hand-checked expected JSON. `Backend/eval/parse_eval.py` scores per field: exact (email, phone,
  links), fuzzy (name, titles, schools), set-F1 (skills), entry matching (work, education,
  projects). Prints a table + overall; runs in CI.
  *Accept:* baseline score of the **current** parser recorded in AUDIT.md.
- [ ] **F0.6 · Honesty pass (M)** — delete `_hybrid_calibrate` and the Evaluation page, the random
  score in `MockInterview.jsx`, hardcoded admin uptime/health, the placeholder chat reply and the
  heuristic optimizer's generic summary/skills/projected score. AI chat is hidden from navigation
  until Phase AI.
  *Accept:* review of every `random.` / hardcoded metric in non-test code.

**Exit:** services run locally · baseline eval number recorded · no fabricated values left.
**Human test (15 min):** register, upload, click through every menu item — nothing fake, nothing
spinning forever.

---

## Phase R1 — Resume core without AI (≈2.5 weeks)

The rule-based parser is the primary engine until Phase AI. Accuracy comes from three layers:
good text extraction, one well-built parser, and a **review screen** where the user confirms
what the parser was unsure about.

- [ ] **R1.1 · Canonical schema (M)** — `modules/resumes/schema.py` `ResumeDocument` (D-003) with a
  confidence per field; migration adds `resumes.document` (encrypted JSON), `stage`,
  `stage_error`, `parser_version`; `GET /api/resumes/{id}` returns `document`.
- [ ] **R1.2 · Text extraction with layout (L)** — `modules/resumes/extract.py`: pdfplumber words
  with coordinates → reading order, two-column detection, headings by font size/weight; pypdfium2
  for speed; `(cid:NNN)`/icon-glyph clean-up; DOCX; OCR only when there is no text layer.
  PyMuPDF removed (D-008).
  *Accept:* golden files extract in correct reading order with no `(cid:`; < 1 s per file.
- [ ] **R1.3 · Persistence + privacy (S)** — save `document` encrypted; skills stored per resume
  (fixes the cross-user bug); no plaintext PII in JSON columns; existing data migrated.
- [ ] **R1.4 · Rebuilt rule-based parser (L, may split)** — one engine in
  `modules/resumes/parse.py`: section detection from headings + synonyms; entry splitting by date
  lines (`dateparser`); `phonenumbers` for phones; skills from a taxonomy (ESCO subset) with
  bracket-aware splitting; spaCy for names/organisations; certifications/awards split. Delete
  `multi_stage_parser.py`, the `EnsembleParser` merge and `_heuristic_resume_parser`.
  *Accept:* golden set **≥ 85% overall, ≥ 90% on one-column resumes, contact fields ≥ 95%**.
- [ ] **R1.5 · Review & confirm screen (L)** — after parsing, the user sees the original PDF next to
  the extracted fields; low-confidence fields are highlighted; fix-ups are one click (split/merge
  entries, move a line to another section). Confirmed edits are stored as corrections and added to
  the golden set when the user opts in.
  *Accept:* a user can bring any golden resume to 100% correct in < 3 minutes.
- [ ] **R1.6 · Pipeline as Celery chain (M)** — extract → parse → embed → score; each step writes
  `stage`/`stage_error`; ends `completed` or `failed` with a reason. In-process fallback removed (D-005).
- [ ] **R1.7 · Embeddings (M)** — `ai/embeddings.py` (fastembed, D-006) loaded once at worker
  start; pgvector column; delete the 3 SentenceTransformer loaders, Chroma and `torch`.
- [ ] **R1.8 · Frontend data layer (M)** — TanStack Query for resume screens; backend response
  cache removed for user data; mutations invalidate queries.
- [ ] **R1.9 · Progress UI (S)** — follows `stage` (SSE, D-010), stops on `completed`/`failed`,
  shows the error and a Retry button.
  *Accept:* 10 sample uploads, p95 upload-to-completed **< 5 s** (no LLM in the path).
- [ ] **R1.10 · Editor on the canonical schema (L)** — react-hook-form + zod; all sections incl.
  bullets, certifications, awards; save creates a version and queues re-scoring; old
  `Experience`/`Education`/`Project` tables and the three frontend mappers removed.
- [ ] **R1.11 · Render: preview = PDF (L)** — 2–3 ATS-safe HTML templates; `GET /render` (HTML) for
  the preview; `GET /download.pdf` via WeasyPrint from the same HTML (D-009).

**Exit:** golden ≥ 85% · p95 < 5 s · review screen gets any resume to 100% · preview matches PDF.
**Human test (30 min):** upload 5 of your own resumes in different formats; review, fix, edit,
download; compare PDF with preview.

---

## Phase R2 — ATS score and improvement without AI (≈1 week)

- [ ] **R2.1 · Transparent ATS score (M)** — rubric (parseability, sections, contact, quantified
  bullets, action verbs, length, date consistency), each item with points and a reason. No keyword
  component without a JD. Delete `ats_analyzer.py`, `heuristic_ats_analyzer.py`, `ml_scorer.py`,
  `prediction_engine.py`, `feedback_service.py`.
- [ ] **R2.2 · Job-description match (M)** — skills from the JD via the taxonomy, matched/missing
  lists, embedding similarity; scores the **existing** resume (no re-upload).
- [ ] **R2.3 · Rule-based suggestions (M)** — per bullet: weak verb → stronger options, no number →
  "add a result", too long, passive voice, first-person pronouns; per resume: missing sections,
  inconsistent dates. User accepts/rejects; nothing is changed automatically; no facts added.
- [ ] **R2.4 · Tailor to a job (M)** — reorder skills and bullets by JD relevance; checklist of
  missing JD keywords the user can confirm they have; saved as a new version.

**Exit:** every score explains itself · every suggestion traceable to a rule.

---

## Phase J3 — Jobs (≈1 week)

- [ ] **J3.1 · Scheduled ingestion (M)** — Celery Beat every 6 h; `config/job_sources.yaml`
  (Greenhouse, Lever, Ashby, Workable, SmartRecruiters boards; Arbeitnow, Muse, Remotive; Adzuna if
  keyed); normalize, dedupe, expire stale jobs.
- [ ] **J3.2 · Job embeddings (S)** — computed at ingest into pgvector.
- [ ] **J3.3 · Search (M)** — hybrid Postgres FTS + vector with filters; DB only.
- [ ] **J3.4 · Recommendations (M)** — top N with reasons (matched/missing skills); save → apply
  link → application tracker entry.

**Exit:** ≥ 1,000 live jobs · search p95 < 300 ms · every recommendation shows why.

---

## Phase I4 — Interview practice without AI (≈1 week)

- [ ] **I4.1 · Curated question bank (M)** — ~300 questions by role, level and type (behavioural,
  technical, HR), each with an answer outline and tips; selection uses the resume's skills and the
  target role.
- [ ] **I4.2 · Practice mode (M)** — timer, typed (optionally spoken via browser speech-to-text)
  answers, self-assessment checklist (STAR, specifics, result), coverage check of the answer
  against the outline's key points, history of attempts. Clearly labelled "self-review".
- [ ] **I4.3 · Sessions (S)** — `/app/interview/mock/:id` route; continue a session; summary.

**Exit:** a full practice session end to end; nothing claims to be AI feedback.

---

## Phase P5 — Platform (≈1–1.5 weeks)

- [ ] **P5.1 · Password reset + email verification (M)** — real pages, token expiry, bcrypt fix.
- [ ] **P5.2 · Email provider (S)** — welcome, reset, "resume ready".
- [ ] **P5.3 · Notifications over SSE (M)** — pipeline done/failed, new matches, reminders;
  polling and the WebSocket router removed.
- [ ] **P5.4 · Billing (L)** — Stripe Checkout + Customer Portal + webhook; `require_quota`
  enforces plan limits. AI features are reserved for paid plans in Phase AI.
- [ ] **P5.5 · Real admin (M)** — users, resumes, pipeline failure rate, parse time, job counts,
  `/health/ready`.
- [ ] **P5.6 · UI cleanup (M)** — remove Bootstrap; shadcn/ui; accessibility pass.
- [ ] **P5.7 · Observability + limits (M)** — Redis rate limiting; Sentry; request IDs in logs.

---

## Phase P6 — Hardening and end-to-end testing (≈1 week) → launch without AI

- [ ] **P6.1 · Playwright E2E (L)** — register → upload → review → edit → preview/PDF → ATS vs JD →
  accept suggestions → find job → save → track application → practice interview → subscribe
  (Stripe test mode) → reset password. Runs in CI.
- [ ] **P6.2 · Load test (M)** — Locust: 50 concurrent uploads, 200 readers; record p95s.
- [ ] **P6.3 · Security review (M)** — `/security-review`, dependency audit, upload validation,
  auth/IDOR checks on every route.
- [ ] **P6.4 · Staging + backups (M)** — staging deploy, restore drill, `docs/RUNBOOK.md`.
- [ ] **P6.5 · Launch checklist (S, human)** — privacy policy, terms, data deletion, support email,
  alerts, rollback plan.

**Exit = production ready without AI.**

---

## Phase AI — Anthropic upgrade (≈2 weeks, after tokens are bought)

Before writing code here, load the `claude-api` skill (CLAUDE.md §4).

- [ ] **AI.1 · Gateway (M)** — `app/ai/client.py` on the `anthropic` SDK: structured output,
  streaming, timeouts, retries, prompt caching, cost logging, per-plan budgets; Langfuse optional.
  Remove Gemini/OpenAI code. Choose model(s) on golden-set accuracy and cost (record in D-002).
- [ ] **AI.2 · AI parsing (L)** — LLM parse into `ResumeDocument`; rule-based parser stays as
  fallback and for the free plan. *Accept:* golden ≥ 95%, no field < 90%, cost per parse recorded.
- [ ] **AI.3 · Rewrite suggestions (L)** — bullet rewrites as accept/reject edits; validator
  flags any skill, employer, date or number not in the source. *Accept:* 0 unflagged invented facts.
- [ ] **AI.4 · Interview AI (M)** — tailored questions from resume + JD; written feedback per
  rubric criterion.
- [ ] **AI.5 · Career chat (M)** — streaming SSE with the user's resume as context; history; limits.
- [ ] **AI.6 · AI evals in CI (S)** — golden parse + optimizer invention check on recorded responses;
  a live run before each prompt or model change.

---

## Inbox

Findings outside the current task go here as one line (`date · finding · suggested phase`).

- 2026-11-28 · Email worker logs "Email sent successfully" when SMTP is not configured and nothing was sent · P5.2
- 2026-11-28 · Importing `app.main` takes ~27 s (torch, sentence-transformers, LLM SDKs) → slow API/worker start and reload · R1.7, AI.1
- 2026-11-28 · `/health/ready` waits the full 1 s worker-ping timeout on every call; cache the worker count ~10 s · P5.5
- 2026-11-28 · Dev data in the old SQLite file (`Backend/grobs.db`) was not migrated to Postgres; dev accounts must be re-created · none (dev only)
- 2026-11-28 · `datetime.utcnow()` deprecation warnings across services and pipeline · P6.3
- 2026-11-29 · `POST /api/interview/questions` without a resume returns 3 hardcoded questions, ignores `job_description`, and its flat-list response drops `job_specific_status` · I4.1
- 2026-11-29 · `websocket_router` calls `llm_service.stream_chat_async`, which does not exist (AI streaming always crashed); router is removed in P5.3 · P5.3
- 2026-11-29 · `AIChat.jsx` catch-block shows canned keyword-matched replies as if the AI answered; since F0.4 the backend returns 503 `unavailable`, so users still see fake answers until the frontend is fixed · F0.6
- 2026-11-29 · Rule-based optimizer still adds "inferable" gap skills to resumes (`_optimize_heuristically`) — now labelled `engine: rule_based`, but adding skills violates CLAUDE.md §3 · F0.6 / R2.3

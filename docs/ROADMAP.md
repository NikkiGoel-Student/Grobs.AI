# Roadmap

The only work queue (CLAUDE.md §1). Work top to bottom inside a phase. A phase starts when the
previous phase's **exit criteria** are met and its **human test** has been done.

Task format: `- [ ] ID · title (size)`, followed by acceptance criteria. Sizes: S ≤ ½ day,
M ≈ 1 day, L ≈ 2–3 days (split anything larger). When a task is done, tick it and add
`— done YYYY-MM-DD, <evidence>`. When blocked, add `Notes:` with what was tried (two-strike rule).

**Strategy (D-013):** build a product that is complete and reliable **without AI** (Phases F0–P6,
~9 weeks), launchable on its own. Then add Anthropic AI as an upgrade (Phase AI, ~2 weeks) once
tokens are bought. J3 can run in parallel with R2 if a second person joins.

**Path to 100% (set 2026-12-06).** "100%" = every task below ticked with evidence, not a feeling.
Order: **S0** (ship to GitHub, CI green) → **Q7** (fixes from the real-resume test) → finish **R1.3, R1.5,
P5.4, P5.6, P6.1–P6.5** → launch without AI → **AI.1–AI.6** after tokens are bought.
Items only the owner can unblock: S0.1, S0.3, Q7.4 target countries, Q7.10 real resumes, SMTP credentials,
Stripe test keys (P5.4/P6.1), a staging host (P6.4), legal pages (P6.5), Anthropic key (Phase AI),
acceptance of D-014 – D-019.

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
  — done 2026-12-04: Re-verified: the worker that was still running had started on 28 Nov, before F0.4, so it ran old code; it was stopped and the pipeline now runs in a fresh worker (Playwright uploads complete).
- [x] **F0.4 · AI status contract (S)** — `app/ai/__init__.py` exposes `available()` and an
  `AIUnavailable` result; every existing LLM caller goes through it and returns
  `status="unavailable"` instead of placeholder text. (The real Anthropic client comes in Phase AI.)
  — done 2026-11-29: `llm_service` raises `AIUnavailableError`/`AIFailedError` instead of placeholder
  text; fake `local` provider and 3 disguised heuristic substitutes removed (1,620 → 1,199 lines); all
  10 call sites handled (chat/feedback → 503 `unavailable`, no invented score; job-specific questions
  report status; optimizer output labelled `engine`; parsers report `heuristic`). Live: chat answers
  503 in 0.18 s. 297 tests pass (12 new). Found and fixed a blocking crash on the way: Analytics
  raised on `InterviewSession.job_role` for every user with a mock interview (regression test added).
- [x] **F0.5 · Golden set + eval harness (L)** — `Backend/tests/golden/`: 25+ anonymised resumes
  (one-column, two-column, tables, DOCX, scanned, fresher, senior, Indian and US formats) with
  hand-checked expected JSON. `Backend/eval/parse_eval.py` scores per field: exact (email, phone,
  links), fuzzy (name, titles, schools), set-F1 (skills), entry matching (work, education,
  projects). Prints a table + overall; runs in CI.
  *Accept:* baseline score of the **current** parser recorded in AUDIT.md.
  — done 2026-12-04: 34 golden records in `Backend/tests/golden/` (16 dev, 10 hold-out, 8 "wild" irregular layouts; PDF one/two-column, tables, DOCX, one scanned). Old parser baseline **69.8%** recorded in AUDIT.md; CI runs `python -m eval.parse_eval --min 0.97`. **Caveat:** the resumes are synthetic and written by the same author as the new parser, so they are not the "anonymised real resumes" the task describes; the scanned file is skipped where Tesseract is not installed. Add real anonymised resumes before trusting the accuracy number.
- [x] **F0.6 · Honesty pass (M)** — delete `_hybrid_calibrate` and the Evaluation page, the random
  score in `MockInterview.jsx`, hardcoded admin uptime/health, the placeholder chat reply and the
  heuristic optimizer's generic summary/skills/projected score. AI chat is hidden from navigation
  until Phase AI.
  *Accept:* review of every `random.` / hardcoded metric in non-test code.
  — done 2026-12-04: Removed: random 60–89 interview score, canned chat replies (chat hidden until an AI key exists), Evaluation page and `_hybrid_calibrate`, hardcoded admin uptime/health, heuristic optimizer additions and projected score, landing-page claims ("10k+ users", "98% ATS success", company logos, $19 plan with free trial), dead social-login and newsletter buttons. `test_no_random_numbers_outside_question_choice` guards it.
**Exit:** services run locally · baseline eval number recorded · no fabricated values left.
**Human test (15 min):** register, upload, click through every menu item — nothing fake, nothing
spinning forever.

---

## Phase R1 — Resume core without AI (≈2.5 weeks)

The rule-based parser is the primary engine until Phase AI. Accuracy comes from three layers:
good text extraction, one well-built parser, and a **review screen** where the user confirms
what the parser was unsure about.

- [x] **R1.1 · Canonical schema (M)** — `modules/resumes/schema.py` `ResumeDocument` (D-003) with a
  confidence per field; migration adds `resumes.document` (encrypted JSON), `stage`,
  `stage_error`, `parser_version`; `GET /api/resumes/{id}` returns `document`.
  — done 2026-12-04: `modules/resumes/schema.py` with per-field confidence; migration 0002 adds `document` (encrypted), `stage`, `stage_error`, `parser_version`; `GET /api/resumes/{id}` returns `document`.
- [x] **R1.2 · Text extraction with layout (L)** — `modules/resumes/extract.py`: pdfplumber words
  with coordinates → reading order, two-column detection, headings by font size/weight; pypdfium2
  for speed; `(cid:NNN)`/icon-glyph clean-up; DOCX; OCR only when there is no text layer.
  PyMuPDF removed (D-008).
  *Accept:* golden files extract in correct reading order with no `(cid:`; < 1 s per file.
  — done 2026-12-04: `modules/resumes/extract.py`: pdfplumber words → lines, gutter detection for two columns, bullets/icon glyphs cleaned, DOCX tables and layout tables, OCR only without a text layer. `test_extraction_is_clean_and_fast`: all golden files < 1.5 s on this laptop (mean 0.06 s, max 0.6 s) and no `(cid:`. PyMuPDF removed from requirements.
- [ ] **R1.3 · Persistence + privacy (S)** — save `document` encrypted; skills stored per resume
  (fixes the cross-user bug); no plaintext PII in JSON columns; existing data migrated.
  Notes (2026-12-04): **Partial.** Document stored encrypted; skills are per resume (cross-user bug gone, test); `test_no_plaintext_personal_data_in_any_column`. Not done: migrating old rows — the dev database has 0 resumes, so no script was written; old `parsed_data` columns are kept unused (D-018).
- [x] **R1.4 · Rebuilt rule-based parser (L, may split)** — one engine in
  `modules/resumes/parse.py`: section detection from headings + synonyms; entry splitting by date
  lines (`dateparser`); `phonenumbers` for phones; skills from a taxonomy (ESCO subset) with
  bracket-aware splitting; spaCy for names/organisations; certifications/awards split. Delete
  `multi_stage_parser.py`, the `EnsembleParser` merge and `_heuristic_resume_parser`.
  *Accept:* golden set **≥ 85% overall, ≥ 90% on one-column resumes, contact fields ≥ 95%**.
  — done 2026-12-04: One engine in `modules/resumes/parse.py`; old parsers deleted. Golden: overall 99.8%, one-column 99.8%, contact 99.6%, hold-out 100%; wild set **95.1% on first run before any tuning**. Real resume in `uploads/` checked by hand and its failures fixed. spaCy/dateparser were not needed (D-015, proposed).
- [ ] **R1.5 · Review & confirm screen (L)** — after parsing, the user sees the original PDF next to
  the extracted fields; low-confidence fields are highlighted; fix-ups are one click (split/merge
  entries, move a line to another section). Confirmed edits are stored as corrections and added to
  the golden set when the user opts in.
  *Accept:* a user can bring any golden resume to 100% correct in < 3 minutes.
  Notes (2026-12-04): **Partial.** Review screen shows the original PDF beside the fields, highlights low-confidence fields, "Next uncertain field", entry split/merge/move-to-section, join bullets; confirmed edits stored as corrections with an opt-in. Not done: the "< 3 minutes to 100%" acceptance was not timed with a person; corrections are stored but not yet exported to the golden set; single lines cannot be moved between sections (only entries).
- [x] **R1.6 · Pipeline as Celery chain (M)** — extract → parse → embed → score; each step writes
  `stage`/`stage_error`; ends `completed` or `failed` with a reason. In-process fallback removed (D-005).
  — done 2026-12-04: extract → parse → embed → score as a Celery chain, each step writes `stage`; failures end `failed` with a message, stuck runs are swept after 5 min; in-process fallback removed (eager only under tests). Tests in `test_resumes_api.py::TestUpload`.
- [x] **R1.7 · Embeddings (M)** — `ai/embeddings.py` (fastembed, D-006) loaded once at worker
  start; pgvector column; delete the 3 SentenceTransformer loaders, Chroma and `torch`.
  — done 2026-12-04: `app/ai/embeddings.py` (fastembed bge-small, 384 dims), loaded once per worker; pgvector columns; SentenceTransformer loaders, Chroma and torch removed.
- [x] **R1.8 · Frontend data layer (M)** — TanStack Query for resume screens; backend response
  cache removed for user data; mutations invalidate queries.
  — done 2026-12-04: TanStack Query on every screen; mutations invalidate; backend response cache deleted.
- [x] **R1.9 · Progress UI (S)** — follows `stage` (SSE, D-010), stops on `completed`/`failed`,
  shows the error and a Retry button.
  *Accept:* 10 sample uploads, p95 upload-to-completed **< 5 s** (no LLM in the path).
  — done 2026-12-04: Progress follows `stage` over SSE (4 s polling fallback while processing), stops on completed/failed, shows the error with Retry / upload another / write it yourself. Measured (Playwright, 10 golden files, PDF and DOCX, one at a time): 303–683 ms, **p95 683 ms** (< 5 s). Under heavy concurrency see P6.2.
- [x] **R1.10 · Editor on the canonical schema (L)** — react-hook-form + zod; all sections incl.
  bullets, certifications, awards; save creates a version and queues re-scoring; old
  `Experience`/`Education`/`Project` tables and the three frontend mappers removed.
  — done 2026-12-04: react-hook-form + zod editor for every section; save makes a version and re-scores; the three mappers and the Experience/Education/Project/Skill models are gone (their tables remain until approved, D-018).
- [x] **R1.11 · Render: preview = PDF (L)** — 2–3 ATS-safe HTML templates; `GET /render` (HTML) for
  the preview; `GET /download.pdf` via WeasyPrint from the same HTML (D-009).
  — done 2026-12-04: 3 templates (classic, modern, compact); `GET /render` and `GET /download.pdf` from the same HTML (test `test_pdf_is_rendered_from_the_preview_html`); WeasyPrint in-process in Docker, via the dev container on Windows (D-016).
**Exit:** golden ≥ 85% · p95 < 5 s · review screen gets any resume to 100% · preview matches PDF.
**Human test (30 min):** upload 5 of your own resumes in different formats; review, fix, edit,
download; compare PDF with preview.

---

## Phase R2 — ATS score and improvement without AI (≈1 week)

- [x] **R2.1 · Transparent ATS score (M)** — rubric (parseability, sections, contact, quantified
  bullets, action verbs, length, date consistency), each item with points and a reason. No keyword
  component without a JD. Delete `ats_analyzer.py`, `heuristic_ats_analyzer.py`, `ml_scorer.py`,
  `prediction_engine.py`, `feedback_service.py`.
  — done 2026-12-04: Rubric with 7 items, points and reasons, no keyword part without a JD (`test_score.py`); old analyzers deleted.
- [x] **R2.2 · Job-description match (M)** — skills from the JD via the taxonomy, matched/missing
  lists, embedding similarity; scores the **existing** resume (no re-upload).
  — done 2026-12-04: Skills from the JD via the taxonomy (required/optional), matched/missing, embedding similarity 30%; scores the existing resume, no re-upload (test).
- [x] **R2.3 · Rule-based suggestions (M)** — per bullet: weak verb → stronger options, no number →
  "add a result", too long, passive voice, first-person pronouns; per resume: missing sections,
  inconsistent dates. User accepts/rejects; nothing is changed automatically; no facts added.
  — done 2026-12-04: Rules: weak opening verb (with safe rewrites of the opening only), no number, too long/short, passive, pronouns, repeated verbs, missing sections, date problems, duplicate skills. Accept/edit/dismiss; nothing changes automatically (test).
- [x] **R2.4 · Tailor to a job (M)** — reorder skills and bullets by JD relevance; checklist of
  missing JD keywords the user can confirm they have; saved as a new version.
  — done 2026-12-04: Reorders skills and bullets by relevance; missing JD skills are added only when the user ticks them; saved as a new version (tests + Playwright).
**Exit:** every score explains itself · every suggestion traceable to a rule.

---

## Phase J3 — Jobs (≈1 week)

- [x] **J3.1 · Scheduled ingestion (M)** — Celery Beat every 6 h; `config/job_sources.yaml`
  (Greenhouse, Lever, Ashby, Workable, SmartRecruiters boards; Arbeitnow, Muse, Remotive; Adzuna if
  keyed); normalize, dedupe, expire stale jobs.
  — done 2026-12-04: `config/job_sources.yaml` (20 Greenhouse, 5 Lever, 7 Ashby, Workable, SmartRecruiters, Arbeitnow, Remotive; Adzuna when keyed; The Muse dropped: HTTP 403). Beat every 6 h; normalise, dedupe across boards, expire after 3 days unseen; each run per source logged for admins. Dev run: 34/34 sources ok, **7,796 live jobs**.
- [x] **J3.2 · Job embeddings (S)** — computed at ingest into pgvector.
  — done 2026-12-04: Vectors computed after ingest (`jobs.embed_missing`): 7,796 / 7,796.
- [x] **J3.3 · Search (M)** — hybrid Postgres FTS + vector with filters; DB only.
  — done 2026-12-04: Stored tsvector column + GIN, HNSW vectors, merged by reciprocal rank; DB only. Measured on 7,796 jobs (30 queries, this laptop): p50 121 ms, **p95 297 ms** with repeated phrases cached; first-time phrases ≈ 350 ms p95 because the query vector is computed in the API process.
- [x] **J3.4 · Recommendations (M)** — top N with reasons (matched/missing skills); save → apply
  link → application tracker entry.
  — done 2026-12-04: Top N with matched/missing skills and reasons; save → apply link → tracker entry (Playwright).
**Exit:** ≥ 1,000 live jobs · search p95 < 300 ms · every recommendation shows why.

---

## Phase I4 — Interview practice without AI (≈1 week)

- [x] **I4.1 · Curated question bank (M)** — ~300 questions by role, level and type (behavioural,
  technical, HR), each with an answer outline and tips; selection uses the resume's skills and the
  target role.
  — done 2026-12-04: 325 hand-written questions (`modules/interview/bank.txt`) for 16 role families and 3 levels, each with outline and tip; picked by role, level and skills with the reason shown.
- [x] **I4.2 · Practice mode (M)** — timer, typed (optionally spoken via browser speech-to-text)
  answers, self-assessment checklist (STAR, specifics, result), coverage check of the answer
  against the outline's key points, history of attempts. Clearly labelled "self-review".
  — done 2026-12-04: Timer, typed or dictated (browser speech recognition, opt-in) answers, attempts history, outline coverage by word overlap labelled "not a grade", self-review checklist per question type. No score without AI.
- [x] **I4.3 · Sessions (S)** — `/app/interview/mock/:id` route; continue a session; summary.
  — done 2026-12-04: `/app/interview/mock/:id`, continue, finish/reopen, summary of counts.
**Exit:** a full practice session end to end; nothing claims to be AI feedback.

---

## Phase P5 — Platform (≈1–1.5 weeks)

- [x] **P5.1 · Password reset + email verification (M)** — real pages, token expiry, bcrypt fix.
  — done 2026-12-04: Pages for forgot/reset/verify; reset links single-use, 1 h; password change/reset signs out other devices (`tokens_valid_after`); bcrypt used directly (passlib warning gone). Verified end to end with real emails through a local SMTP sink (Playwright).
- [x] **P5.2 · Email provider (S)** — welcome, reset, "resume ready".
  — done 2026-12-04: SMTP with welcome+verify, reset, password changed, resume ready, account deleted; HTML + text parts; "not_configured" is logged, never reported as sent. A real provider still has to be chosen (P6.5).
- [x] **P5.3 · Notifications over SSE (M)** — pipeline done/failed, new matches, reminders;
  polling and the WebSocket router removed.
  — done 2026-12-04: `GET /api/events` (SSE over Redis pub/sub) for resume stages and notifications; WebSocket router removed; polling only as a 4 s fallback while a resume is processing. Daily reminders and job-match digest.
- [ ] **P5.4 · Billing (L)** — Stripe Checkout + Customer Portal + webhook; `require_quota`
  enforces plan limits. AI features are reserved for paid plans in Phase AI.
  Notes (2026-12-04): **Built, blocked on credentials.** Stripe Checkout, Customer Portal, signed + idempotent webhooks, plan quotas (`require_quota`), past-due warning; tested with genuinely signed events at the network edge (`test_billing.py`). Not done: a live run in Stripe test mode (no `STRIPE_SECRET_KEY`/price id); without keys the UI says payments are not set up and nothing is simulated.
- [x] **P5.5 · Real admin (M)** — users, resumes, pipeline failure rate, parse time, job counts,
  `/health/ready`.
  — done 2026-12-04: Users (search, activate/deactivate), resumes by stage (no personal data), pipeline failure rate and p50/p95, job sources with errors, health with latencies; admin-only on every route (tests).
- [ ] **P5.6 · UI cleanup (M)** — remove Bootstrap; shadcn/ui; accessibility pass.
  Notes (2026-12-04): **Partial.** Bootstrap, framer-motion and i18next removed; one small component set (`components/ui.jsx`) with labelled fields, dialogs, focus styles, skip link, reduced motion; Playwright checks every page for one h1, labelled controls and no sideways scrolling on desktop and a phone. Not done: shadcn/ui was not adopted (own components instead), no screen-reader test by a person.
- [x] **P5.7 · Observability + limits (M)** — Redis rate limiting; Sentry; request IDs in logs.
  — done 2026-12-04: Redis fixed-window limits (stricter for auth routes), Sentry with PII off, `X-Request-ID` on every response and in every log line.
---

## Phase S0 — Ship what exists (½ day, do first)

Nothing after F0.4 is on GitHub yet: 11 commits live only on the local branch `feature/no-ai-completion`,
so CI has never run. Every later task depends on this.

- [ ] **S0.1 · Repository privacy (S, human)** — owner decides: make the repo private and/or rewrite history to
  remove author emails. *Accept:* decision written in DECISIONS.md; repo visibility matches it.
  Notes (2026-12-06): owner approved D-020 — private, no history rewrite. **Waiting for the owner** to switch
  visibility (GitHub → Settings → General → Danger Zone → Change visibility); no GitHub CLI/token on this machine.
- [ ] **S0.2 · Push + CI green (M)** — push `feature/no-ai-completion`, open a PR, fix whatever CI finds
  (pytest on PostgreSQL, lint, build, Playwright, pip-audit) without loosening any check.
  *Accept:* all CI jobs green on GitHub (link in the note); PR merged into `main` by the owner.
  Notes (2026-12-09): PR opened by the owner; first hosted CI run: backend ✓ (migrations, tests, golden eval, pip-audit),
  frontend ✗ at `npm ci` — the lockfile was written by npm 11 and lacked `ajv@8` (needed by `@hookform/resolvers`) for
  npm 10 (Node 22 in CI). Lockfile regenerated with npm 10; no version in package.json changed. Verified in a `node:22`
  Linux container: npm ci, lint, build, `npm audit` (0) pass; npm 11 on Windows still installs it.
- [ ] **S0.3 · Protect `main` (S, human)** — GitHub settings: require PR + green CI (F0.2 leftover).

---

## Phase Q7 — Fixes from the first real-resume test (≈1 week)

Source: 2026-12-06, one real data-analyst resume (one page, LaTeX) run through every feature via the API.
Upload → completed in 3.2 s, nothing invented, AI features honestly "unavailable". These are what it exposed.
Do not put the resume or its owner's details in the repo or in notes (the repo is public).

**Bugs**

- [x] **Q7.1 · Interview questions follow the target role (S)** — a question of another role that matches a
  resume skill (Java, JavaScript) scores the same as an in-role skill match (SQL), so a "Data Analyst" session
  got Java/JS questions (`interview/service.select`). In-role questions must outrank off-role ones; off-role
  questions only fill slots the role cannot.
  *Accept:* test — role "Data Analyst" + resume skills {SQL, Python, Java, JavaScript}: every technical
  question in 20 seeded sessions is `role=data` or generic; same check for 3 other roles.
  — done 2026-12-06: questions ranked in tiers (target role > general > other roles, which only fill gaps);
  tests `test_questions_of_the_target_role_beat_skill_matches_of_other_roles` (4 roles × 20 seeds),
  `test_other_roles_fill_in_only_when_the_role_runs_out`, `test_data_analyst_gets_data_questions`; 303 passed.
  Live: 3 Data Analyst sessions for the test resume → 12/12 data questions (joins, Excel, metrics, A/B test); before: Java, JS, finance.
- [x] **Q7.2 · "AI unavailable" is instant and never blocks (S)** — `/rewrite` imported the Anthropic SDK before
  checking `ai.available()`: 11.2 s inside an `async def`, so the event loop (every user) froze. Check
  availability first in every AI route; no SDK import on the request path when AI is off.
  *Accept:* test asserts each AI route returns 503 `unavailable` without importing `anthropic`; measured < 100 ms.
  — done 2026-12-06: `app.ai.gateway()` checks availability before importing the gateway; every AI call site uses it;
  the API imports the SDK at startup when AI is on. Tests `test_ai_routes_answer_unavailable_without_importing_the_sdk`
  (rewrite, interview feedback, chat; SDK import made impossible), `test_the_gateway_checks_availability_before_importing`; 305 passed.
  Live: rewrite 11,231 ms → 21 ms (then 11–12 ms), chat 13 ms.
- [x] **Q7.3 · Job preferences: country, city, remote, seniority (M)** — the user can set them in Settings
  (pre-filled from the resume when present); recommendations filter by country/remote and down-rank levels
  that do not fit (a student was shown "Senior" roles in France/Netherlands while 311 Indian listings exist).
  Search gets a "my country" default. Needs a migration (user settings).
  *Accept:* tests for filter + level rule; with country = India the top 20 recommendations for the test resume
  are all India or remote, none "Senior/Lead/Principal".
  *Done 2026-12-06:* jobs get `countries` from their location text (`jobs/geo.py`, word lists; ~90% of 8,616 live
  listings resolve; open-to-anyone remote = `*`), migration `0004_job_prefs` backfills them. Settings: country
  (automatic = from the resume), preferred city (+5 and tie-break), include remote. Level from the profile, else years
  on the resume; juniors never see senior/manager titles, seniors never internships. No listings in the country →
  all countries with a notice. Search has a country filter defaulting to the user's. Evidence:
  `tests/test_job_preferences.py` (17 tests); live, resume 6 → country IN (from resume), level junior, 20 of 20
  recommendations in India or open-remote, 0 senior, 608 ms.
- [ ] **Q7.4 · More job sources for the users we have (M)** — measure listings per country; add public sources
  (or Adzuna `in` with a key) until the target countries have ≥ 500 fresh listings each.
  *Accept:* admin "job sources" shows the count per country; ingestion runs on schedule without errors.
  Target countries confirmed by the owner first.

**Parsing (golden set must not drop; add a case for each)**

- [x] **Q7.5 · Schema additions (S, needs D-019)** — `Project.description`, `Project.status`, `Education.location`;
  `schema_version` 2 with an upgrade of stored documents; editor, review screen, templates show them.
  — done 2026-12-06: plus `Work.url` (D-019 amended). Old documents load as v2 with the new fields empty; editor/review
  fields, zod schema and the template (status beside the dates, description with technologies, school location beside
  the dates). Tests `test_resume_schema_v2.py` (3); 310 passed; lint + build clean. Live: the test resume loads as v2,
  saved values appear in preview HTML and PDF.
- [x] **Q7.6 · Project/experience sub-lines (M)** — an italic sub-title line under a project becomes
  `description`, "In Progress/Completed" becomes `status`, a "GitHub:/Link:/URL:" line becomes the entry's
  `url` (work and projects), not a bullet.
  *Accept:* new golden cases; no subtitle or link line appears in `bullets`.
  — done 2026-12-06: new golden record w09 (the real resume's layout, invented person); w01's expected values corrected
  (sub-titles were expected as bullets); eval scores v2 fields where a record states them. Tests `test_parse_entries.py` (3);
  314 passed. Eval 99.5% on 34 files (w01/w09 projects 1.00; w01 work 0.98 → 1.00; education 0.86 on w01/w09 = school
  location, expected by Q7.9). Live: real resume → job link, both sub-titles and statuses as fields, no link/sub-title bullets.
- [x] **Q7.7 · Skills with parentheses (S)** — "Tool (A, B, C)" stays one skill "Tool" with the detail kept as
  written; known skills inside parentheses ("Advanced Excel (Pivot Tables, VLOOKUP)") are still found.
  *Accept:* golden cases for both shapes; no generic words ("Database", "Storage") become skills.
  — done 2026-12-06: brackets split only when they hold known skills; otherwise one skill as written. `canonical()` reads
  "Tool (…)" as Tool, so matching still counts it as listed. Tests `test_brackets_split_only_into_real_skills`,
  `test_a_tool_with_its_features_still_counts_as_that_skill` (fails without the fix); 317 passed; eval w09 skills 0.83 → 1.00,
  no other file changed. Live: "Supabase (Database, Authentication, Storage)" is one skill; Excel's pivot tables/VLOOKUP still split.
- [x] **Q7.8 · Certificates and awards (S)** — strip a leading "Label:" prefix; take issuer and year from
  "(Issuer, 2025)". *Accept:* golden cases; issuer and date filled.
  — done 2026-12-06: a label that only names the section is removed ("LeetCode Achievements:" is kept: it says more);
  "(Issuer, Year)" fills issuer and date; a bracketed year inside an award becomes its date. Tests: 6 in `test_parse_entries.py`;
  323 passed; eval 99.9% (w09 certificates 0 → 1.00, no other file changed). Live: ("SQL (Intermediate) Certification", HackerRank, 2025);
  award dated 2025.
- [x] **Q7.9 · Education location (S)** — the right-aligned place next to the institution goes to
  `Education.location`. *Accept:* golden case.
  — done 2026-12-06: a location part in an education entry is kept (was dropped). Test `test_school_location_is_kept`
  (w09, w01); 315 passed; eval 99.6% (education 1.00 on w01/w09, no other file changed). Live: real resume → "Sonepat, Haryana".
- [ ] **Q7.10 · Real resumes in the golden set (M, human supplies files)** — at least 20 real resumes, anonymised
  (names, contacts, employers replaced), with written consent; mix of LaTeX, Word, Canva, two-column, scanned.
  *Accept:* `python -m eval.parse_eval` reports synthetic and real sets separately; AUDIT A2 uses the real number.

**Score, preview, speed**

- [x] **Q7.11 · Verb rule for ongoing work (S)** — "Developing …" in an in-progress entry counts as an action verb;
  sub-title lines are no longer scored as bullets (follows Q7.6). *Accept:* tests.
  — done 2026-12-06: in a current job or an In Progress/Ongoing project, an "-ing" form of a known action verb counts;
  "Working on" stays weak; finished entries unchanged. Test `test_ongoing_work_may_start_with_an_ing_verb`; 324 passed.
  Live: real resume verbs 6/10 → 8/9 bullets (10/10 points), score 72 → 75; only "Working on …" is suggested.
- [x] **Q7.12 · One-page resumes stay one page (M)** — the default template keeps a one-page source on one page
  (tighter spacing, fit-to-page step when it overflows by < 15%); section order follows the source.
  *Accept:* test — the real test resume and 5 one-page golden resumes export to 1 page; preview = PDF still holds.
  — done 2026-12-06 (one-page part; section order split into Q7.16): when a resume spills onto one more page, two tighter
  spacing levels are tried (the second sets 9.8pt type) and the first that removes the page is used for both the PDF and
  the preview (choice kept per content hash). Tests `test_fit_to_page.py` (8; real engine: WeasyPrint in CI, the dev
  container here) incl. 6 one-page golden resumes × 3 templates and a long resume that loses at most one page;
  `test_pdf_is_rendered_from_the_preview_html` still passes; 332 passed. Live: real resume 2 → 1 page in classic and
  modern (compact already 1); download 1.5 s the first time, 0.5 s after. In the first seconds after an API start the
  embedding warm-up (Q7.13) competes for CPU: first download then took 7.7 s.
- [ ] **Q7.16 · Section order follows the source (S, needs a decision)** — the export uses a fixed order (summary,
  experience, projects, education, skills…); the real resume had skills and education first. Store the order the
  parser saw (`ResumeDocument.section_order`, schema v3 → new D-xxx) and let the user reorder sections in the editor.
  *Accept:* golden case keeps the source order in preview and PDF; editor reorder test.
- [x] **Q7.13 · No cold start on the first match (S)** — load the embedding model when the API starts, not on the
  first request (first JD match took 4.0 s, later ones 0.4 s). *Accept:* first match after restart < 1 s.
  — done 2026-12-06: the API warms the model in a background thread at start (`embeddings.warm_in_background`);
  tests `test_api_start_warms_the_embedding_model`, `test_warm_up_reports_when_the_model_is_off`; 307 passed.
  Live: first JD match after a clean restart 168 ms (was 4,040 ms), second 214 ms.
- [ ] **Q7.14 · Local dev parity (S)** — OCR on the dev machine (Tesseract install documented in README, checked by
  `/health/ready`); SMTP credentials or a local mail sink in `.env.example` so emails arrive in dev.

- [ ] **Q7.15 · Journey check for any resume (S)** — `python -m eval.journey <file.pdf>` runs register → upload →
  score → match → tailor → preview/PDF → jobs → tracker → interview against a running stack and prints timings
  and problems; the file is never copied into the repo; the test account is deleted at the end.

**Exit:** `eval.journey` on the 2026-12-06 resume shows every item above fixed; the owner repeats the journey
in the browser with their own resume.

---

## Phase P6 — Hardening and end-to-end testing (≈1 week) → launch without AI

- [ ] **P6.1 · Playwright E2E (L)** — register → upload → review → edit → preview/PDF → ATS vs JD →
  accept suggestions → find job → save → track application → practice interview → subscribe
  (Stripe test mode) → reset password. Runs in CI.
  Notes (2026-12-04): **Partial.** 13 Playwright tests against the real API, worker, PostgreSQL, Redis, WeasyPrint and a local mail sink: upload → review → edit → preview/PDF → score → match/tailor → versions → suggestion accepted; unreadable file; recommended jobs → search → save → compare → track; practice session; verify email and reset password from the real emails, settings, account deletion; calendar, live notification, billing without Stripe, admin; returning to the page after login; speed; every page on desktop and on a phone (one h1, labelled controls, no sideways scrolling). All 13 passed (the last two after fixes found by these tests). Not covered: subscribing in Stripe test mode (no keys). Added to CI, not yet run on GitHub.
- [ ] **P6.2 · Load test (M)** — Locust: 50 concurrent uploads, 200 readers; record p95s.
  Notes (2026-12-04): **Partial.** `tests/locustfile.py`, run locally with 250 users (1 uploader : 4 readers) for 3 min, everything on one laptop (4 API processes, 1 worker with 4 threads): 29,062 requests, **0 failures**, 161 req/s; job search p50 470 ms / p95 1.2 s, dashboard p95 1.1 s, upload request p95 6.0 s. **Finding:** upload → completed p50 89 s with 50 concurrent uploaders — one worker handles ≈ 0.3 resumes/s, so workers must be scaled to upload volume. Not done: the run on production-like hardware.
- [ ] **P6.3 · Security review (M)** — `/security-review`, dependency audit, upload validation,
  auth/IDOR checks on every route.
  Notes (2026-12-04): **Partial.** Done: route table sweep (every route needs a login unless listed; every resume/session route hides other users' data), upload validation (type, signature, size, DOCX zip bomb), stored-XSS check of the rendered resume, account takeover via email change closed, python-jose (unfixed advisory) replaced by PyJWT, `npm audit` 0 in production dependencies. Not done: `/security-review` by a second reviewer and pip-audit inside CI (added, not yet run on GitHub).
- [ ] **P6.4 · Staging + backups (M)** — staging deploy, restore drill, `docs/RUNBOOK.md`.
  Notes (2026-12-04): **Partial.** `docs/RUNBOOK.md` (start, checks, backups, restore drill, incidents, rollback); restore drill done locally. Not done: a staging deployment — needs a host and the owner's approval.
- [ ] **P6.5 · Launch checklist (S, human)** — privacy policy, terms, data deletion, support email,
  alerts, rollback plan.

**Exit = production ready without AI.**

---

## Phase AI — Anthropic upgrade (≈2 weeks, after tokens are bought)

Before writing code here, load the `claude-api` skill (CLAUDE.md §4).

- [ ] **AI.1 · Gateway (M)** — `app/ai/client.py` on the `anthropic` SDK: structured output,
  streaming, timeouts, retries, prompt caching, cost logging, per-plan budgets; Langfuse optional.
  Remove Gemini/OpenAI code. Choose model(s) on golden-set accuracy and cost (record in D-002).
  Notes (2026-12-04): **Built, blocked on a key.** `app/ai/client.py` (the only file importing `anthropic`): async structured output and streaming, server-side refusal fallback, timeouts, retries, prompt caching of the system prompt, token/cost log and a monthly per-user budget in Redis; Gemini/OpenAI code deleted. Tested against recorded responses at the HTTP edge. Not done: model choice measured on the golden set and cost per parse (needs a key).
- [ ] **AI.2 · AI parsing (L)** — LLM parse into `ResumeDocument`; rule-based parser stays as
  fallback and for the free plan. *Accept:* golden ≥ 95%, no field < 90%, cost per parse recorded.
  Notes (2026-12-04): **Built, blocked on a key.** `ai_assist.parse` (paid plans, `AI_PARSING`), values not literally in the file get low confidence. Accuracy not measured.
- [ ] **AI.3 · Rewrite suggestions (L)** — bullet rewrites as accept/reject edits; validator
  flags any skill, employer, date or number not in the source. *Accept:* 0 unflagged invented facts.
  Notes (2026-12-04): **Built, blocked on a key.** Rewrites shown one by one; invented numbers, skills and names are flagged and cannot be accepted with one click (`test_invention_check`). The "0 unflagged inventions" acceptance needs a live run.
- [ ] **AI.4 · Interview AI (M)** — tailored questions from resume + JD; written feedback per
  rubric criterion.
  Notes (2026-12-04): **Built, blocked on a key.** Feedback per answer with validated score 0–100; failures return 503 and store nothing (8 failure cases tested).
- [ ] **AI.5 · Career chat (M)** — streaming SSE with the user's resume as context; history; limits.
  Notes (2026-12-04): **Built, blocked on a key.** Streaming SSE chat with the latest resume as context; the menu item appears only when AI is available. No history storage yet.
- [ ] **AI.6 · AI evals in CI (S)** — golden parse + optimizer invention check on recorded responses;
  a live run before each prompt or model change.
  Notes (2026-12-04): **Partial.** Recorded-response tests for the gateway and the invention check run in CI; no AI golden parse eval yet.
---

## Inbox

Findings outside the current task go here as one line (`date · finding · suggested phase`).

- 2026-11-28 · Email worker logs "Email sent successfully" when SMTP is not configured and nothing was sent · P5.2 — fixed: result is sent / not_configured / failed (2026-12-04)
- 2026-11-28 · Importing `app.main` takes ~27 s (torch, sentence-transformers, LLM SDKs) → slow API/worker start and reload · R1.7, AI.1 — fixed: torch, sentence-transformers and the LLM SDKs are gone from the API import path (anthropic is imported lazily) (2026-12-04)
- 2026-11-28 · `/health/ready` waits the full 1 s worker-ping timeout on every call; cache the worker count ~10 s · P5.5 — fixed: worker count cached 10 s (2026-12-04)
- 2026-11-28 · Dev data in the old SQLite file (`Backend/grobs.db`) was not migrated to Postgres; dev accounts must be re-created · none (dev only)
- 2026-11-28 · `datetime.utcnow()` deprecation warnings across services and pipeline · P6.3
- 2026-11-29 · `POST /api/interview/questions` without a resume returns 3 hardcoded questions, ignores `job_description`, and its flat-list response drops `job_specific_status` · I4.1 — fixed: question bank (I4.1) (2026-12-04)
- 2026-11-29 · `websocket_router` calls `llm_service.stream_chat_async`, which does not exist (AI streaming always crashed); router is removed in P5.3 · P5.3 — fixed: router removed (P5.3) (2026-12-04)
- 2026-11-29 · `AIChat.jsx` catch-block shows canned keyword-matched replies as if the AI answered; since F0.4 the backend returns 503 `unavailable`, so users still see fake answers until the frontend is fixed · F0.6 — fixed: page rewritten, no canned replies (F0.6) (2026-12-04)
- 2026-11-29 · Rule-based optimizer still adds "inferable" gap skills to resumes (`_optimize_heuristically`) — now labelled `engine: rule_based`, but adding skills violates CLAUDE.md §3 · F0.6 / R2.3 — fixed: optimizer deleted; tailoring adds only confirmed skills (R2.4) (2026-12-04)
- 2026-12-04 · `datetime.utcnow()` is still used in models and services (deprecated, naive UTC); move to timezone-aware timestamps with a migration · P6.3
- 2026-12-04 · `Backend/.env` has `SMTP_HOST` set but no SMTP user/password: emails are now attempted and fail (logged) instead of being silently "mock-sent" · P5.2
- 2026-12-04 · Notification and interview timestamps are stored as strings without a time zone (legacy columns) · P6.3
- 2026-12-04 · Real anonymised resumes are needed in the golden set; the current 34 are synthetic (F0.5 caveat) · F0.5
- 2026-12-04 · Tesseract is not installed on the dev machine, so scanned PDFs fail there with a clear message (works in the Docker image) · R1.2
- 2026-12-06 · On Windows, killing the `uvicorn --reload` parent leaves its server child alive and still accepting on the shared port, so a restarted API can answer with old code; stop every `spawn_main` child too (add to RUNBOOK) · Q7.14
- 2026-12-06 · The 4-process API from the P6.2 load test (port 8010) was still running two days later; stopped · none
- 2026-12-06 · Recommendation ranking: for a data-analyst resume the top 4 (all open-remote) were not data roles (e.g. a legal operations job); the title weight (10%) is too small next to skills/text · J3.4

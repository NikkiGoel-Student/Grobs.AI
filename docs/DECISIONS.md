# Decisions

Accepted decisions are not re-argued (CLAUDE.md §6). To change one, add a new entry that
supersedes it. **Proposed** entries need a human to change the status to *Accepted* (or reject)
before work that depends on them starts.

Format: `D-xxx · Title · Status · Date` → context, decision, consequences.

---

### D-001 · Keep the stack, refactor internally (strangler pattern) · Accepted · 2026-11-28
**Context:** Audit shows failures come from internal structure, not from FastAPI/React/Postgres.
**Decision:** No rewrite. New code in `Backend/app/modules/*`; each task switches one path over
and deletes the old one.
**Consequences:** App stays runnable throughout; old and new code coexist for a few weeks.

### D-002 · LLM provider: Anthropic, added later · Accepted · 2026-11-28
**Context:** Every AI feature is broken without a key. Code supports Gemini, OpenAI and Anthropic.
**Decision:** The single provider is **Anthropic (Claude)**, through `app/ai/` using the official
`anthropic` SDK. Tokens will be bought later, so AI work lives in Phase AI (ROADMAP), after
the no-AI product is complete (D-013). Gemini/OpenAI code paths are removed when the gateway
lands. Model choice and monthly budget are decided at the start of Phase AI, measured on the
golden set (accuracy and cost per parse).

### D-013 · The product is complete without AI; AI is an upgrade · Accepted · 2026-11-28
**Context:** The owner wants the app to work almost perfectly before AI tokens are bought.
**Decision:** Every core journey (upload → parse → review → edit → score → export, job search
and matching, application tracking, interview practice, billing) works with **no AI key**, using
deterministic code. AI later improves quality (parsing accuracy, rewrite suggestions, interview
feedback, chat); it never becomes required for the core.
**Consequences:**
- The rule-based parser becomes the primary engine for now and gets a real accuracy target on the
  golden set, plus a **review screen** where users confirm low-confidence fields — that is how the
  no-AI product gets close to perfect for the user.
- Features that only make sense with AI (free-form chat, written answer feedback) are hidden
  or shown as "coming soon" until Phase AI — never faked (D-007).
- The AI gateway still defines the status contract now (`available()` + `unavailable` state) so
  turning AI on later is a configuration change, not a rewrite.

### D-003 · Canonical resume schema based on JSON Resume · Accepted · 2026-11-28
**Decision:** One Pydantic model `ResumeDocument` (basics, work, education, projects, skills,
certificates, awards, languages) modelled on the JSON Resume schema, plus our metadata
(`source`, `confidence` per section). Stored as one encrypted JSON column; relational tables
(`experience`, `education`, …) are dropped or kept only as derived read models.
**Consequences:** Parser, API, editor, preview and PDF share one shape; the three frontend
mappers are deleted.

### D-004 · PostgreSQL + pgvector everywhere; drop SQLite and Chroma · Accepted · 2026-11-28
**Decision:** Dev, test-integration and prod all use Postgres 16 with pgvector
(`docker-compose.dev.yml`). Unit tests may keep SQLite only where no vector or JSON operators are used.

### D-005 · Redis + Celery worker are required in development · Accepted · 2026-11-28
**Context:** The in-process fallback hid a 60 s pipeline and a 4 s failed Redis probe per request.
**Decision:** Remove the fallback outside tests. App fails fast on startup if Redis is missing.

### D-006 · fastembed instead of sentence-transformers/PyTorch · Accepted · 2026-11-28
**Decision:** One embedding model, loaded once per worker, via fastembed (ONNX). Remove `torch`
and `sentence-transformers` from requirements.
**Consequences:** Existing vectors must be recomputed (one-off task). Model name stored per vector.

### D-007 · Honest states over fallbacks · Accepted · 2026-11-28
**Decision:** Every AI result carries `status` (`ok | degraded | unavailable | failed`) and
`reason`. Fabricated values (random scores, calibrated accuracy, hardcoded health, generic
optimizer additions) are deleted. See CLAUDE.md §3.

### D-008 · Remove PyMuPDF (AGPL) · Accepted · 2026-11-28
**Decision:** Use pdfplumber + pypdfium2. Re-add PyMuPDF only with a commercial licence.

### D-009 · Same HTML for preview and PDF (WeasyPrint) · Accepted · 2026-11-28
**Decision:** Server renders templates to HTML; the preview shows that HTML; PDF export runs
WeasyPrint on the same HTML. `window.print()` is removed.

### D-010 · Server-Sent Events for live updates · Accepted · 2026-11-28
**Decision:** SSE for pipeline progress, notifications and streamed chat. The unused WebSocket
router is removed.

### D-011 · Scope cuts for v1 · Accepted · 2026-11-28
**Decision:** Remove from v1: Evaluation page (becomes a developer script), "ML"/XGBoost
hire-ability index, Pinecone/Weaviate/GCS integrations, i18n. Keep calendar as plain CRUD.
Revisit after launch.

### D-012 · Git + branch-per-task workflow · Accepted · 2026-11-28
**Context:** The local folder was not a git repository; `NisRajVats/Grobs-AI-COmplete` had 8 older
commits but no write access for this machine's GitHub account.
**Decision:** The working repository is **`github.com/NikkiGoel-Student/Grobs.AI`** (remote `origin`).
The older history is kept; `NisRajVats/Grobs-AI-COmplete` stays as remote `nisraj` for reference.
One branch + PR per ROADMAP task, CI must pass before merge, `main` protected (GitHub settings).

### D-014 · Dependencies added and removed (no-AI product) · Accepted · 2026-12-04
**Decision:** Added (licence): pgvector (MIT), fastembed (Apache-2.0), weasyprint (BSD-3, D-009), PyYAML (MIT),
pyjwt (MIT, replaces python-jose, which has an unfixed advisory PYSEC-2026-4298), pip-audit and locust (dev; Apache-2.0
/ MIT); frontend @tanstack/react-query, react-hook-form, @hookform/resolvers, zod, react-is (all MIT), @playwright/test
(Apache-2.0, dev). Removed: torch, sentence-transformers, transformers, scikit-learn, xgboost, spacy, chromadb, pinecone,
weaviate, faiss, PyMuPDF (D-008), openai, google-genai, pandas, numpy (direct), passlib (bcrypt is used directly),
google-cloud-storage (D-011), opentelemetry, prometheus; frontend bootstrap, i18next, framer-motion, clsx.
No AGPL/GPL package was added.

### D-015 · Rule-based parser instead of the LLM-first parser in ARCHITECTURE.md · Accepted · 2026-12-04
**Context:** ARCHITECTURE.md describes `parse.py` as an LLM call with a labelled fallback; D-013 makes the rule-based
parser primary until Phase AI. **Decision:** `modules/resumes/parse.py` is the rule-based engine; AI parsing lives in
`modules/resumes/ai_assist.py`, is off by default (`AI_PARSING`), used only for paid plans, and every AI value not found
literally in the file is shown for review. spaCy and dateparser (named in R1.4) were not needed: the golden set reached its
target with regular expressions, phonenumbers and word lists, so the dependency was not added.

### D-016 · PDF rendering on Windows development machines · Accepted · 2026-12-04
**Context:** WeasyPrint (D-009) needs Pango, which Windows does not have. **Decision:** a small WeasyPrint container
(`Backend/pdf_service`, in docker-compose.dev.yml) renders the same HTML when `PDF_RENDER_URL` is set. Production and CI
render in-process. There is no second PDF engine.

### D-017 · Tests run on PostgreSQL, not SQLite · Accepted · 2026-12-04
**Decision:** `pytest` uses `TEST_DATABASE_URL` (default: database `grobsai_test` in the dev container, created and
emptied by the tests; the name must end in `_test`). End-to-end tests use `grobsai_e2e`. This follows D-004: vectors and
full-text search are PostgreSQL features, and a SQLite test would test a different system.

### D-018 · Tables the code no longer uses are kept until approved for removal · Accepted · 2026-12-04
**Decision:** education, experience, projects, skills, job_skills, job_embeddings, resume_contents, resume_analyses and the
columns listed in `Backend/migrations/retired.py` stay in the database (ignored by `alembic check`). Dropping them deletes
data and needs the owner's approval; the migration to drop them is described in docs/RUNBOOK.md.

### D-019 · Resume schema v2: project description/status, education location · Accepted · 2026-12-06
**Context:** A real resume had a sub-title and a status ("In Progress") per project and a location per school; schema v1
has no place for them, so the parser put sub-titles into bullets and dropped the rest (ROADMAP Q7.5–Q7.9).
**Decision:** add `Project.description`, `Project.status`, `Education.location` and `Work.url` (a "GitHub:" line under a job;
added 2026-12-06 while implementing) — all optional, default empty — to
`ResumeDocument` (D-003); `schema_version` becomes 2 and stored v1 documents are upgraded on read (new fields empty).
**Consequences:** editor, review screen and templates show the fields; no database migration (the document is one
encrypted JSON column); the golden set gains these fields.

### D-020 · Repository privacy and first market · Accepted · 2026-12-06
**Context:** The GitHub repository is public; its history shows the two authors' commit emails. Job listings were mostly
US/EU while the first users are in India (ROADMAP S0.1, Q7.4).
**Decision:** (1) The repository becomes **private** (owner switches it in GitHub settings; the tools here cannot).
(2) History is **not** rewritten: the old commits are already public and may be cached, a rewrite breaks every
clone and open branch, and it would not remove them from caches. Authors set "Keep my email private" in GitHub
so new commits use the `noreply` address. (3) The first market is **India + remote**: job sources and the default
search country target India first.
**Consequences:** CI on a private repo uses the free Actions minutes; ingestion adds Indian sources (Q7.4).

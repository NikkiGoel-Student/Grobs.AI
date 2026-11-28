# GrobsAI — Target Architecture

## Verdict: keep the stack, rebuild the insides

The technology choices are sound for this product: **FastAPI + React (Vite) + PostgreSQL + Redis +
Celery**, deployed with Docker Compose. A rewrite would cost weeks and recreate the same features.

What is broken is the *internal* structure. The audit (`docs/AUDIT.md`) traced most failures to
four structural problems, not to the stack:

| Problem today | Consequence | Target |
|---|---|---|
| 3 resume parsers, 2 heuristic fallbacks, 3 "LLM stages" layered on each other | Weaker parser overrides better one; ~35% accuracy; 3× work | **One** parser: structured LLM call, one labelled fallback |
| Data shape differs per layer (parser dict → DB tables → `parsed_data` JSON → 3 frontend mappers) | Preview ≠ parse ≠ editor ≠ PDF | **One canonical schema** used end-to-end (D-003) |
| AI/ML code scattered: 3 copies of the embedding model, LLM SDKs imported in many files, sync calls in async endpoints | 30 s cold loads, server freezes during AI calls | **One AI gateway** module, models loaded once in the worker |
| Silent fallbacks + fake numbers | Users can't tell real from fake; bugs hidden | Explicit `status` on every AI result; fake data deleted |

We fix these with the **strangler pattern**: build the new module next to the old code, switch the
route over, delete the old code in the same task. The app keeps working throughout.

## System overview

```
                ┌───────────────────────── Browser ─────────────────────────┐
                │ React SPA  ·  TanStack Query (fetching, cache, polling)   │
                │ react-hook-form + zod (editor)  ·  Tailwind + shadcn/ui   │
                └──────────────┬──────────────────────────────▲─────────────┘
                     REST /api │                     SSE /api/events (status, chat stream)
                ┌──────────────▼──────────────────────────────┴─────────────┐
                │ FastAPI (API)  — thin: auth, validation, DB reads/writes,  │
                │ enqueue tasks. Never parses, embeds or calls LLMs inline   │
                │ except streamed chat through the async AI gateway.        │
                └───────┬─────────────────────┬───────────────────┬─────────┘
                        │ enqueue             │ SQL               │ files
                ┌───────▼───────┐    ┌────────▼─────────┐  ┌──────▼──────────┐
                │ Redis         │    │ PostgreSQL 16    │  │ Object storage  │
                │ queue, rate   │    │ + pgvector       │  │ local volume/S3 │
                │ limit, pub/sub│    │ (jobs, resumes,  │  │ (uploads, PDFs) │
                └───────┬───────┘    │  embeddings)     │  └──────▲──────────┘
                        │            └────────▲─────────┘         │
                ┌───────▼─────────────────────┴───────────────────┴─────────┐
                │ Celery worker(s) + Celery Beat                            │
                │ resume pipeline · job ingestion (scheduled) · emails      │
                │ loads embedding model ONCE at worker start                │
                └───────┬───────────────────────────────────────────────────┘
                        │
                ┌───────▼────────────────┐      ┌───────────────────────────┐
                │ app/ai gateway         │─────▶│ LLM provider (D-002)      │
                │ instructor + retries,  │      │ Langfuse traces (optional)│
                │ timeouts, cost log,    │      └───────────────────────────┘
                │ content-hash cache     │
                └────────────────────────┘
```

Changes from today: **SQLite and Chroma are removed** (Postgres + pgvector in every environment,
via `docker-compose.dev.yml` locally). Redis and the worker are **required**, also in development —
the in-process fallback hid the 60-second pipeline and is deleted (it stays only for tests).

## Backend layout (target)

```
Backend/app/
  core/            config, db session, security, logging, errors
  ai/              THE gateway: client.py (structured + streaming), embeddings.py,
                   prompts/*.md (versioned), budget/cost logging
  modules/
    auth/          router, service, schemas            (keep current logic, move here)
    resumes/
      schema.py    canonical ResumeDocument (D-003)
      extract.py   file → clean text (+ layout hints)
      parse.py     text → ResumeDocument (LLM; labelled rule-based fallback)
      score.py     ATS rubric + job-description match (transparent, deterministic)
      optimize.py  LLM suggestions as a list of proposed edits (never auto-applied)
      render.py    ResumeDocument + template → HTML → PDF
      tasks.py     Celery chain: extract → parse → embed → score
      router.py, service.py, models.py
    jobs/          ingest (sources/), search (FTS + vector), match, router
    interview/     questions, feedback, sessions, chat (streaming)
    billing/       Stripe Checkout + webhooks + plan limits
    notifications/ create + SSE push
    admin/         real metrics only
  workers/         celery_app.py, beat schedule
```

Templates for resumes live in `Backend/app/modules/resumes/templates/` as HTML/CSS. The **same
HTML** is used for the on-screen preview (served by `/api/resumes/{id}/render`) and for the PDF,
so preview and download can never differ.

## The resume pipeline (target)

```
upload ─▶ store file ─▶ resume.status = queued ─▶ Celery chain
   extract (≤1 s) ─▶ parse (rule-based ≤1 s; Anthropic ≤10 s in Phase AI) ─▶ embed (≤0.5 s) ─▶ score (≤1 s)
   each step writes resume.stage + resume.stage_error; final = completed | failed
   SSE pushes each stage change; UI stops on completed or failed
   ─▶ review & confirm screen (user fixes low-confidence fields)
```

Targets without AI (D-013): p95 upload-to-completed **< 5 s**; rule-based parse **≥ 85%** on the
golden set, and the review screen closes the remaining gap. With AI (Phase AI): **≥ 95%**, p95 < 15 s.

## Code to delete (as replacements land)

| Delete | Replaced by | Task |
|---|---|---|
| `resume_service/multi_stage_parser.py`, `EnsembleParser` merge logic, `llm_service._heuristic_resume_parser` | `modules/resumes/parse.py` | R1.4 |
| `heuristic_parser.py` (1,370 lines) | rebuilt as the single rule-based engine in `modules/resumes/parse.py` (primary until Phase AI, fallback after) | R1.4 |
| `performance_optimizer.py`, `utils/cache.py` response cache, `utils/semantic_cache.py` | Redis + TanStack Query | R1.8 |
| `ml_scorer.py`, `prediction_engine.py`, `feedback_service.py`, `heuristic_ats_analyzer.py`, `ats_analyzer.py` | `modules/resumes/score.py` | R2.1 |
| `llm_service._heuristic_resume_optimizer`, `_heuristic_ats_analyzer`, `optimizer.py` | `modules/resumes/optimize.py` | R2.3 |
| 3 SentenceTransformer loaders, `integrations/vector_db.py` (Chroma), `chroma_db/` | `ai/embeddings.py` + pgvector | R1.7 |
| `services/evaluation_service.py`, Evaluation page | `Backend/eval/` script for developers | F0.6 |
| `resume_worker.add_delay_mock`, in-process pipeline fallback | required worker | R1.6 |
| Bootstrap | Tailwind only | P5.6 |

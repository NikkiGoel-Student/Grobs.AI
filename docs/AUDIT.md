# Feature audit

Baseline taken 2026-11-28 from code review, the backend log of a real run, and parsing one real
resume. Percentages are estimates except parsing and the timings, which were measured. "Now" was re-assessed on 2026-12-04 after the no-AI build (branch `feature/no-ai-completion`). Update the **Now** column
when a task changes a feature (CLAUDE.md §2.4).

Environment at baseline: no `.env` (no LLM key), no Redis, SQLite, 0 jobs in the database.

| ID | Feature | Baseline | Now (2026-12-04) | Evidence / what is still missing | Fixed by |
|---|---|---|---|---|---|
| A1 | Upload & processing pipeline | 45% | 90% | Celery chain with stages, always ends completed/failed, retry, sweep of stuck runs; 10 uploads p95 see ROADMAP R1.9. Missing: OCR not installed on the dev machine (scanned PDFs fail with a clear message) | R1.6, R1.7, R1.9 |
| A2 | Parsing accuracy | ~35% (measured) | golden 99.9% (34 files) | `python -m eval.parse_eval`. Synthetic set written by the parser's author (old parser: 69.8%); w09 copies the first real resume's layout. 2026-12-06: project sub-titles/status/links, school location, bracketed skills and labelled certificates fixed on that real resume. Still needs real anonymised resumes (Q7.10) | F0.5, R1.2–R1.5, Q7.6–Q7.9 |
| A3 | Skills saved to DB | broken | fixed | Skills live inside each resume's document; test `test_skills_are_kept_for_two_users_with_the_same_skill` | R1.3 |
| A4 | Resume preview | 40% | 95% | Preview is the HTML the PDF is made from; test `test_pdf_is_rendered_from_the_preview_html`; 3 templates; a resume that spills a little is set tighter to stay on one page (real resume 2 → 1 page). Missing: section order of the source (Q7.16) | R1.11, Q7.12 |
| A5 | Edit resume | 65% | 90% | Editor on the canonical schema, validation, versions + restore, re-score on save | R1.10 |
| A6 | ATS score | 40% | 90% | Fixed rubric, points + reason per item, no keyword part without a job; ongoing work may start with "Developing …" | R2.1, Q7.11 |
| A7 | ATS check vs job description | 45% | 90% | Matched/missing skills, required vs optional, no re-upload (test); first match after a restart 168 ms (model warmed at start) | R2.2, Q7.13 |
| A8 | Optimization (general / JD) | 10% | 85% | Rule-based suggestions with accept/edit/dismiss; tailoring reorders and adds only skills the user ticks | R2.3, R2.4 |
| A9 | Job search / recommendations | 5% | 90% | 7,796 real listings from 34 public boards (dev); hybrid FTS + vector search; recommendations with reasons, limited to the person's country (+ open remote) and level, settable in Settings; search filters by country. Search p95 297 ms (repeated phrases cached), ~350 ms for first-time phrases on this laptop. Ranking still favours skill overlap over role fit | J3.1–J3.4, Q7.3 |
| A10 | Saved jobs | 10% | 90% | Save/unsave, list, e2e journey | J3 |
| A11 | Application tracker | 75% | 90% | CRUD with validation, status filter, follow-up reminders | J3.4, P5.3 |
| A12 | Practice questions | 60% | 90% | 325 hand-written questions with outlines; picked by role, level and skills, with the reason shown; questions of the target role come before skill matches from other roles (real-resume test 2026-12-06) | I4.1, Q7.1 |
| A13 | Mock interview | 25% | 85% | Timer, dictation, attempts, coverage of outline, self-review checklist, sessions; no score without AI | I4.2, I4.3 |
| A14 | AI career chat | 5% | built, not live | Streams through the gateway; hidden until a key is set; not verified against the live API (no key). Without a key every AI route answers "unavailable" in ~20 ms (was 11 s for rewrites, freezing the API) | AI.5, Q7.2 |
| A15 | Auth | 75% | 95% | Reset + verification pages, token invalidation on password change, case-insensitive email, account deletion | P5.1 |
| A16 | Dashboard & analytics | 60% | 85% | Only counted values; null when there is no data | — |
| A17 | Notifications | 40% | 85% | Server-sent events (live in e2e), reminders, job-match digest | P5.3 |
| A18 | Calendar | 70% | 80% | Month view, CRUD, local dates | — |
| A19 | Subscriptions | 20% | 70% | Stripe Checkout, portal, signed idempotent webhooks, quotas; tested with signed events at the network edge only. Live Stripe test mode not run (no keys) | P5.4 |
| A20 | Admin dashboard | 35% | 85% | Real counts, pipeline p50/p95 and failures, users, job sources, health | P5.5 |
| A21 | Evaluation page | 0% (misleading) | removed | Replaced by `eval/parse_eval.py` | F0.6 |

## Cross-cutting issues

| ID | Issue | Fixed by |
|---|---|---|
| X1 | PII encrypted in columns but plaintext inside `parsed_data` JSON — fixed: the whole document is encrypted; test scans every resume table for plaintext | R1.3 ✓ |
| X2 | Sync LLM/CPU calls inside `async` endpoints — fixed: endpoints are sync (thread pool) or await async clients; parsing runs in the worker | R1.6 ✓ |
| X3 | In-memory cache and rate limiter — fixed: response cache deleted, limits in Redis | R1.8 ✓, P5.7 ✓ |
| X4 | Fake/placeholder output presented as real — fixed: random interview score, canned chat replies, landing-page claims ("10k+ users", "98% ATS success", company logos), fake admin uptime and Evaluation page removed; test `test_no_random_numbers_outside_question_choice` | F0.4 ✓, F0.6 ✓ |
| X5 | Tailwind + Bootstrap both loaded — fixed: Bootstrap removed | P5.6 ✓ |
| X6 | Tests mocked the broken parts — replaced: 297 tests on PostgreSQL, golden set, 9 Playwright journeys | F0.5 ✓, P6.1 |
| X7 | Not a git repository — no history or rollback | F0.1 |
| X8 | PyMuPDF is AGPL — removed from requirements | R1.2 ✓ |

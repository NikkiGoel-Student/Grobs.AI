# Feature audit

Baseline taken 2026-11-28 from code review, the backend log of a real run, and parsing one real
resume. Percentages are estimates except parsing, which was measured. Update the **Now** column
when a task changes a feature (CLAUDE.md §2.4).

Environment at baseline: no `.env` (no LLM key), no Redis, SQLite, 0 jobs in the database.

| ID | Feature | Baseline | Now | Main problems at baseline | Fixed by |
|---|---|---|---|---|---|
| A1 | Upload & processing pipeline | 45% | 45% | ~60 s per resume (4 s Redis probe, 12 s idle, 33 s model cold-load ×3); text extracted 2×, parsed 3×; UI polls forever on failure | R1.6, R1.7, R1.9 |
| A2 | Parsing accuracy | ~35% (measured) | ~35% | Weaker heuristic labelled "llm" overrides better parser; phone polluted by icon glyphs; summary lost; wrong role/dates; 7 fake projects; skills split inside brackets; certifications lost; verify/standardize stages broken even with a key | R1.2–R1.5 |
| A3 | Skills saved to DB | broken | broken | Skill skipped if any other user's resume has it | R1.3 |
| A4 | Resume preview | 40% | 40% | Mirrors parse errors; 60 s stale cache never invalidated on upload/pipeline; download = `window.print()` | R1.8, R1.10, R1.11 |
| A5 | Edit resume | 65% | 65% | ATS score never recalculated; download returns original file | R1.10, R2.2 |
| A6 | ATS score | 40% | 40% | Untrained "ML" model → rule-based; 50% default keyword match without a JD; scores pulled toward 50 | R2.1 |
| A7 | ATS check vs job description | 45% | 45% | Re-uploads the file every check → duplicate resumes + full pipeline | R2.2 |
| A8 | Optimization (general / JD) | 10% | 10% | Without key: generic text prepended, same 3 skills added to everyone, fake "projected score 75" | R2.3, R2.4 |
| A9 | Job search / recommendations / matching | 5% | 5% | 0 jobs: only paid APIs used for search, free sources never scheduled | J3.1–J3.4 |
| A10 | Saved jobs | 10% | 10% | Depends on A9 | J3.x |
| A11 | Application tracker | 75% | 75% | Works; only source of notifications | P5.3 |
| A12 | Practice questions | 60% | 60% | Random from static pool, not tailored | I4.1 |
| A13 | Mock interview | 25% | 25% | Score 0 / empty feedback without key; frontend shows random 60–89 on error; `/app/interview/mock/:id` route missing | I4.2, I4.3 |
| A14 | AI career chat | 5% | 5% | Every reply is a placeholder without key; blocking call | I4.4 |
| A15 | Auth | 70% | 75% | Register 5.6 s (Redis probe); bcrypt warning; forgot-password page is the login page | F0.3, P5.1 |
| A16 | Dashboard & analytics | 60% | 60% | Real queries, empty until jobs/data exist | J3.x |
| A17 | Notifications | 40% | 40% | 30 s polling; WebSocket unused; few events create notifications | P5.3 |
| A18 | Calendar | 70% | 70% | Basic CRUD, not deeply tested | P6.1 |
| A19 | Subscriptions | 20% | 20% | `Subscription.create` without payment method; no plan gating | P5.4 |
| A20 | Admin dashboard | 35% | 35% | Uptime and health checks hardcoded; 7 routes → same page | P5.5 |
| A21 | Evaluation page | 0% (misleading) | 0% | Real scores < 95 replaced by `random.randint(95, 99)` | F0.6 |

## Cross-cutting issues

| ID | Issue | Fixed by |
|---|---|---|
| X1 | PII encrypted in columns but plaintext inside `parsed_data` JSON | R1.3 |
| X2 | Sync LLM/CPU calls inside `async` endpoints block the whole server | R1.6, I4.4 |
| X3 | In-memory per-process cache and rate limiter (wrong with >1 worker, unbounded) | R1.8, P5.7 |
| X4 | Fake/placeholder output presented as real — backend AI calls fixed in F0.4 (explicit `unavailable`/`failed`, no placeholder replies, rule-based output labelled); fake UI numbers remain | F0.4 ✓, F0.6, R2.3 |
| X5 | Tailwind + Bootstrap both loaded | P5.6 |
| X6 | 276 tests pass but mock the broken parts; no ground-truth tests | F0.5 |
| X7 | Not a git repository — no history or rollback | F0.1 |
| X8 | PyMuPDF is AGPL | R1.2 |

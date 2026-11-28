# GrobsAI — Development Constitution

These rules govern every Claude session in this repository. They exist to keep development
moving forward in small, verified steps instead of looping. If a rule blocks the user's request,
say which rule and ask — do not silently break it.

## 1. Sources of truth

| File | What it is | Who changes it |
|---|---|---|
| `docs/ROADMAP.md` | The **only** work queue. Phases → tasks with IDs and acceptance criteria. | Claude ticks tasks and adds to *Inbox*; humans reorder/approve. |
| `docs/ARCHITECTURE.md` | Target architecture, module boundaries, what gets deleted. | Only via a decision in `DECISIONS.md`. |
| `docs/DECISIONS.md` | Numbered decisions (D-xxx). Accepted decisions are not re-argued. | Claude proposes; a human accepts. |
| `docs/AUDIT.md` | Baseline: each feature's working %, known problems. Updated when a task changes a feature. | Claude, after each task. |
| `docs/REUSE.md` | Libraries/services we adopt instead of writing our own. | Via a decision. |

Code that contradicts these documents is a bug in the code, not in the documents.

## 2. Session ritual

1. Read `docs/ROADMAP.md`. Work on the task the user names, or else the first unchecked task of the
   current phase. **One task per session and per branch** (`task/<ID>-short-name`).
2. Before editing, state: task ID, acceptance criteria, files you expect to touch, how you will verify.
3. Do the work. Keep the diff inside the task. Anything else you notice goes to the ROADMAP *Inbox*
   with one line — do not fix it now.
4. Verify (section 5). Then update ROADMAP (tick + one-line note), AUDIT (new %), and commit
   with the task ID in the message (`R1.3: parse resumes with one structured LLM call`).
5. End with a short report: what changed, evidence it works, what is left.

## 3. Product law (non-negotiable)

- **The core works with no AI key** (D-013). Upload, parse, review, edit, score, export, jobs,
  tracking and interview practice must be complete without AI. AI (Anthropic, D-002) is an
  upgrade added in Phase AI; never make a core journey depend on it.
- **No fabricated output.** No random scores, hardcoded metrics, placeholder "AI" replies, made-up
  "projected" scores or "calibrated" accuracy. If a number is shown to a user, it was computed from
  their data.
- **No silent fallback.** When AI is unavailable or a step fails, the API returns an explicit state
  (`status: "unavailable" | "failed" | "degraded"`, with a reason) and the UI shows it. A rule-based
  result may be shown only if it is labelled as such.
- **Never invent resume facts.** Optimization may rephrase and reorder what the user wrote and may
  *suggest* additions; it never adds skills, employers, dates or numbers on its own.
- **Every async status ends.** Anything the UI waits for reaches `completed` or `failed` with a
  message; the UI stops waiting on both.
- **Accuracy claims need an eval.** Do not write "95% accurate" anywhere unless
  `cd Backend; python -m eval.parse_eval` (ROADMAP F0.5) shows it.

## 4. Engineering rules

- **Follow `docs/ARCHITECTURE.md`.** New code goes in `Backend/app/modules/<module>/`. Old code is
  replaced in place step by step (strangler pattern): when the new path works, **delete the old
  path in the same task**. No second copy of anything (parsers, embedding models, LLM clients).
- **One AI gateway** (`app/ai/`). No other file imports `anthropic` (or any LLM SDK) or loads
  an embedding model. Before writing any code against the Anthropic API, load the `claude-api`
  skill for current model IDs and SDK usage — do not write model names from memory.
- **One canonical resume schema** (`app/modules/resumes/schema.py`, D-003). Parser output, DB, API,
  preview, editor and PDF all use it. No ad-hoc dict shapes.
- **Async endpoints never block.** LLM calls, parsing, embeddings and PDF rendering run in worker
  tasks or are awaited through async clients. No `requests`/sync SDK calls inside `async def`.
- **Status lives in the database**, not in memory. No per-process caches for user data; cache
  only immutable things (model weights, content-hash keyed LLM results) or use Redis.
- **Personal data is encrypted at rest**, including inside JSON columns.
- **Every model change has an Alembic migration** in the same commit.
- **No new dependency** without a line in `DECISIONS.md` (name, licence, why). Check the licence:
  AGPL/GPL packages need explicit human approval because this is a hosted product.
- Prefer deleting code to adding it. Do not add abstractions "for later".

## 5. Definition of Done

A task is done only when **all** are true:

1. Its acceptance criteria in ROADMAP are met, each with evidence (test name, command output,
   or observed behaviour).
2. New behaviour has tests. Parsing/scoring/AI changes are checked against the golden set
   (`Backend/tests/golden/`) and must not lower any field score.
3. These pass: `cd Backend; pytest tests -q` · `cd Frontend; npm run lint; npm run build`.
4. The feature was run for real (start the app, use it the way a user would) — not only unit tests.
5. Docs updated (ROADMAP tick, AUDIT %, DECISIONS if a choice was made).

Never tick a task without evidence. "Should work" is not evidence.

## 6. Anti-loop rules

- **Two strikes.** If the same approach fails twice, stop. Write in the task's *Notes* what was
  tried and what happened, then ask the human. Do not try a third variation of the same idea.
- **No scope creep.** If the task turns out bigger than its acceptance criteria, finish the
  smallest useful part, then split the rest into new ROADMAP tasks.
- **No re-litigating.** Accepted decisions stand. To change one, propose a new D-xxx that
  supersedes it and wait for acceptance.
- **Don't chase green by weakening checks.** Never delete, skip or loosen a failing test or
  golden threshold to finish a task; report it instead.
- **Blocked = say so.** Missing API key, service down, unclear requirement → stop and ask; do not
  build a workaround that hides the gap.
- **No mocks of the thing under test.** Mock external services (LLM HTTP, Stripe, job APIs) at the
  network edge only, with recorded responses.

## 7. Environment

- Windows 11, PowerShell (no `&&` in Windows PowerShell 5.1 — use `;`). Git Bash also available.
- Backend: `cd Backend; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --reload`
- Worker: `cd Backend; celery -A app.workers.celery_app worker -P solo -l info` (`-P solo` on Windows)
- Use `127.0.0.1`, not `localhost`, in service URLs: on Windows `localhost` tries IPv6 first and
  adds ~2 s to every new connection.
- Services (Postgres + Redis) for dev: `docker compose -f docker-compose.dev.yml up -d` (ROADMAP F0.3)
- Frontend: `cd Frontend; npm run dev` → http://localhost:5173
- Tests: `cd Backend; $env:ENVIRONMENT="testing"; pytest tests -q`
- Secrets live in `Backend/.env` (never committed, never printed in output).

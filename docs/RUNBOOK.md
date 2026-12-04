# Runbook

How to run, check, back up and recover GrobsAI. Commands are for Windows PowerShell unless marked.

## 1. Local development

```powershell
docker compose -f docker-compose.dev.yml up -d --build      # PostgreSQL + pgvector, Redis, PDF renderer
cd Backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload                                # API on http://127.0.0.1:8000
# second terminal, Backend folder, venv active:
celery -A app.workers.celery_app worker -P solo -Q high,default,low -l info
# optional third terminal: the schedule (job ingestion every 6 h, reminders, stuck-run sweep)
celery -A app.workers.celery_app beat -l info
# fourth terminal:
cd Frontend; npm install; npm run dev                        # http://localhost:5173
```

First jobs without waiting for the schedule: Admin → Job sources → "Read all boards now", or
`python -c "from app.modules.jobs.tasks import ingest; ingest.delay()"`.

Make yourself admin: `python cli.py create-user --email you@example.com --password ... --name "You" --admin`
(or set `is_admin` in the `users` table).

Restart the worker after every code change: it does not reload. `celery ... worker` started before a change runs old code.

## 2. Checks

| Check | Command | Expected |
|---|---|---|
| Ready | `curl http://127.0.0.1:8000/health/ready` | `"status":"ready"`, `workers` ≥ 1 |
| Unit and API tests | `cd Backend; pytest tests -q` | all pass (uses database `grobsai_test`) |
| Parsing accuracy | `cd Backend; $env:ENVIRONMENT="testing"; python -m eval.parse_eval` | overall ≥ 97% |
| Migrations | `alembic upgrade head; alembic check` | "No new upgrade operations detected" |
| Frontend | `cd Frontend; npm run lint; npm run build` | no errors |
| End to end | `cd Frontend; npx playwright test` | all pass (starts its own API, worker and frontend on ports 8010/4173, database `grobsai_e2e`) |
| Load | see section 6 | p95 within targets |

## 3. Production (Docker Compose)

```bash
cp .env.example .env            # fill in every REQUIRED value; also Backend/.env.example lists all settings
docker compose up -d --build    # db, redis, backend (runs migrations), worker, beat, frontend on :8080
```

Put TLS in front (Caddy, Traefik or a cloud load balancer) and set `APP_URL`, `CORS_ORIGINS` to the public address.
Stripe webhook: `https://<domain>/api/subscriptions/webhook`, events `customer.subscription.*`, `invoice.paid`,
`invoice.payment_failed`. Exactly one `beat` container.

## 4. Backups and restore drill

Back up two things: the database and the uploaded files (`uploads` volume, or the S3 bucket).

```bash
# nightly (bash, on the host)
docker compose exec -T db pg_dump -U grobs -Fc grobsai > backup/grobsai-$(date +%F).dump
docker run --rm -v grobsai_uploads:/u -v "$PWD/backup":/b alpine tar czf /b/uploads-$(date +%F).tgz -C /u .
```

Keep `ENCRYPTION_KEY` in a password manager, separately from the backups: without it the resumes in a backup cannot be read.

Restore drill (do it once before launch, then every quarter), into a scratch database, never over production:

```bash
docker compose exec -T db createdb -U grobs restore_check
docker compose exec -T db pg_restore -U grobs -d restore_check < backup/grobsai-YYYY-MM-DD.dump
docker compose exec -T db psql -U grobs -d restore_check -c "select count(*) from users; select count(*) from resumes; select version_num from alembic_version;"
docker compose exec -T db dropdb -U grobs restore_check
```

Done locally on 2026-12-04 on the end-to-end database (25 MB dump; users, resumes, 7,796 jobs with vectors and the schema version restored identically). A drill on production backups still has to be run.

## 5. Incidents

| Symptom | Look at | Usual cause and fix |
|---|---|---|
| Uploads stay "queued" | `/health/ready` → `workers` | Worker not running or crashed: start it. Stuck runs are marked failed after 5 minutes (beat). |
| Many failed uploads | Admin → Overview → Most frequent failures | Read the message; scanned PDFs need Tesseract in the image. |
| "PDF export is not available" | `/health/ready` → `features.pdf` | Windows dev: start the `pdf` container; Docker: Pango missing from image. |
| No new jobs | Admin → Job sources | A board changed its address (HTTP 404) or blocks us (403): fix or remove it in `Backend/config/job_sources.yaml`. |
| Emails not arriving | API log: `Email '...' not sent` / `failed` | `SMTP_HOST` empty or wrong credentials. |
| Payments not activating | Stripe dashboard → webhook deliveries | Wrong `STRIPE_WEBHOOK_SECRET` (400 in the log) or endpoint unreachable. |
| 429 for everyone behind one proxy | Gunicorn `FORWARDED_ALLOW_IPS` | The proxy address is not trusted, so all users share its IP. |

Every response has an `X-Request-ID` header; the same id is in each API log line of that request.

Rollback: `docker compose up -d` with the previous image tag. Migrations in this release are additive, so the previous
code runs on the new schema. Run `alembic downgrade` only if a migration itself is the problem.

## 6. Load test

```powershell
cd Backend
locust -f tests/locustfile.py --host http://127.0.0.1:8000 --headless -u 250 -r 25 -t 3m
```
Users are split 1:4 into uploaders and readers. Measured locally (one laptop, 1 worker with 4 threads): 0 failures at 161 req/s, but one worker completes only about 0.3 resumes/s, so 50 simultaneous uploaders wait ~90 s. Scale workers with upload volume (`--concurrency`, more worker containers).

## 7. Retired tables (needs owner approval, D-018)

The tables `education, experience, projects, skills, job_skills, job_embeddings, resume_contents, resume_analyses` and the
columns in `Backend/migrations/retired.py` are no longer used. Before dropping them: take a backup, confirm that every
resume has a `document` (`select count(*) from resumes where document is null` = 0, or re-process those files), then
write migration 0004 that drops them and empty `retired.py`.

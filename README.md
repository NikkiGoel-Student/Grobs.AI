# GrobsAI

Career platform: resume upload, review and editing, transparent resume scoring, job matching on real listings, application tracking and interview practice. The core works without any AI key (D-013); AI features turn on when `ANTHROPIC_API_KEY` is set.

Operations, backups and incident notes: [docs/RUNBOOK.md](docs/RUNBOOK.md).

| Directory   | Contents |
|-------------|----------|
| `Backend/`  | FastAPI API, Celery workers, Alembic migrations, tests |
| `Frontend/` | React (Vite) single-page app |

## Local development

**Services** (PostgreSQL with pgvector, Redis, and a WeasyPrint container for PDF export on Windows) — requires Docker Desktop:

```powershell
docker compose -f docker-compose.dev.yml up -d --build
```

**Backend**

```powershell
cd Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env        # defaults match docker-compose.dev.yml
alembic upgrade head          # create/upgrade the schema (the only way the schema is managed)
uvicorn app.main:app --reload
```

In a second terminal, start the background worker (resume processing, job ingestion, emails). Restart it after code changes: it does not reload.
For the schedule (job ingestion every 6 hours, reminders) also run `celery -A app.workers.celery_app beat -l info`.

```powershell
cd Backend; .\.venv\Scripts\Activate.ps1
celery -A app.workers.celery_app worker -P solo -Q high,default,low -l info
```

PostgreSQL and Redis are required: the API refuses to start, with instructions, if either is
unreachable. `GET /health/ready` shows database, Redis and worker status. Use `127.0.0.1` rather
than `localhost` in service URLs on Windows (`localhost` adds ~2 s per connection).

**Frontend**

```bash
cd Frontend
npm install
npm run dev                   # http://localhost:5173, talks to http://127.0.0.1:8000
```

**Tests**

```bash
cd Backend && pytest tests -q                         # PostgreSQL database grobsai_test (created by the tests)
cd Backend && ENVIRONMENT=testing python -m eval.parse_eval   # parsing accuracy on the golden set
cd Frontend && npm run lint && npm run build
cd Frontend && npx playwright test                   # whole journeys in a real browser (database grobsai_e2e)
```

## Production deployment (Docker Compose)

The stack runs PostgreSQL, Redis, the API (gunicorn + uvicorn workers), a Celery worker, Celery beat and nginx serving the frontend and proxying `/api` (including the `/api/events` stream) on the same origin.

```bash
cp .env.example .env          # fill in every REQUIRED value
docker compose up -d --build
```

The app is served on `http://localhost:${HTTP_PORT}` (default 8080). Put a TLS-terminating proxy or load balancer in front of it.

- **Migrations** run automatically when the `backend` container starts (`alembic upgrade head`).
- **Health checks**: `GET /health` (liveness) and `GET /health/ready` (database and Redis reachable).
- **Safety check at startup**: with `ENVIRONMENT=production` the backend refuses to start if secrets are missing or placeholders, if `REFRESH_SECRET_KEY` equals `SECRET_KEY`, if `ENCRYPTION_KEY` is not a valid Fernet key, if the database is SQLite, if `REDIS_URL` is unset, if `DEBUG` is on, or if `CORS_ORIGINS` contains `*`.
- **API docs** (`/docs`) are off in production unless `ENABLE_DOCS=true`.
- **Back up** the `postgres_data` and `uploads` volumes, and keep `ENCRYPTION_KEY` safe: encrypted resume fields cannot be read without it.
- **Admin users** are created with `docker compose exec backend python cli.py create-user --email ... --password ... --name ... --admin`.
- **Stripe** (optional): point a webhook at `/api/subscriptions/webhook` and set `STRIPE_WEBHOOK_SECRET`. Subscriptions only become active after Stripe confirms payment.

### Upgrading an existing database

The migration history was replaced by a single baseline (`Backend/migrations/versions/0001_baseline_baseline_schema.py`) because the old revisions no longer matched the models. A database that already has the full schema (for example one created by the app in development) should be marked as current rather than migrated:

```bash
cd Backend && alembic stamp head
```

See `Backend/migrations/legacy_versions/README.md` for details.

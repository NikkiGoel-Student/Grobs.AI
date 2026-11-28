# GrobsAI

AI-powered career platform: resume parsing and ATS scoring, job matching, application tracking and interview preparation.

| Directory   | Contents |
|-------------|----------|
| `Backend/`  | FastAPI API, Celery workers, Alembic migrations, tests |
| `Frontend/` | React (Vite) single-page app |

## Local development

**Services** (PostgreSQL with pgvector, Redis) — requires Docker Desktop:

```powershell
docker compose -f docker-compose.dev.yml up -d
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

In a second terminal, start the background worker (resume processing, emails):

```powershell
cd Backend; .\.venv\Scripts\Activate.ps1
celery -A app.workers.celery_app worker -P solo -l info
```

PostgreSQL and Redis are required: the API refuses to start, with instructions, if either is
unreachable. `GET /health/ready` shows database, Redis and worker status. Use `127.0.0.1` rather
than `localhost` in service URLs on Windows (`localhost` adds ~2 s per connection).

**Frontend**

```bash
cd Frontend
npm install
npm run dev                   # http://localhost:5173, talks to http://localhost:8000
```

**Tests**

```bash
cd Backend && ENVIRONMENT=testing pytest tests
cd Frontend && npm run lint && npm run build
```

## Production deployment (Docker Compose)

The stack runs PostgreSQL, Redis, the API (gunicorn + uvicorn workers), a Celery worker and nginx serving the frontend and proxying `/api` and `/ws` on the same origin.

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

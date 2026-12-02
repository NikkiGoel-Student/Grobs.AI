import { defineConfig, devices } from '@playwright/test';
import path from 'node:path';

// Runs the real stack (API, worker, built frontend) against its own database, Redis databases, ports and
// mail sink. Needs the dev services: docker compose -f docker-compose.dev.yml up -d
const backend = path.resolve(import.meta.dirname, '../Backend');
const py = process.env.E2E_PYTHON || path.join(backend, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
const API = 'http://127.0.0.1:8010';
const APP = 'http://127.0.0.1:4173';
export const MAIL = path.resolve(import.meta.dirname, 'test-results-mail');
const env = {
  ENVIRONMENT: 'development', LOG_FILE: '', APP_URL: APP, CORS_ORIGINS: APP, PYTHONPATH: backend,
  SQLALCHEMY_DATABASE_URL: process.env.E2E_DATABASE_URL || 'postgresql://grobsai:grobsai_dev@127.0.0.1:5432/grobsai_e2e',
  REDIS_URL: 'redis://127.0.0.1:6379/5', CELERY_BROKER_URL: 'redis://127.0.0.1:6379/6', UPLOAD_DIR: 'uploads_e2e',
  SECRET_KEY: 'e2e-secret-key-e2e-secret-key-e2e-1', REFRESH_SECRET_KEY: 'e2e-refresh-key-e2e-refresh-key-e2e', ENCRYPTION_KEY: '',
  PDF_RENDER_URL: process.env.E2E_PDF_URL ?? 'http://127.0.0.1:8090/', ANTHROPIC_API_KEY: '', STRIPE_SECRET_KEY: '', STRIPE_WEBHOOK_SECRET: '',
  SMTP_HOST: '127.0.0.1', SMTP_PORT: '2525', SMTP_USER: '', SMTP_STARTTLS: 'false', AUTH_RATE_LIMIT_PER_MINUTE: '1000', RATE_LIMIT_PER_MINUTE: '20000',
};
const q = (s) => `"${s}"`;

export default defineConfig({
  testDir: 'e2e', timeout: 90_000, expect: { timeout: 15_000 }, fullyParallel: false, workers: 1, retries: 0,
  reporter: [['list']],
  use: { baseURL: APP, trace: 'retain-on-failure', screenshot: 'only-on-failure', permissions: [] },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'mobile', use: { ...devices['Pixel 7'] }, testMatch: /pages\.spec/ },
  ],
  webServer: [
    { command: `${q(py)} tests/smtp_sink.py 2525 ${q(MAIL)}`, cwd: backend, port: 2525, env },
    { command: `${q(py)} -m alembic upgrade head && ${q(py)} -m tests.e2e_seed && ${q(py)} -m uvicorn app.main:app --port 8010`, cwd: backend, url: `${API}/health/ready`, timeout: 300_000, env },
    { command: `${q(py)} -m celery -A app.workers.celery_app worker -P solo -Q high,default,low -l warning`, cwd: backend, env, wait: { stdout: /ready|worker/i } },
    { command: 'npx vite build --outDir dist-e2e --logLevel error && npx vite preview --outDir dist-e2e --host 127.0.0.1 --port 4173 --strictPort', url: APP, timeout: 240_000, env: { VITE_API_URL: API } },
  ],
});

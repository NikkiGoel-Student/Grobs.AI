"""Gunicorn configuration for the GrobsAI API (values overridable via environment)."""
import os

bind = f"{os.getenv('HOST', '0.0.0.0')}:{os.getenv('PORT', '8000')}"

# The API holds no models (the worker does); scale with CPU cores.
workers = int(os.getenv("WEB_CONCURRENCY", "2"))
worker_class = "uvicorn.workers.UvicornWorker"

# Event streams are long-lived; requests themselves are short.
timeout = int(os.getenv("GUNICORN_TIMEOUT", "180"))
graceful_timeout = 30
keepalive = 5

# Recycle workers periodically to contain memory growth.
max_requests = int(os.getenv("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = 100

# Trust X-Forwarded-* from the reverse proxy so client IPs (rate limiting, logs) are correct.
# Restrict to the proxy's address when the API is reachable from anywhere else.
forwarded_allow_ips = os.getenv("FORWARDED_ALLOW_IPS", "*")

accesslog = None  # the app logs each request itself
errorlog = "-"
loglevel = os.getenv("LOG_LEVEL", "info").lower()

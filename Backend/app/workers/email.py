"""Transactional email. The result says what happened: sent, not_configured or failed."""
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from functools import lru_cache
from html import unescape
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from app.core.config import settings
from app.core.logging import get_logger
from app.workers.celery_app import celery

logger = get_logger(__name__)
SUBJECTS = {
    "welcome": "Welcome to {app}: please confirm your email",
    "verify": "Confirm your email address",
    "password_reset": "Reset your {app} password",
    "password_changed": "Your {app} password was changed",
    "resume_ready": "Your resume is ready to review",
    "account_deleted": "Your {app} account was deleted",
}


@lru_cache(maxsize=1)
def _env():
    return Environment(loader=FileSystemLoader(str(Path(__file__).resolve().parents[2] / "templates" / "emails")), autoescape=True)


def _plain(html: str) -> str:
    """Text version of the email; links keep their address."""
    body = re.sub(r"<style.*?</style>", "", html, flags=re.S)
    body = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>([^<]*)</a>', r"\2: \1", body)
    return re.sub(r"\n{3,}", "\n\n", unescape(re.sub(r"<[^>]+>", "", body))).strip()


def configured() -> bool:
    return bool(settings.SMTP_HOST)


def deliver(to: str, template: str, data: dict) -> str:
    """Send one email; raises smtplib/OS errors so the task can retry."""
    if not configured():
        logger.warning(f"Email '{template}' not sent: SMTP_HOST is not set")
        return "not_configured"
    app = settings.APP_NAME.replace(" Backend", "")
    html = _env().get_template(f"{template}.html").render(app=app, app_url=settings.APP_URL, **data)
    msg = MIMEMultipart("alternative")
    msg["From"], msg["To"], msg["Subject"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>", to, SUBJECTS[template].format(app=app)
    msg.attach(MIMEText(_plain(html), "plain"))
    msg.attach(MIMEText(html, "html"))
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as server:
        if settings.SMTP_STARTTLS:
            server.starttls()
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD or "")
        server.send_message(msg)
    logger.info(f"Email '{template}' sent")
    return "sent"


@celery.task(name="email.send", bind=True, max_retries=3)
def send_email(self, to: str, template: str, data: dict):
    try:
        return deliver(to, template, data)
    except (smtplib.SMTPException, OSError) as exc:
        logger.error(f"Email '{template}' failed ({type(exc).__name__}), attempt {self.request.retries + 1}")
        if celery.conf.task_always_eager:
            return "failed"
        raise self.retry(exc=exc, countdown=30 * 2 ** self.request.retries)

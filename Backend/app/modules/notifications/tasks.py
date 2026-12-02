"""Daily reminders: interviews in the calendar and application follow-ups due today."""
from datetime import date

from app.database.session import SessionLocal
from app.models import CalendarEvent, JobApplication, Notification
from app.modules.notifications.service import notify
from app.workers.celery_app import celery


@celery.task(name="notifications.reminders")
def reminders(today: str = None):
    today = today or date.today().isoformat()
    sent = 0
    with SessionLocal() as db:
        def once(user_id, title, message, url):
            # beat may run twice in a day after a restart
            exists = db.query(Notification.id).filter(Notification.user_id == user_id, Notification.title == title, Notification.message == message,
                                                      Notification.created_at >= today).first()
            if exists:
                return 0
            notify(db, user_id, title, message, "info", url)
            return 1

        for e in db.query(CalendarEvent).filter(CalendarEvent.date == today, CalendarEvent.status == "scheduled").all():
            sent += once(e.user_id, "Today in your calendar", f"{e.title}" + (f" at {e.time}" if e.time else ""), "/app/calendar")
        for a in db.query(JobApplication).filter(JobApplication.follow_up_date.like(f"{today}%")).all():
            sent += once(a.user_id, "Follow up today", f"{a.job_title} at {a.company}", "/app/jobs/tracker")
    return sent

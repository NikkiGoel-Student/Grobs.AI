"""
Prepare the end-to-end test database: migrations, an admin, and (only when there are no jobs) a few
listings. Refuses to run on a database whose name does not end in _e2e.
"""
import sys
from datetime import date

from app.core.config import settings
from app.core.security import get_password_hash
from app.database.session import SessionLocal
from app.models import Job, User
from app.modules.jobs.tasks import embed_missing, store

if not settings.SQLALCHEMY_DATABASE_URL.split("?")[0].endswith("_e2e"):
    sys.exit("e2e_seed only runs on a database named *_e2e")
with SessionLocal() as db:
    if not db.query(User).filter(User.email == "admin@e2e.example.com").first():
        db.add(User(email="admin@e2e.example.com", hashed_password=get_password_hash("Admin-e2e-pass1"), full_name="E2E Admin", is_admin=True, is_active=True))
        db.commit()
    if not db.query(Job.id).first():
        body = "We are looking for a {t}. Requirements: {s}. You will work with a friendly team on real products used every day."
        rows = [("Data Analyst", "SQL, Python, Power BI, Excel and Tableau"), ("Backend Developer", "Python, FastAPI, PostgreSQL and Docker"), ("Data Engineer", "SQL, Airflow, dbt, Snowflake and Python"),
                ("Frontend Developer", "React, TypeScript, CSS and Jest"), ("Product Manager", "Roadmapping, SQL, A/B testing and stakeholder management")]
        store(db, [{"title": t, "company": f"E2E Test Company {i}", "location": "Remote", "job_link": f"https://example.com/e2e-job/{i}", "description": body.format(t=t, s=s),
                    "posted_date": date.today().isoformat(), "source": "E2E test data", "job_type": "Full-time", "salary_range": "", "remote": True} for i, (t, s) in enumerate(rows)])
        embed_missing()
print("e2e database ready")

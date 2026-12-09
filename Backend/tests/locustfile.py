"""
Load test (P6.2): uploaders and readers against a running API and worker.

    locust -f tests/locustfile.py --host http://127.0.0.1:8000 --headless -u 250 -r 25 -t 3m

Never point this at production: it registers accounts and uploads files.
"""
import random
import time
import uuid
from pathlib import Path

from locust import HttpUser, between, events, task

GOLDEN = Path(__file__).parent / "golden"
FILES = [p for p in GOLDEN.iterdir() if p.suffix in (".pdf", ".docx") and p.stem != "g15"]
PIPELINE_MS: list = []


class Base(HttpUser):
    abstract = True

    def on_start(self):
        r = self.client.post("/api/auth/register", json={"email": f"load-{uuid.uuid4().hex}@example.com", "password": "Load-test-pass-1"}, name="register")
        self.client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        self.resume_id = None


class Uploader(Base):
    weight = 1
    wait_time = between(5, 10)

    @task
    def upload_until_done(self):
        f = random.choice(FILES)
        t = time.perf_counter()
        r = self.client.post("/api/resumes/upload", files={"file": (f.name, f.read_bytes())}, name="upload")
        if r.status_code != 202:
            return
        rid = r.json()["id"]
        while time.perf_counter() - t < 120:
            stage = self.client.get(f"/api/resumes/{rid}", name="resume (poll)").json()["stage"]
            if stage in ("completed", "failed"):
                PIPELINE_MS.append(1000 * (time.perf_counter() - t))
                events.request.fire(request_type="PIPELINE", name=f"upload to {stage}", response_time=PIPELINE_MS[-1], response_length=0,
                                    exception=None if stage == "completed" else Exception("failed"), context={})
                break
            time.sleep(0.25)
        self.client.delete(f"/api/resumes/{rid}", name="delete resume")


class Reader(Base):
    weight = 4
    wait_time = between(1, 3)

    @task(4)
    def search(self):
        self.client.get("/api/jobs/search", params={"q": random.choice(["python", "data analyst", "react", "sales", "nurse", "remote"])}, name="job search")

    @task(2)
    def dashboard(self):
        self.client.get("/api/users/me/dashboard", name="dashboard")

    @task(1)
    def lists(self):
        self.client.get("/api/resumes", name="resume list")
        self.client.get("/api/notifications", name="notifications")

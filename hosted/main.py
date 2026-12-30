import os
import re
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

app = FastAPI(docs_url=None, redoc_url=None)


def database():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10, prepare_threshold=None)


@app.on_event("startup")
def setup():
    with database() as db:
        db.execute("SELECT pg_advisory_xact_lock(679208)")
        db.execute("CREATE TABLE IF NOT EXISTS daily_usage(day date PRIMARY KEY, total bigint NOT NULL)")


@app.get("/api/health")
def health():
    with database() as db:
        db.execute("SELECT total FROM daily_usage LIMIT 1")
    return {"status": "ok", "database": "connected"}


def record():
    with database() as db:
        db.execute("""INSERT INTO daily_usage VALUES((now() at time zone 'utc')::date, 1)
                      ON CONFLICT (day) DO UPDATE SET total=daily_usage.total+1""")


from ats_service import score_resume


class Input(BaseModel):
    job: str = Field(min_length=1, max_length=12000)
    summary: str = Field(max_length=4000)
    skills: str = Field(max_length=4000)
    experience: str = Field(max_length=12000)


@app.post("/api/score")
def compare(data: Input):
    resume = {"summary": data.summary, "skills": [data.skills],
              "experience_entries": [{"bullets": [data.experience]}]}
    result = score_resume(resume, data.job)
    record()
    return {"score": result["score"], "found": result["matched_keywords"], "missing": result["missing_keywords"]}


app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))

import hashlib, hmac, json, os
from pathlib import Path

import psycopg
import redis
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from api import dashboard, deployments

DB_URL = os.environ["DATABASE_URL"]
SECRET = os.environ["WEBHOOK_SECRET"].encode()
queue = redis.Redis.from_url(os.environ["REDIS_URL"])
app = FastAPI()
app.include_router(dashboard.router)
app.include_router(deployments.router)


class ReviewRequest(BaseModel):  # like a DTO with validation
    repo: str = Field(pattern=r"^[\w.-]+/[\w.-]+$")
    pr_number: int = Field(gt=0)
    commit_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    branch: str = Field(min_length=1)


@app.on_event("startup")
def create_table():
    with psycopg.connect(DB_URL) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id SERIAL PRIMARY KEY,
            repo TEXT NOT NULL,
            pr_number INT NOT NULL,
            commit_sha TEXT NOT NULL,
            branch TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'RECEIVED',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (repo, pr_number, commit_sha))""")
    dashboard.create_tables()
    deployments.create_table()


def verify(body: bytes, signature: str):
    expected = "sha256=" + hmac.new(SECRET, body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(401, "bad signature")


@app.post("/api/reviews", status_code=202)
async def create_review(request: Request, x_signature_256: str = Header("")):
    body = await request.body()
    verify(body, x_signature_256)  # check the sender before reading the data
    try:
        r = ReviewRequest(**json.loads(body))
    except (ValueError, TypeError, ValidationError):
        raise HTTPException(422, "bad payload")

    key = (r.repo, r.pr_number, r.commit_sha)
    with psycopg.connect(DB_URL) as db:
        db.execute("""INSERT INTO reviews (repo, pr_number, commit_sha, branch)
                      VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                   (*key, r.branch))
        review_id, status = db.execute(
            """SELECT id, status FROM reviews
               WHERE repo=%s AND pr_number=%s AND commit_sha=%s""", key).fetchone()

    if status != "RECEIVED":
        return {"review_id": review_id, "status": status, "duplicate": True}

    # RECEIVED means not queued yet, so a retry after a Redis failure still works
    queue.lpush("reviews", review_id)
    with psycopg.connect(DB_URL) as db:
        db.execute("UPDATE reviews SET status='QUEUED' WHERE id=%s AND status='RECEIVED'", (review_id,))
    return {"review_id": review_id, "status": "QUEUED", "duplicate": False}


@app.post("/api/deployments", status_code=202)
async def create_deployment(request: Request, x_signature_256: str = Header("")):
    body = await request.body()
    verify(body, x_signature_256)
    try:
        merge = deployments.Merge(**json.loads(body))
    except (ValueError, TypeError, ValidationError):
        raise HTTPException(422, "bad payload")
    return deployments.record(merge)


UI = Path(__file__).resolve().parent.parent / "dashboard_dist"
if UI.is_dir():  # last, so the API routes above are matched first
    app.mount("/", StaticFiles(directory=UI, html=True))

"""Records merged pull requests and the approval that lets the deployer apply them."""
import os

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.dashboard import Decision, current_user, query

DB_URL = os.environ["DATABASE_URL"]
REPOS = {r.strip() for r in os.environ.get("DEPLOY_REPOS", "").split(",") if r.strip()}  # empty = off
BRANCH = os.environ.get("DEPLOY_BRANCH") or "main"
router = APIRouter(prefix="/api/deployments")


class Merge(BaseModel):
    repo: str = Field(pattern=r"^[\w.-]+/[\w.-]+$")
    pr_number: int = Field(gt=0)
    head_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    merge_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    branch: str = Field(min_length=1)


def create_table():
    with psycopg.connect(DB_URL) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS deployments (
            id SERIAL PRIMARY KEY, repo TEXT NOT NULL, pr_number INT NOT NULL,
            head_sha TEXT NOT NULL, merge_sha TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'MERGED', changes JSONB NOT NULL DEFAULT '[]',
            message TEXT NOT NULL DEFAULT '', decided_by TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE (repo, merge_sha))""")


def record(m: Merge):
    """Called only after the signature check in main.py."""
    if m.repo not in REPOS or m.branch != BRANCH:
        return {"skipped": "deployment is not turned on for this repo and branch"}
    review = query("""SELECT id, status, (SELECT decision FROM decisions d WHERE d.review_id = r.id
                      ORDER BY d.id DESC LIMIT 1) AS decision FROM reviews r
                      WHERE repo=%s AND pr_number=%s AND commit_sha=%s""", m.repo, m.pr_number, m.head_sha)
    if not review or review[0]["status"] != "PASSED" or review[0]["decision"] == "rejected":
        raise HTTPException(409, "the merged commit has no passed review, or it was rejected")
    with psycopg.connect(DB_URL) as db:
        new = db.execute("""INSERT INTO deployments (repo, pr_number, head_sha, merge_sha) VALUES (%s,%s,%s,%s)
                            ON CONFLICT DO NOTHING RETURNING id""",
                         (m.repo, m.pr_number, m.head_sha, m.merge_sha)).fetchone()
        if not new:
            return {"duplicate": True}
        db.execute("""UPDATE deployments SET status='SUPERSEDED' WHERE repo=%s AND id<%s
                      AND status IN ('MERGED','PLANNING','AWAITING_APPROVAL','APPROVED')""", (m.repo, new[0]))
    return {"deployment_id": new[0]}


@router.get("")
def deployments(user: str = Depends(current_user)):
    return query("SELECT * FROM deployments ORDER BY id DESC LIMIT 20")


@router.post("/{deployment_id}/decision")
def decide(deployment_id: int, body: Decision, user: str = Depends(current_user)):
    status = "APPROVED" if body.decision == "approved" else "REJECTED"
    with psycopg.connect(DB_URL) as db:
        done = db.execute("""UPDATE deployments SET status=%s, decided_by=%s
                             WHERE id=%s AND status='AWAITING_APPROVAL'""", (status, user, deployment_id))
        if done.rowcount != 1:
            raise HTTPException(409, "this deployment is not waiting for approval")
    return {}

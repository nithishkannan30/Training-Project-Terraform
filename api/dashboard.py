"""Login, review history and approvals for the dashboard."""
import base64, hashlib, hmac, json, os, time

import psycopg
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

DB_URL = os.environ["DATABASE_URL"]
# DASHBOARD_USERS="nithish:some-password,teammate:other-password". Empty means nobody can log in.
USERS = dict(u.strip().split(":", 1) for u in os.environ.get("DASHBOARD_USERS", "").split(",") if ":" in u)
KEY = os.environ.get("SESSION_SECRET", "").encode() or os.urandom(32)  # random: restart logs everyone out
HOURS = 8
failures = {}   # username -> times of recent wrong passwords
router = APIRouter(prefix="/api")


def create_tables():
    with psycopg.connect(DB_URL) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS decisions (
            id SERIAL PRIMARY KEY, review_id INT NOT NULL REFERENCES reviews(id),
            username TEXT NOT NULL, decision TEXT NOT NULL, note TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")


def sign(data):
    return hmac.new(KEY, data.encode(), hashlib.sha256).hexdigest()


def make_token(user):
    data = base64.urlsafe_b64encode(json.dumps([user, time.time() + HOURS * 3600]).encode()).decode()
    return f"{data}.{sign(data)}"


def current_user(session: str = Cookie("")):
    data, _, signature = session.partition(".")
    if data and hmac.compare_digest(sign(data).encode(), signature.encode()):
        user, expires = json.loads(base64.urlsafe_b64decode(data))
        if user in USERS and expires > time.time():
            return user
    raise HTTPException(401, "please log in")


class Login(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(max_length=200)


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    recent = [t for t in failures.get(body.username, []) if t > time.time() - 60]
    if len(recent) >= 5:
        raise HTTPException(429, "too many attempts, wait a minute")
    expected = USERS.get(body.username)
    if expected is None or not hmac.compare_digest(expected.encode(), body.password.encode()):
        if expected is not None:
            failures[body.username] = recent + [time.time()]
        raise HTTPException(401, "wrong username or password")
    failures.pop(body.username, None)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie("session", make_token(body.username), max_age=HOURS * 3600,
                        httponly=True, samesite="strict", secure=secure)
    return {"username": body.username}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("session")
    return {}


@router.get("/me")
def me(user: str = Depends(current_user)):
    return {"username": user}


def query(sql, *args):
    with psycopg.connect(DB_URL, row_factory=psycopg.rows.dict_row) as db:
        return db.execute(sql, args).fetchall()


@router.get("/reviews")
def reviews(user: str = Depends(current_user)):
    rows = query("""SELECT r.id, r.repo, r.pr_number, r.commit_sha, r.branch, r.status, r.created_at,
                    (SELECT decision FROM decisions d WHERE d.review_id = r.id ORDER BY d.id DESC LIMIT 1) AS decision
                    FROM reviews r ORDER BY r.id DESC LIMIT 100""")
    counts = query("SELECT status, count(*) AS n FROM reviews GROUP BY status")
    return {"reviews": rows, "counts": {c["status"]: c["n"] for c in counts}}


def one_review(review_id):
    rows = query("SELECT * FROM reviews WHERE id=%s", review_id)
    if not rows:
        raise HTTPException(404, "review not found")
    return rows[0]


def is_latest(review):
    return not query("SELECT 1 FROM reviews WHERE repo=%s AND pr_number=%s AND id>%s LIMIT 1",
                     review["repo"], review["pr_number"], review["id"])


@router.get("/reviews/{review_id}")
def review_detail(review_id: int, user: str = Depends(current_user)):
    review = one_review(review_id)
    # Only these: raw scanner and plan output can contain secrets
    saved = {}
    if query("SELECT to_regclass('scan_results') AS t")[0]["t"]:  # the worker creates this table
        rows = query("""SELECT tool, output FROM scan_results
                        WHERE review_id=%s AND tool IN ('findings', 'cost', 'ai', 'sizing', 'intent')""", review_id)
        saved = {r["tool"]: r["output"] for r in rows}
    history = query("SELECT username, decision, note, created_at FROM decisions WHERE review_id=%s ORDER BY id",
                    review_id)
    return {"review": review, "latest": is_latest(review), "findings": saved.get("findings", []),
            "cost": saved.get("cost"), "ai": saved.get("ai"),
            "sizing": saved.get("sizing"),
            "intent": saved.get("intent"), "decisions": history}


class Decision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=500)


@router.post("/reviews/{review_id}/decision")
def decide(review_id: int, body: Decision, user: str = Depends(current_user)):
    review = one_review(review_id)
    if not is_latest(review):
        raise HTTPException(409, "a newer commit exists for this PR")
    if body.decision == "approved" and review["status"] != "PASSED":
        raise HTTPException(409, "only a PASSED review can be approved")
    with psycopg.connect(DB_URL) as db:
        db.execute("INSERT INTO decisions (review_id, username, decision, note) VALUES (%s, %s, %s, %s)",
                   (review_id, user, body.decision, body.note))
    return {}

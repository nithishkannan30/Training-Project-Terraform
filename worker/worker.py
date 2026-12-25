import io, json, os, subprocess, tarfile, tempfile, urllib.request
from pathlib import Path

import psycopg
import redis
from psycopg.types.json import Jsonb

# Config files inside a PR could switch off checks or load the author's own code
UNTRUSTED_CONFIG = {".checkov.yaml", ".checkov.yml", "trivy.yaml", ".trivyignore", ".trivyignore.yaml"}


def download(repo, sha, dest):
    url = f"https://codeload.github.com/{repo}/tar.gz/{sha}"
    with urllib.request.urlopen(url, timeout=60) as res:
        data = res.read(20_000_001)
    if len(data) > 20_000_000:
        raise ValueError("repository is too large")
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter="data")  # blocks paths and links that escape dest


def run(cmd, cwd):
    # Scanners get no database password or webhook secret
    env = {"PATH": os.environ["PATH"], "HOME": "/tmp"}
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=600)


def scan(code_dir):
    for path in Path(code_dir).rglob("*"):
        if path.name in UNTRUSTED_CONFIG and not path.is_dir():
            path.unlink()

    with tempfile.TemporaryDirectory() as empty:  # run from outside the PR's folder
        fmt = run(["terraform", "fmt", "-check", "-recursive", "-no-color", str(code_dir)], empty)
        if fmt.returncode not in (0, 3):  # 3 means "needs formatting"
            raise RuntimeError(f"terraform fmt: {fmt.stderr[:500]}")

        checkov = run(["checkov", "-d", str(code_dir), "--framework", "terraform",
                       "-o", "json", "--soft-fail", "--skip-download"], empty)
        if checkov.returncode != 0:
            raise RuntimeError(f"checkov: {checkov.stderr[-500:]}")

        trivy = run(["trivy", "config", "--format", "json", "--quiet", str(code_dir)], empty)
        if trivy.returncode != 0:
            raise RuntimeError(f"trivy: {trivy.stderr[-500:]}")

    return {"fmt": {"unformatted": fmt.stdout.split()},
            "checkov": json.loads(checkov.stdout),
            "trivy": json.loads(trivy.stdout)}


def process(review_id, db_url):
    with psycopg.connect(db_url) as db:
        row = db.execute("UPDATE reviews SET status='IN_PROGRESS' WHERE id=%s RETURNING repo, commit_sha",
                         (review_id,)).fetchone()
    if row is None:
        return
    try:
        with tempfile.TemporaryDirectory() as tmp:  # deleted after every review
            download(row[0], row[1], tmp)
            results = scan(tmp)
        with psycopg.connect(db_url) as db:
            for tool, output in results.items():
                db.execute("""INSERT INTO scan_results (review_id, tool, output) VALUES (%s, %s, %s)
                              ON CONFLICT (review_id, tool) DO UPDATE SET output = EXCLUDED.output""",
                           (review_id, tool, Jsonb(output)))
            db.execute("UPDATE reviews SET status='SCANNED' WHERE id=%s", (review_id,))
        print(f"review {review_id}: SCANNED", flush=True)
    except Exception as e:  # one bad review must not stop the worker
        with psycopg.connect(db_url) as db:
            db.execute("UPDATE reviews SET status='FAILED' WHERE id=%s", (review_id,))
        print(f"review {review_id}: FAILED: {e}", flush=True)


def main():
    db_url = os.environ["DATABASE_URL"]
    queue = redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=None)
    with psycopg.connect(db_url) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS scan_results (
            review_id INT REFERENCES reviews(id), tool TEXT, output JSONB NOT NULL,
            PRIMARY KEY (review_id, tool))""")
    print("worker waiting for jobs", flush=True)
    while True:
        _, raw = queue.brpop("reviews")
        print(f"picked review {int(raw)}", flush=True)
        process(int(raw), db_url)


if __name__ == "__main__":
    main()

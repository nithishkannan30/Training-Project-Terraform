import io, json, os, subprocess, tarfile, tempfile, urllib.request
from pathlib import Path

import psycopg
import redis
from psycopg.types.json import Jsonb

import agent
import cost
import cost_agent
import cost_agent
import github
import intent_agent
import report

# Config files inside a PR could switch off checks or load the author's own code
UNTRUSTED_CONFIG = {".checkov.yaml", ".checkov.yml", "trivy.yaml", ".trivyignore", ".trivyignore.yaml"}


POLICIES = Path(__file__).resolve().parent.parent / "policies"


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


def request_plan(code_dir):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(code_dir, arcname=".")
    req = urllib.request.Request(os.environ.get("PLANNER_URL", "http://planner:9000"), buf.getvalue())
    with urllib.request.urlopen(req, timeout=900) as res:
        return json.load(res)


def check_policies(plans):
    """Runs our own rules (never the PR's) on each successful plan."""
    found = []
    with tempfile.TemporaryDirectory() as tmp:
        for p in plans:
            if not p["ok"]:
                continue
            path = Path(tmp) / "plan.json"
            path.write_text(json.dumps(p["plan"]))
            done = run(["conftest", "test", "--no-fail", "-o", "json",
                        "--policy", str(POLICIES / "rego"), "--data", str(POLICIES / "data"), str(path)], tmp)
            if done.returncode != 0:
                raise RuntimeError(f"conftest: {done.stderr[-500:]}")
            for result in json.loads(done.stdout):
                for f in result.get("failures", []):
                    found.append({"dir": p["dir"], "message": f["msg"], **f["metadata"]})
    return found


def analyze(root):
    """All the checks on one copy of the code. Also used to test AI fixes."""
    results = scan(root)
    results["plan"] = request_plan(root)
    results["policy"] = check_policies(results["plan"])
    return results


def recheck(root):
    results = analyze(root)
    findings, skipped = report.normalize(results, root)
    return findings, skipped, results["plan"]


def publish(action, *args):
    try:
        action(*args)
    except Exception as e:  # results are already saved, so just report it
        print(f"GitHub update failed: {e}", flush=True)


def process(review_id, db_url):
    with psycopg.connect(db_url) as db:
        row = db.execute("""UPDATE reviews SET status='IN_PROGRESS' WHERE id=%s
                            RETURNING repo, pr_number, commit_sha""", (review_id,)).fetchone()
    if row is None:
        return
    repo, pr, sha = row
    publish(github.set_status, repo, sha, "pending", "Review running")
    try:
        with tempfile.TemporaryDirectory() as tmp:  # deleted after every review
            download(repo, sha, tmp)
            root = next(Path(tmp).iterdir())  # the archive has one top folder
            results = analyze(root)
            results["cost"] = cost.estimate(results["plan"])
            findings, skipped = report.normalize(results, root)
            # needs the code, so inside this block
            results["ai"] = agent.run(findings, root, skipped, recheck)
            results["sizing"] = cost_agent.run(results["plan"], root, findings, skipped, results["cost"],
                                               recheck, cost.estimate)
            results["intent"] = intent_agent.run(repo, pr, sha, root, results["plan"], download, request_plan)
        status = "BLOCKED" if report.is_blocked(findings) else "PASSED"
        with psycopg.connect(db_url) as db:
            for tool, output in {**results, "findings": findings}.items():
                db.execute("""INSERT INTO scan_results (review_id, tool, output) VALUES (%s, %s, %s)
                              ON CONFLICT (review_id, tool) DO UPDATE SET output = EXCLUDED.output""",
                           (review_id, tool, Jsonb(output)))
            db.execute("UPDATE reviews SET status=%s WHERE id=%s", (status, review_id))
    except Exception as e:  # one bad review must not stop the worker
        with psycopg.connect(db_url) as db:
            db.execute("UPDATE reviews SET status='FAILED' WHERE id=%s", (review_id,))
        publish(github.set_status, repo, sha, "error", "Review could not finish")
        print(f"review {review_id}: FAILED: {e}", flush=True)
        return
    text = report.render(findings, skipped, results["fmt"]["unformatted"], sha, results["plan"], results["cost"], results["ai"], results["sizing"],
                         results["intent"])
    publish(github.upsert_comment, repo, pr, text)
    publish(github.set_status, repo, sha, "failure" if status == "BLOCKED" else "success",
            f"{len(findings)} findings, {status.lower()}")
    print(f"review {review_id}: {status}, {len(findings)} findings", flush=True)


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

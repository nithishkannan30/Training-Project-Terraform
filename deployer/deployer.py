"""Plans merged code against real AWS state, waits for a person, then applies exactly that plan."""
import hashlib, io, json, os, re, shutil, subprocess, tarfile, time, urllib.request
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

DB_URL = os.environ.get("DATABASE_URL", "")
DATA = Path(os.environ.get("DATA_DIR", "/data"))
TERRAFORM = os.environ.get("TERRAFORM_BIN", "terraform")
PROVIDERS = os.environ.get("PROVIDER_DIR", "/opt/providers")
BANNED = [
    (re.compile(r'data\s+"(external|http)"'), "uses a data source that can run code or call out"),
    (re.compile(r'\bprovisioner\s+"'), "uses a provisioner, which runs commands"),
    (re.compile(r'^\s*source\s*=\s*"(?!\.\.?/|hashicorp/aws")', re.M), "downloads a module or another provider"),
]


def download(repo, sha, dest):
    url = f"https://codeload.github.com/{repo}/tar.gz/{sha}"
    with urllib.request.urlopen(url, timeout=60) as res:
        data = res.read(20_000_001)
    if len(data) > 20_000_000:
        raise ValueError("repository is too large")
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter="data")
    return next(p for p in Path(dest).iterdir() if p.is_dir())  # GitHub wraps it in one folder


def fingerprint(root):
    """One hash for every file, to prove the merged code is the code that was reviewed."""
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        digest.update(str(path.relative_to(root)).encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def check_code(root):
    for path in root.rglob("*"):
        if path.name.endswith((".tf.json", "override.tf")) or path.name == ".terraform":
            raise ValueError(f"{path.name} is not allowed in a deployment")
        if path.suffix == ".tf" and path.is_file():
            text = path.read_text(errors="replace")
            for pattern, reason in BANNED:
                if pattern.search(text):
                    raise ValueError(f"{path.name} {reason}")


def terraform(folder, *args, timeout=600):
    # Terraform gets the AWS keys but not the database password
    env = {k: v for k, v in os.environ.items() if k.startswith("AWS_")}
    env.update(PATH=os.environ["PATH"], HOME="/tmp", TF_IN_AUTOMATION="1")
    done = subprocess.run([TERRAFORM, f"-chdir={folder}", *args], env=env,
                          capture_output=True, text=True, timeout=timeout)
    if done.returncode:
        raise RuntimeError(f"{args[0]} failed: {done.stderr.strip()[-1200:]}")
    return done.stdout


def backend(repo):
    subdir = os.environ.get("DEPLOY_DIR") or "."
    return {"bucket": os.environ["TF_STATE_BUCKET"], "region": os.environ.get("AWS_REGION") or "ap-south-1",
            "key": f"{repo}/{subdir.strip('./') or 'root'}/terraform.tfstate",
            "encrypt": "true", "use_lockfile": "true"}  # the lock stops two applies at once


def make_plan(job_id, repo, head_sha, merge_sha):
    work = DATA / str(job_id)
    shutil.rmtree(work, ignore_errors=True)
    (work / "head").mkdir(parents=True)
    (work / "merge").mkdir()
    root = download(repo, merge_sha, work / "merge")
    if fingerprint(root) != fingerprint(download(repo, head_sha, work / "head")):
        raise ValueError("merged code differs from the reviewed code. Update the branch and review again")
    check_code(root)
    folder = (root / (os.environ.get("DEPLOY_DIR") or ".")).resolve()
    if not folder.is_relative_to(root.resolve()) or not any(folder.glob("*.tf")):
        raise ValueError("DEPLOY_DIR has no Terraform files")
    (folder / "zz_deploy_override.tf").write_text('terraform {\n  backend "s3" {}\n}\n')
    settings = [f"-backend-config={k}={v}" for k, v in backend(repo).items()]
    terraform(folder, "init", "-input=false", "-no-color", f"-plugin-dir={PROVIDERS}", *settings)
    terraform(folder, "plan", "-input=false", "-no-color", "-out=approved.tfplan")
    plan = json.loads(terraform(folder, "show", "-json", "approved.tfplan"))
    changes = [{"address": c["address"], "actions": c["change"]["actions"]}
               for c in plan.get("resource_changes", []) if c["change"]["actions"] not in (["no-op"], ["read"])]
    (work / "folder").write_text(str(folder))
    return changes


def apply_plan(job_id):
    folder = (DATA / str(job_id) / "folder").read_text()
    # Terraform refuses a saved plan if the state changed after it was made
    terraform(folder, "apply", "-input=false", "-no-color", "approved.tfplan", timeout=1800)


def query(sql, *args):
    with psycopg.connect(DB_URL) as db:
        cur = db.execute(sql, args)
        return cur.fetchone() if cur.description else None


def finish(job_id, was, status, message="", changes=None):
    # "AND status=was" so a job that was replaced by a newer merge stays replaced
    query("UPDATE deployments SET status=%s, message=%s, changes=COALESCE(%s, changes) WHERE id=%s AND status=%s",
          status, message[-1500:], None if changes is None else Jsonb(changes), job_id, was)
    print(f"deployment {job_id}: {status} {message[-300:]}", flush=True)


def claim(was, now):
    return query("""UPDATE deployments SET status=%s WHERE id=(SELECT id FROM deployments WHERE status=%s
                    ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING id, repo, head_sha, merge_sha""", now, was)


def step():
    if job := claim("APPROVED", "APPLYING"):
        try:
            apply_plan(job[0])
            finish(job[0], "APPLYING", "APPLIED")
        except Exception as e:
            finish(job[0], "APPLYING", "FAILED", f"{e}\nCheck AWS: some resources may have been created.")
        shutil.rmtree(DATA / str(job[0]), ignore_errors=True)
    elif job := claim("MERGED", "PLANNING"):
        try:
            changes = make_plan(*job)
            finish(job[0], "PLANNING", "AWAITING_APPROVAL" if changes else "NO_CHANGES", changes=changes)
        except Exception as e:
            finish(job[0], "PLANNING", "FAILED", str(e))
    # saved plans can hold secrets: delete those nobody will apply
    for work in DATA.iterdir():
        if work.name.isdigit() and query("SELECT 1 FROM deployments WHERE id=%s AND status IN "
                                         "('REJECTED','SUPERSEDED','FAILED','NO_CHANGES')", int(work.name)):
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    print("deployer ready", flush=True)
    started = False
    while True:
        try:
            if not started:  # anything left half done by a restart needs a person to look
                query("""UPDATE deployments SET status='FAILED', message='interrupted by a restart, check AWS'
                         WHERE status IN ('PLANNING','APPLYING')""")
                started = True
            step()
        except Exception as e:
            print(f"deployer waiting: {e}", flush=True)
        time.sleep(5)

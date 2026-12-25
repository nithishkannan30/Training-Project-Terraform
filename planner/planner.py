"""Runs terraform plan on untrusted code. No secrets, no internet, fake AWS keys."""
import io, json, os, re, subprocess, tarfile, tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TERRAFORM = os.environ.get("TERRAFORM_BIN", "terraform")
PROVIDERS = os.environ.get("PROVIDER_DIR", "/opt/providers")  # only these can be installed
BANNED = re.compile(r'data\s+"(external|http)"')
AWS_BLOCK = re.compile(r'^\s*provider\s+"aws"\s*\{', re.M)
FAKE = """  access_key                  = "fake"
  secret_key                  = "fake"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  skip_region_validation      = true"""


def aliases(text):
    """Alias of every provider "aws" block (None for the default one)."""
    for match in AWS_BLOCK.finditer(text):
        depth, i = 1, match.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        alias = re.search(r'^\s*alias\s*=\s*"([\w-]+)"', text[match.end():i], re.M)
        yield alias.group(1) if alias else None


def terraform(folder, *args):
    env = {"PATH": os.environ["PATH"], "HOME": "/tmp", "TF_IN_AUTOMATION": "1",
           "AWS_REGION": "ap-south-1", "AWS_EC2_METADATA_DISABLED": "true"}
    done = subprocess.run([TERRAFORM, f"-chdir={folder}", *args], env=env,
                          capture_output=True, text=True, timeout=240)
    if done.returncode:
        raise RuntimeError(f"{args[0]} failed: {done.stderr.strip()[-600:]}")
    return done.stdout


def plan_folder(folder, found):
    override = ['terraform {\n  backend "local" {}\n}']  # never touch a real state file
    for alias in found:
        line = f'  alias = "{alias}"\n' if alias else ""
        override.append(f'provider "aws" {{\n{line}{FAKE}\n}}')
    (folder / "zz_sandbox_override.tf").write_text("\n".join(override) + "\n")
    terraform(folder, "init", "-input=false", "-no-color", f"-plugin-dir={PROVIDERS}")
    terraform(folder, "validate", "-no-color")
    terraform(folder, "plan", "-input=false", "-no-color", "-refresh=false", "-out=sandbox.tfplan")
    return json.loads(terraform(folder, "show", "-json", "sandbox.tfplan"))


def plan_repo(root):
    files = [p for p in root.rglob("*") if p.name.endswith((".tf", ".tf.json")) and p.is_file()]
    text = {p: p.read_text(errors="replace") for p in files}
    for path, body in text.items():
        if BANNED.search(body):
            return [{"dir": str(path.parent.relative_to(root)), "ok": False,
                     "error": f"BLOCKED: {path.name} uses a data source that can run code or call out"}]

    # A folder with a provider block is something you would run plan in
    folders = {}
    for path, body in text.items():
        folders.setdefault(path.parent, []).extend(aliases(body))
    roots = {f: a for f, a in folders.items() if a} or ({root: []} if root in folders else {})
    if files and not roots:
        return [{"dir": ".", "ok": False, "error": 'no folder with a provider "aws" block'}]

    results = []
    for folder, found in sorted(roots.items())[:10]:
        name = str(folder.relative_to(root))
        try:
            results.append({"dir": name, "ok": True, "plan": plan_folder(folder, found)})
        except Exception as e:
            results.append({"dir": name, "ok": False, "error": str(e)})
    if len(roots) > 10:
        results.append({"dir": ".", "ok": False, "error": "more than 10 folders, rest not planned"})
    return results


def plan_archive(data):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            tar.extractall(root, filter="data")
        # ignore any plugins or lock files that came with the PR
        for junk in list(root.rglob(".terraform.lock.hcl")):
            junk.unlink()
        for junk in list(root.rglob(".terraform")):
            subprocess.run(["rm", "-rf", str(junk)], check=True)
        return plan_repo(root)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            code, out = 200, plan_archive(self.rfile.read(int(self.headers["Content-Length"])))
        except Exception as e:
            code, out = 500, {"error": str(e)}
        body = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("planner ready", flush=True)
    HTTPServer(("0.0.0.0", 9000), Handler).serve_forever()

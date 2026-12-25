import json, os, urllib.request

from report import MARKER


def api(method, path, body=None):
    req = urllib.request.Request(
        "https://api.github.com" + path, method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json", "User-Agent": "tf-reviewer"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def set_status(repo, sha, state, description):
    api("POST", f"/repos/{repo}/statuses/{sha}",
        {"state": state, "context": "terraform-review", "description": description})


def upsert_comment(repo, pr, text):  # one comment per PR, edited on every push
    me = api("GET", "/user")["login"]
    for c in api("GET", f"/repos/{repo}/issues/{pr}/comments?per_page=100"):
        if c["user"]["login"] == me and c["body"].startswith(MARKER):
            return api("PATCH", f"/repos/{repo}/issues/comments/{c['id']}", {"body": text})
    api("POST", f"/repos/{repo}/issues/{pr}/comments", {"body": text})

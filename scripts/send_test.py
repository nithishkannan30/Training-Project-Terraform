import hashlib, hmac, json, sys, urllib.error, urllib.request

secret = sys.argv[1] if len(sys.argv) > 1 else "local-dev-secret"
body = json.dumps({"repo": "demo/infra", "pr_number": 25,
                   "commit_sha": "a" * 40, "branch": "feature/new-ec2"}).encode()
sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
req = urllib.request.Request("http://localhost:8000/api/reviews", body,
                             {"Content-Type": "application/json", "X-Signature-256": sig})
try:
    with urllib.request.urlopen(req) as res:
        print(res.status, res.read().decode())
except urllib.error.HTTPError as e:
    print(e.code, e.read().decode())

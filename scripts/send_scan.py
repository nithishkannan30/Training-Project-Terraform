import hashlib, hmac, json, sys, urllib.request

if len(sys.argv) != 3:
    sys.exit("usage: python scripts/send_scan.py <owner/repo> <full-commit-sha>")
body = json.dumps({"repo": sys.argv[1], "pr_number": 1,
                   "commit_sha": sys.argv[2], "branch": "main"}).encode()
sig = "sha256=" + hmac.new(b"local-dev-secret", body, hashlib.sha256).hexdigest()
req = urllib.request.Request("http://localhost:8000/api/reviews", body,
                             {"Content-Type": "application/json", "X-Signature-256": sig})
with urllib.request.urlopen(req) as res:
    print(res.status, res.read().decode())

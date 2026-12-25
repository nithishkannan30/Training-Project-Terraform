import json, sys, urllib.error, urllib.request

if len(sys.argv) != 2:
    sys.exit("usage: python scripts/send_pr_event.py <webhook-token>")
body = json.dumps({"action": "opened", "number": 30,
                   "repository": {"full_name": "demo/infra"},
                   "pull_request": {"head": {"sha": "b" * 40, "ref": "feature/test"}}}).encode()
url = "http://localhost:8080/generic-webhook-trigger/invoke?token=" + sys.argv[1]
req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req) as res:
        print(res.status, res.read().decode())
except urllib.error.HTTPError as e:
    print(e.code, e.read().decode())

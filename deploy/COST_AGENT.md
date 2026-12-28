# Cost optimizer agent

Suggests a smaller EC2 size only when usage data supports it. It never blocks, edits or applies anything.

| Case | What it does |
|---|---|
| A running server with the same `Name` tag | Uses its CPU and memory (30 hours of data minimum) |
| No such server, tags `ExpectedPeakVCPU` and `ExpectedPeakMemoryGB` | Uses the author's numbers, and says they are not measured |
| Neither | Says there is not enough data |

A size passes only if: busiest CPU is under 70% of it, memory under 80%, (t3) average CPU is within its
baseline, it is cheaper, and the code still passes plan, scanners and policies.
The model picks which size to try. Code does the checking and writes every number.

## Demo with sample data (no AWS needed)
1. In `.env` set `METRICS_SOURCE=sample` (the AI key must be set), then `docker compose up -d --build`
2. In your `terraform-demo` repo make a branch, copy `deploy/cost-demo/main.tf` to `cost-demo/main.tf`, push, open a PR.
3. Read the **Cost optimizer** part of the PR comment or the review page.
4. For each next case, edit `cost-demo/main.tf`, commit and push to the same PR:

| Change | Expected |
|---|---|
| `Name = "demo-web"` | Consider t3.medium |
| `Name = "demo-busy"` | Keep t3.large |
| `Name = "demo-young"` | Not enough data (9 hours) |
| `Name = "my-new-api"` | No usage data yet |
| `my-new-api`, and remove the `#` before both `Expected...` tags | Consider t3.medium, marked "not measured" |

**Do not merge this PR.** Close it after the demo.

The model chooses which sizes to try, so the steps can differ between runs.

## Real data from CloudWatch (optional, the test server costs money)
1. Create an IAM user with only `deploy/metrics-policy.json`. Put its key in `metrics.env` (never commit it):

        AWS_ACCESS_KEY_ID=...
        AWS_SECRET_ACCESS_KEY=...

2. In `.env` set `METRICS_SOURCE=cloudwatch`, then `docker compose up -d --force-recreate worker`.
3. The measured server needs a `Name` tag equal to the one in the code, in ap-south-1.
4. Memory is not sent by default. On that server, attach an IAM role with `CloudWatchAgentServerPolicy`, then:

        wget https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb
        sudo dpkg -i amazon-cloudwatch-agent.deb
        cat > cw.json <<'JSON'
        {"agent": {"omit_hostname": true},
         "metrics": {"append_dimensions": {"InstanceId": "${aws:InstanceId}"},
                     "metrics_collected": {"mem": {"measurement": ["mem_used_percent"]}}}}
        JSON
        sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -c file:cw.json -s

5. Wait at least 30 hours.

Usage numbers appear in the PR comment, which is public on a public repo.

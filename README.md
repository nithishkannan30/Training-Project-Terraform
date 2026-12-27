# Terraform PR Reviewer

Reviews Terraform pull requests for AWS before merge: security, company policy, cost, and AI fixes that are **checked before they are called verified**.

```mermaid
flowchart LR
    PR[GitHub PR] --> J[Jenkins] -->|signed request| API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> Q[(Redis)] --> W[Worker]
    W --> S[Checkov + Trivy]
    W --> P[Planner<br/>no internet]
    P --> O[OPA policies] --> W
    W --> C[Infracost]
    W --> AI[LLM fix] --> V[Fix verifier] --> W
    W -->|comment + status| PR
    DB --> D[React dashboard]
```

## What it does
- Scans with Checkov and Trivy and merges duplicate findings.
- Runs `terraform plan` in a locked-down container and checks company rules on the plan with OPA.
- Estimates monthly cost and blocks PRs over the budget.
- A small agent repairs each failing resource: it reads related blocks, tests a fix on a copy, learns from the failure and retries (max 3).
- Posts a PR comment and a commit status; the dashboard records approve/reject decisions.

## Run it
1. Install Docker Desktop.
2. Copy `.env.example` to `.env` and fill it in.
3. `docker compose up --build -d`
4. Open the dashboard at http://localhost:8000.
5. Send a PR through the Jenkins webhook, or run `python scripts/send_scan.py <owner/repo> <commit-sha> <pr-number>`.

Company rules live in `policies/data/company.json`.

## Security design
| Risk | Protection |
| --- | --- |
| PR code runs during `plan` | Separate container: no internet, read-only, no real AWS keys, `external`/`http` data blocked |
| PR switches off scanners | Scanner config files from the PR are deleted; skipped checks are listed |
| PR edits the rules | Policies come from our image |
| Secrets sent to the LLM | Redacted first; only the failing block is sent |
| AI cheats to pass | Skip comments, provisioners and removing the resource are rejected |
| Fake webhook calls | HMAC signature |

## Benchmark
12 labelled cases (6 with a problem, 6 without), run with Checkov, Trivy, Conftest and OpenTofu outside Docker.

| Tool | Problems caught (of 6) | False alarms (of 6) |
| --- | --- | --- |
| Checkov only | 4 | 0 |
| Trivy only | 4 | 0 |
| Our OPA rules only | 5 | 0 |
| **Combined** | **6** | **0** |

This is a small set written around the rules we care about, not a general accuracy claim. A "false alarm" means the case's target rule fired on good code.

Run it yourself: `docker compose run --rm worker python bench/run.py`
Unit tests: `pip install -r requirements.txt pytest && pytest -q`

## Limitations
- AWS only (provider v6), public repositories, no remote modules.
- The plan starts from empty state, so cost is for all resources, not the change.
- The whole repository is reviewed, not only the changed files.
- Secret redaction is pattern matching and can miss unusual secrets.
- "Verified" means the checks pass, not that the change is safe for production.

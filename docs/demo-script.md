# 3-minute demo

Use a separate small repo (for example `terraform-demo`) with one `main.tf`.
The project repo contains bad examples on purpose, so its PRs are always blocked.

Before recording: run `docker compose up -d`, check the webhook works, and do one practice PR.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | Architecture in README | "A bad Terraform change can open a server to the world. We catch it before merge." |
| 0:20 | Open a PR with open SSH, no Owner tag, unencrypted RDS | "A normal pull request." |
| 0:40 | Status check turns red, merge blocked | "No manual step: the webhook started the review." (cut the waiting time) |
| 1:00 | PR comment: findings and cost | "Three sources, duplicates merged, plus monthly cost." |
| 1:30 | AI fix with Verified badge | "We do not trust the AI. It is re-checked, and cheating fixes are rejected." |
| 2:00 | Push the fix, check turns green | "Fixed and passed." |
| 2:20 | Dashboard: history, approve | "Only a passed, latest commit can be approved." |
| 2:45 | Security table and benchmark | "The PR code is untrusted, and here is how we handle it." |

Blur tokens and passwords. Never show `.env` on screen.

## Questions to prepare (both teammates)
- Why is running `terraform plan` on a PR dangerous?
- What if the AI is wrong?
- Why both scanners and OPA?
- What happens if Redis or the worker goes down?
- What would you improve next?

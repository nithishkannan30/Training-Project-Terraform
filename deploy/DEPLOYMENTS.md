# Merge, plan, approve, apply

1. **State bucket** (S3 console, ap-south-1): a new private bucket, for example `tfr-state-yourname`. Turn on versioning.
2. **IAM user** `tfr-deployer`, no console access. Add `deploy/iam-policy.json` as an inline policy
   (put your state bucket name in it). Create an access key.
3. **On the server**, in the app folder:

        cp deployer.env.example deployer.env && chmod 600 deployer.env && nano deployer.env

   In `.env` set `DEPLOY_REPOS=you/terraform-demo` and `TF_STATE_BUCKET=tfr-state-yourname`. Then:

        sudo docker compose up -d --build

4. **Jenkins:** replace the pipeline script with the new `Jenkinsfile`, Save, Build Now once.
5. **Demo repo, branch protection** on `main`: require a pull request, require the status check
   `terraform-review`, and require branches to be up to date.
6. **Try it:** in the demo repo, open a PR adding `deploy/demo-repo/main.tf` (change the bucket name).
   When it passes, merge. Open the dashboard, read the plan under Deployments, approve.

To clean up, open a PR that leaves only the `provider` block, merge it and approve the delete plan.

To create more than S3 buckets, the IAM policy must allow it. Add only what you need.

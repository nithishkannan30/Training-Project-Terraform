# Terraform PR Reviewer

Folders: api, worker, policies, dashboard, samples.

## Module 0 check

    pip install checkov
    checkov -d samples --framework terraform --compact

The samples are test inputs only. Do not run `terraform apply` on them.
test

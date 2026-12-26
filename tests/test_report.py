import report


def checkov(rule, resource="aws_db_instance.app"):
    return {"results": {"failed_checks": [{"check_id": rule, "check_name": "name", "resource": resource,
                                           "file_path": "/main.tf", "file_line_range": [1, 5]}]}}


def test_same_problem_from_two_tools_is_one_row():
    trivy = {"Results": [{"Target": "main.tf", "Misconfigurations": [
        {"ID": "AWS-0080", "Severity": "HIGH", "Title": "t", "CauseMetadata": {"Resource": "aws_db_instance.app"}}]}]}
    findings, _ = report.normalize({"checkov": checkov("CKV_AWS_16"), "trivy": trivy})
    assert [f["source"] for f in findings] == ["checkov+trivy"]
    assert report.is_blocked(findings)


def test_unreadable_code_never_passes():
    results = {"checkov": {"results": {"parsing_errors": ["/main.tf"]}}, "trivy": {}}
    assert report.is_blocked(report.normalize(results)[0])


def test_over_budget_blocks():
    cost = {"status": "ok", "total": 150.0, "limit": 100}
    findings, _ = report.normalize({"checkov": {}, "trivy": {}, "cost": cost})
    assert findings[0]["rule_id"] == "ORG_BUDGET"


def test_text_from_pr_cannot_break_table_or_ping():
    out = report.clean("a|b\n@everyone")
    assert "\n" not in out and "\\|" in out and "@everyone" not in out

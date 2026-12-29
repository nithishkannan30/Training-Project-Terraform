import intent_agent as i

OLD = {(".", "aws_s3_bucket.a"): ({"bucket": "a"}, "a"), (".", "aws_s3_bucket.same"): ({}, "x  =  1")}
NEW = {(".", "aws_s3_bucket.a"): ({"bucket": "b"}, "b"), (".", "aws_s3_bucket.same"): ({}, "x = 1"),
       (".", "aws_security_group.ssh"): ({}, 'password = "hunter22"')}


def item():
    return {"status": "error", "flags": [], "steps": [], "note": ""}


def test_code_finds_the_real_changes_and_hides_secrets():
    changes = i.compare(OLD, NEW, set())
    assert [(c["address"], c["change"]) for c in changes] == [
        ("aws_s3_bucket.a", "changed"), ("aws_security_group.ssh", "added")]
    assert "hunter22" not in changes[1]["after"]


def test_a_report_is_accepted_only_after_reading(monkeypatch):
    flag = i.Flag(address="aws_security_group.ssh", reason="opens SSH")
    steps = [i.Action(action="finish", address="", unexplained=[flag]),
             i.Action(action="read_resource", address="aws_security_group.ssh", unexplained=[]),
             i.Action(action="finish", address="", unexplained=[flag])]
    monkeypatch.setattr(i, "decide", lambda *a: steps.pop(0))
    out = item()
    i.investigate("add a bucket", "", i.compare(OLD, NEW, set()), out)
    assert out["status"] == "ok" and out["flags"][0]["change"] == "added"
    assert out["steps"][0] == "report rejected by the code check"


def test_invented_resources_are_never_reported(monkeypatch):
    fake = i.Action(action="finish", address="", unexplained=[i.Flag(address="aws_instance.ghost", reason="x")])
    monkeypatch.setattr(i, "decide", lambda *a: fake)
    out = item()
    i.investigate("t", "", i.compare(OLD, NEW, set()), out)
    assert out["flags"] == [] and out["status"] == "error"

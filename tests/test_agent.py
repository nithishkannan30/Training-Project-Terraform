import agent
import verify

CODE = 'resource "aws_db_instance" "app" {\n  password          = "hunter2-secret"\n  storage_encrypted = false\n}\n'
FINDING = {"severity": "HIGH", "rule_id": "CKV_AWS_16", "resource": "aws_db_instance.app",
           "file": "main.tf", "message": "not encrypted"}


def script(monkeypatch, tmp_path, actions, results):
    """Replaces the model and the scanners with fixed answers."""
    (tmp_path / "main.tf").write_text(CODE)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    seen = []

    def decide(task, history):
        seen.append((task, list(history)))
        name, argument = actions[min(len(seen), len(actions)) - 1]
        return agent.Action(action=name, argument=argument, explanation="why")

    answers = iter(results)
    monkeypatch.setattr(agent, "decide", decide)
    monkeypatch.setattr(verify, "judge", lambda *a: next(answers))
    return seen


def run(tmp_path):
    return agent.run([FINDING], tmp_path, [], None)["items"][0]


def test_agent_learns_from_a_failed_fix_and_stops_when_verified(monkeypatch, tmp_path):
    seen = script(monkeypatch, tmp_path, [("check_fix", "one"), ("check_fix", "two")],
                  [(False, "still failing: CKV_AWS_16"), (True, "")])
    item = run(tmp_path)
    assert item["verified"] and item["fixed_code"] == "two" and len(seen) == 2
    assert seen[1][1][0]["result"] == "failed: still failing: CKV_AWS_16"
    assert "hunter2-secret" not in str(seen)


def test_agent_stops_after_three_failed_fixes(monkeypatch, tmp_path):
    seen = script(monkeypatch, tmp_path, [("check_fix", "bad")], [(False, "no")] * 9)
    assert not run(tmp_path)["verified"] and len(seen) == agent.MAX_CHECKS


def test_agent_cannot_loop_forever_by_reading(monkeypatch, tmp_path):
    seen = script(monkeypatch, tmp_path, [("read_resource", "aws_vpc.none")], [])
    agent.run([FINDING], tmp_path, [], None)
    assert len(seen) == agent.MAX_STEPS


def test_agent_can_give_up(monkeypatch, tmp_path):
    script(monkeypatch, tmp_path, [("give_up", "needs a new resource")], [])
    item = run(tmp_path)
    assert not item["verified"] and "gave up" in item["reason"]


def test_secrets_are_removed_from_errors():
    assert "hunter2-secret" not in verify.scrub("bad value hunter2-secret here", CODE)

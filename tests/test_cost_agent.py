import cost_agent as c


def server(tags):
    return {"address": "aws_instance.web", "folder": ".", "current": "t3.large", "tags": tags,
            "block": ("main.tf", 'resource "aws_instance" "web" {\n  instance_type = "t3.large"\n}')}


def test_capacity_rules():
    need = c.needed({"live_type": "t3.large", "cpu_peak": 18, "cpu_avg": 7, "mem_peak": 35})
    assert c.fits("t3.medium", need) == ""
    assert "memory" in c.fits("t3.small", need)


def test_new_server_without_data_gets_no_size(monkeypatch):
    monkeypatch.setenv("METRICS_SOURCE", "sample")
    monkeypatch.setattr(c, "decide", lambda *a: (_ for _ in ()).throw(AssertionError("no model call")))
    item = c.review_server(server({"Name": "demo-new"}), {})
    assert item["recommended"] == "" and item["verdict"].startswith("No usage data yet")


def test_model_cannot_recommend_a_size_that_does_not_fit(monkeypatch):
    monkeypatch.setenv("METRICS_SOURCE", "sample")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(c, "decide", lambda *a: c.Action(action="check_size", argument="t3.nano"))
    item = c.review_server(server({"Name": "demo-web"}), {})
    assert item["recommended"] == "" and item["verdict"].startswith("Keep t3.large")
    assert "SAMPLE" in item["basis"]


def test_priced_size_must_be_cheaper(monkeypatch, tmp_path):
    (tmp_path / "main.tf").write_text(server({})["block"][1])
    plans = [{"dir": ".", "ok": True, "plan": {}}]
    ctx = {"root": tmp_path, "findings": [], "money": {"status": "ok", "total": 66.0, "failed": 0},
           "analyze": lambda root: ([], [], plans), "price": lambda p: {"status": "ok", "total": 33.0, "failed": 0}}
    need = {"vcpu": 0.4, "memory": 2.8}
    passed, message, _ = c.test_size("t3.medium", server({}), need, ctx)
    assert passed and "saves $33.00" in message
    ctx["price"] = lambda p: {"status": "ok", "total": 66.0, "failed": 0}
    assert c.test_size("t3.medium", server({}), need, ctx)[:2] == (False, "it is not cheaper")

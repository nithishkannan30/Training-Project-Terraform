"""Runs the real pipeline on labelled examples: does it catch bad code and stay quiet on good code?"""
import json, shutil, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "worker"))
import report
import worker

expected = json.loads((HERE / "expected.json").read_text())
tools = ["checkov", "trivy", "opa"]
caught, false_alarms, rows, seconds = dict.fromkeys(tools + ["all"], 0), dict.fromkeys(tools + ["all"], 0), [], []

for name, want in expected.items():
    with tempfile.TemporaryDirectory() as tmp:  # a copy, because scan() deletes config files
        shutil.copytree(HERE / "cases" / name, tmp, dirs_exist_ok=True)
        start = time.time()
        results = worker.analyze(Path(tmp))
        seconds.append(time.time() - start)
        findings, _ = report.normalize(results, Path(tmp))
    if any(f["rule_id"] in ("PLAN_ERROR", "PARSE_ERROR") for f in findings):
        sys.exit(f"{name}: the code could not be planned or read, so the numbers would be wrong")
    sources = {s for f in findings if f["rule_id"] == want["rule"] for s in f["source"].split("+")}
    hit = {tool: tool in sources for tool in tools} | {"all": bool(sources)}
    for tool, found in hit.items():
        if found and want["report"]:
            caught[tool] += 1
        if found and not want["report"]:
            false_alarms[tool] += 1
    ok = hit["all"] == want["report"]
    rows.append(f"| {name} | {want['rule']} | {'report' if want['report'] else 'stay quiet'} | "
                f"{', '.join(sorted(sources)) or '-'} | {'pass' if ok else 'FAIL'} |")

bad = sum(w["report"] for w in expected.values())
print("| Case | Rule | Expected | Reported by | Result |\n| --- | --- | --- | --- | --- |")
print("\n".join(rows))
print(f"\n| Tool | Problems caught (of {bad}) | False alarms (of {len(expected) - bad}) |\n| --- | --- | --- |")
for tool in tools + ["all"]:
    print(f"| {'combined' if tool == 'all' else tool} | {caught[tool]} | {false_alarms[tool]} |")
print(f"\nAverage time per case: {sum(seconds) / len(seconds):.1f} s")

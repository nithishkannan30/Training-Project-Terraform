"""Asks Infracost what the planned resources would cost per month."""
import json, os, subprocess, tempfile
from pathlib import Path

COMPANY = Path(__file__).resolve().parent.parent / "policies" / "data" / "company.json"


def run_infracost(plan, tmp):
    path = Path(tmp) / "plan.json"
    path.write_text(json.dumps(plan))
    env = {"PATH": os.environ["PATH"], "HOME": "/tmp",
           "INFRACOST_CLI_AUTHENTICATION_TOKEN": os.environ["INFRACOST_CLI_AUTHENTICATION_TOKEN"]}
    # Run from an empty folder, so the PR cannot supply an Infracost config file
    done = subprocess.run(["infracost", "scan", str(path), "--json"],
                          cwd=tmp, env=env, capture_output=True, text=True, timeout=600)
    if done.returncode != 0:  # it can still print a $0 result, which we must not trust
        raise RuntimeError(done.stderr[-800:])
    return json.loads(done.stdout)


def monthly(resource):
    """A resource's cost is the sum of its parts. Infracost sends numbers as text."""
    own = sum(float(c.get("total_monthly_cost") or 0) for c in resource.get("cost_components") or [])
    return own + sum(monthly(sub) for sub in resource.get("subresources") or [])


def by_usage(resource):
    """True when part of the price depends on how much the resource gets used."""
    return (any(c.get("usage_unknown") for c in resource.get("cost_components") or [])
            or any(by_usage(sub) for sub in resource.get("subresources") or []))


def estimate(plans):
    """Cost is extra information, so a failure here never fails the whole review."""
    if not os.environ.get("INFRACOST_CLI_AUTHENTICATION_TOKEN"):
        return {"status": "skipped", "note": "no Infracost token set"}
    total, resources, unpriced, failed = 0.0, [], 0, 0
    good = [p for p in plans if p["ok"]]
    for p in good:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                data = run_infracost(p["plan"], tmp)
            found = [r for project in data.get("projects") or [] for r in project.get("resources") or []]
            if not found and p["plan"].get("resource_changes"):
                raise RuntimeError("Infracost returned no resources")
            for r in found:
                cost = monthly(r)
                total += cost
                if by_usage(r) or not r.get("is_supported", True):
                    unpriced += 1  # for example S3 storage, or a type Infracost cannot price
                if cost > 0:
                    resources.append([r["name"], cost])
        except Exception as e:
            failed += 1
            print(f"infracost failed for {p['dir']}: {e}", flush=True)
    if failed == len(good):  # also covers "no folder could be planned"
        return {"status": "error", "note": "Infracost could not price this code"}
    limit = json.loads(COMPANY.read_text())["company"].get("max_monthly_cost_usd")
    return {"status": "ok", "total": round(total, 2), "limit": limit, "unpriced": unpriced,
            "failed": failed, "top": sorted(resources, key=lambda r: -r[1])[:5]}

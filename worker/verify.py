"""Applies each AI fix to a copy of the code and re-runs every check on it."""
import re, shutil, tempfile
from pathlib import Path

import ai

# The AI must not pass by silencing a scanner or running commands
FORBIDDEN = re.compile(r"checkov\s*:\s*skip|bridgecrew\s*:\s*skip|cycode\s*:\s*skip|(tfsec|trivy)\s*:\s*ignore|\bprovisioner\b", re.I)


def squash(line):
    return re.sub(r"\s+", "", line)


def restore_secrets(fixed, original):
    """Puts the real values back, in memory only, so the true code gets checked."""
    hidden = {squash(ai.redact(line)): line for line in original.split("\n") if ai.redact(line) != line}
    lines = [hidden.get(squash(line), line) if "<REDACTED>" in line else line for line in fixed.split("\n")]
    code = "\n".join(lines)
    return None if "<REDACTED>" in code else code


def is_one_block(code, original):
    end = re.search(r"^\}", code, re.M)  # the first closing line must also be the last thing
    return bool(end) and end.end() == len(code) and code.split("{")[0].split() == original.split("{")[0].split()


def judge(item, root, findings, skipped, analyze):
    """Returns (True, "") only when the fix is proven to work."""
    folder = str(Path(item["file"]).parent)
    block = ai.find_block(root, folder, item["resource"])
    if not block:
        return False, "original block not found"
    code = restore_secrets(item["fixed_code"].strip(), block[1])
    if code is None:
        return False, "hidden secret values could not be restored"
    if not is_one_block(code, block[1]):
        return False, "fix is not a single copy of the same resource"
    if FORBIDDEN.search(code):
        return False, "fix tries to silence a check or run a command"

    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "code"
        shutil.copytree(root, copy, symlinks=True)
        target = copy / block[0]
        target.write_text(target.read_text(errors="replace").replace(block[1], code, 1))
        new_findings, new_skipped, plans = analyze(copy)

    plan = next((p for p in plans if p["dir"] == folder), None)
    if not plan or not plan["ok"]:
        return False, "Terraform could not plan the fixed code"
    planned = [c["address"].split("[")[0] for c in plan["plan"].get("resource_changes", [])]
    if item["resource"].split("[")[0] not in planned:  # for example count = 0
        return False, "fix removes the resource instead of repairing it"

    def mine(f):
        return f["resource"] == item["resource"] and (folder == "." or f["file"] == folder
                                                      or f["file"].startswith(folder + "/"))

    left = sorted({f["rule_id"] for f in new_findings if mine(f) and f["rule_id"] in item["rules"]})
    if left:
        return False, "still failing: " + ", ".join(left)
    before = {(f["file"], f["resource"], f["rule_id"]) for f in findings}
    added = sorted({f["rule_id"] for f in new_findings if f["severity"] in ("HIGH", "CRITICAL")
                    and (f["file"], f["resource"], f["rule_id"]) not in before})
    if added:
        return False, "creates new problems: " + ", ".join(added)
    if len(new_skipped) > len(skipped):
        return False, "fix adds skipped checks"
    return True, ""


def check(suggestions, root, findings, skipped, analyze):
    for item in suggestions.get("items", []):
        if not item["fixed_code"]:
            item["verified"], item["reason"] = False, "no usable code was suggested"
            continue
        try:
            item["verified"], item["reason"] = judge(item, root, findings, skipped, analyze)
        except Exception as e:  # anything unexpected means "not verified", never "verified"
            item["verified"], item["reason"] = False, "the check could not run"
            print(f"verify failed for {item['resource']}: {e}", flush=True)
        print(f"fix for {item['resource']}: verified={item['verified']} {item['reason']}", flush=True)
    return suggestions

"""Turns Checkov and Trivy output into one list of findings."""

# Same problem, different IDs in the two tools
SAME_ISSUE = {"AWS-0107": "CKV_AWS_24", "AWS-0080": "CKV_AWS_16", "AWS-0086": "CKV_AWS_53",
              "AWS-0087": "CKV_AWS_54", "AWS-0091": "CKV_AWS_55", "AWS-0093": "CKV_AWS_56"}
# Free Checkov gives no severity, so we set it for the rules we care about
SEVERITY = {k: "HIGH" for k in SAME_ISSUE.values()}
BLOCKING = {"HIGH", "CRITICAL"}
ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
MARKER = "<!-- tf-reviewer -->"


def normalize(results, root=""):
    found, skipped = {}, []

    def add(rule, severity, resource, file, line, message, source):
        file = file.lstrip("/")
        key = (file, resource, SAME_ISSUE.get(rule, rule))
        if key in found:
            old = found[key]
            if source not in old["source"].split("+"):
                old["source"] += "+" + source
            old["severity"] = min(old["severity"], severity, key=ORDER.index)
            return
        found[key] = {"rule_id": key[2], "severity": severity, "resource": resource,
                      "file": file, "line": line, "message": message, "source": source}

    checkov = results["checkov"]
    for block in checkov if isinstance(checkov, list) else [checkov]:
        data = block.get("results", {})
        for c in data.get("failed_checks", []):
            add(c["check_id"], (c.get("severity") or SEVERITY.get(c["check_id"], "MEDIUM")).upper(),
                c["resource"], c["file_path"], c["file_line_range"][0], c["check_name"], "checkov")
        for c in data.get("skipped_checks", []):
            skipped.append(f"{c['check_id']} on {c['resource']}")
        for path in data.get("parsing_errors", []):  # unreadable code must never pass
            path = path.removeprefix(str(root)).lstrip("/")
            add("PARSE_ERROR", "HIGH", path, path, 1, "File could not be read by the scanner", "checkov")

    for target in results["trivy"].get("Results", []):
        for m in target.get("Misconfigurations", []):
            cause = m.get("CauseMetadata", {})
            add(m["ID"], m.get("Severity", "UNKNOWN"), cause.get("Resource") or target["Target"],
                target["Target"], cause.get("StartLine", 1), m["Title"], "trivy")

    for p in results.get("plan", []):  # code that cannot be planned must not pass
        if not p["ok"]:
            add("PLAN_ERROR", "HIGH", p["dir"], p["dir"], 1, p["error"][-300:], "terraform")

    for v in results.get("policy", []):
        folder = "" if v["dir"] == "." else v["dir"] + "/"
        same = [f for f in found.values() if f["rule_id"] == v["rule"] and f["resource"] == v["resource"]
                and f["file"].startswith(folder)]
        if same:  # a scanner already reported it, so just credit OPA too
            if "opa" not in same[0]["source"]:
                same[0]["source"] += "+opa"
            same[0]["severity"] = min(same[0]["severity"], "HIGH", key=ORDER.index)
        else:
            add(v["rule"], "HIGH", v["resource"], v["dir"], 0, v["message"], "opa")

    money = results.get("cost", {})
    if money.get("status") == "ok" and money["limit"] is not None and money["total"] > money["limit"]:
        add("ORG_BUDGET", "HIGH", "all resources", ".", 0,
            f"Estimated ${money['total']:.2f}/month is over the ${money['limit']} limit", "infracost")

    findings = sorted(found.values(), key=lambda f: (ORDER.index(f["severity"]), f["file"], f["line"]))
    return findings, skipped


def is_blocked(findings):
    return any(f["severity"] in BLOCKING for f in findings)


def clean(text):  # text from the PR must not break the table or ping people
    return str(text).replace("|", "\\|").replace("\n", " ").replace("`", "'").replace("@", "@\u200b")


def plan_summary(plans):
    changes = [c for p in plans if p["ok"] for c in p["plan"].get("resource_changes", [])]
    created = sum("create" in c["change"]["actions"] for c in changes)
    return f"Plan ran in {sum(p['ok'] for p in plans)} of {len(plans)} folder(s): {created} resources would be created."


def cost_section(money):
    if money.get("status") != "ok":
        return [f"\n**Cost:** not estimated ({money['note']})."] if money else []
    lines = [f"\n**Estimated cost: ${money['total']:.2f} per month**"]
    lines += [f"- `{clean(name)}`: ${amount:.2f}" for name, amount in money["top"]]
    if money["unpriced"]:
        lines.append(f"- {money['unpriced']} resource(s) have usage-based or unsupported charges not counted.")
    if money["failed"]:
        lines.append(f"- {money['failed']} folder(s) could not be priced, so the total is incomplete.")
    return lines


def prose(text):  # AI text: no HTML, links or pings
    return clean(text).replace("<", "&lt;").replace("](", "] (")


def ai_section(ai):
    if ai.get("status") == "error":
        return ["\nAI suggestions could not be generated for this run."]
    if not ai.get("items"):
        return []
    lines = ["\n### Suggested fixes (AI)",
             "**Verified** means the fix passed the same scanners, plan and policies on a copy of this code. "
             "It does not test your app, and some changes make Terraform replace the resource.",
             "`<REDACTED>` marks a hidden value: keep your original there."]
    for item in ai["items"]:
        badge = "✅ Verified" if item.get("verified") else "❌ Not verified: " + clean(item.get("reason", ""))
        lines += [f"<details><summary><code>{clean(item['resource'])}</code> "
                  f"({clean(', '.join(item['rules']))}) {badge}</summary>", "", prose(item["explanation"])]
        if item.get("steps"):
            lines += ["", "Agent steps:"] + [f"{n}. {prose(s)[:200]}" for n, s in enumerate(item["steps"], 1)]
        code = item["fixed_code"]
        if code and len(code) <= 4000:
            lines += ["", "~~~~hcl", code.replace("~~~~", ""), "~~~~"]
        lines += ["", "</details>"]
    return lines


def sizing_section(sizing):
    if not sizing.get("items"):
        return []
    lines = ["\n### Cost optimizer (AI agent)",
             "Advice only: it does not change PASSED or BLOCKED, and you decide. Resizing restarts a running server."]
    for item in sizing["items"]:
        lines += [f"\n**`{clean(item['resource'])}`** ({clean(item['current'])}): {prose(item['verdict'])}",
                  f"- Based on: {prose(item['basis'])}"]
        if item["evidence"]:
            lines.append(f"- Evidence: {prose(item['evidence'])}")
        if item["price"]:
            lines.append(f"- Price: {prose(item['price'])}")
        elif sizing.get("monthly_total") is not None:
            lines.append(f"- Estimated monthly total for this code: ${sizing['monthly_total']:.2f}")
        if item["steps"]:
            lines += ["", "<details><summary>Agent steps</summary>", ""]
            lines += [f"{n}. {prose(s)[:200]}" for n, s in enumerate(item["steps"], 1)] + ["", "</details>"]
    return lines


def intent_section(intent):
    if not intent:
        return []
    lines = ["\n### Intent check (AI agent)"]
    status, flags = intent["status"], intent["flags"]
    if status == "no_changes":
        lines.append("No planned resource is added, changed or removed.")
    elif status == "ok" and flags:
        lines.append(f"**⚠️ {len(flags)} change(s) not explained by the PR title and description:**")
        lines += [f"- `{clean(f['address'])}` ({f['change']}): {prose(f['reason'])}" for f in flags]
    elif status == "ok":
        lines.append("The agent found every change explained by the title and description.")
    elif status == "skipped":
        lines.append("Not checked: no AI key is set.")
    else:
        lines.append("Not checked.")
    if intent["note"]:
        lines.append(f"Note: {prose(intent['note'].strip())}")
    if intent["changes"]:
        lines += ["", f"<details><summary>What this PR changes ({len(intent['changes'])})</summary>", ""]
        lines += [f"- {c['change']}: `{clean(c['address'])}`" for c in intent["changes"]] + ["", "</details>"]
    if status == "ok":
        lines.append("Advice only: it can be wrong, and it does not change PASSED or BLOCKED.")
    return lines


def render(findings, skipped, unformatted, sha, plans=(), money=None, ai=None, sizing=None, intent=None):
    blocking = sum(f["severity"] in BLOCKING for f in findings)
    lines = [MARKER, f"## Terraform review: {'BLOCKED' if blocking else 'PASSED'}",
             f"Commit `{sha[:7]}`: {blocking} blocking, {len(findings) - blocking} other findings.",
             plan_summary(plans)]
    lines += intent_section(intent or {})
    lines += cost_section(money or {})
    if findings:
        lines += ["", "| Severity | Rule | Resource | Location | Problem |", "| --- | --- | --- | --- | --- |"]
        for f in findings[:30]:
            lines.append(f"| {f['severity']} | {f['rule_id']} | `{clean(f['resource'])}` | "
                         f"`{clean(f['file'])}{':' + str(f['line']) if f['line'] else ''}` | {clean(f['message'])} |")
        if len(findings) > 30:
            lines.append(f"\n{len(findings) - 30} more not shown.")
    if skipped:
        lines.append(f"\n**Checks skipped by code comments ({len(skipped)}):** "
                     + ", ".join(clean(s) for s in skipped[:10]))
    if unformatted:
        lines.append(f"\n{len(unformatted)} file(s) need `terraform fmt`.")
    lines += sizing_section(sizing or {})
    lines += ai_section(ai or {})
    return "\n".join(lines)

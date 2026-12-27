"""Helpers for the agent: hide secrets and find a resource block."""
import re
from pathlib import Path

COMPANY = Path(__file__).resolve().parent.parent / "policies" / "data" / "company.json"
MAX_CODE = 6000         # characters of one resource block

SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:sk-|ghp_|github_pat_|ics_|xox[abp]-)[A-Za-z0-9_\-]{10,}"),
    re.compile(r"(?<=://)[^/\s:@\"]+:[^/\s@\"]+(?=@)"),                    # user:password in a URL
    # anything assigned to a name that sounds like a secret
    re.compile(r"(?i)((?:password|passwd|secret|token|api_?key|access_?key|private_key|credential)"
               r"[\w\-]*\"?\s*[=:]\s*)(\"(?:[^\"\\\n]|\\.)*\"|(?<==)(?!var\.|local\.|true\b|false\b)[^\s\"{\[(]{6,})"),
    re.compile(r"\"(?=[^\"]*\d)(?=[^\"]*[A-Z])(?=[^\"]*[a-z])[A-Za-z0-9+/=]{32,}\""),  # long random text
]


def redact(code):
    for pattern in SECRET_PATTERNS:
        if pattern.groups:  # keep the name, hide only the value
            code = pattern.sub(lambda m: m.group(1) + '"<REDACTED>"', code)
        else:
            code = pattern.sub("<REDACTED>", code)
    return code


def find_block(root, folder, resource):
    """Returns (file, block text) for a resource such as aws_instance.app."""
    match = re.fullmatch(r"(aws_\w+)\.([\w\-]+)(\[.*\])?", resource)
    if not match:
        return None
    header = re.compile(rf'^\s*resource\s+"{match[1]}"\s+"{re.escape(match[2])}"\s*\{{', re.M)
    base = Path(root).resolve()
    for path in sorted((base / folder).glob("*.tf")):
        if not path.resolve().is_relative_to(base):  # a link must not point outside the PR
            continue
        text = path.read_text(errors="replace")
        start = header.search(text)
        if not start:
            continue
        rest = text[start.start():].lstrip("\n")
        first = rest.split("\n", 1)[0]
        if first.rstrip().endswith("}"):
            return str(path.relative_to(base)), first
        end = re.search(r"^\}", rest, re.M)  # a formatted block closes at the start of a line
        if end and end.end() <= MAX_CODE:
            return str(path.relative_to(base)), rest[:end.end()]
    return None

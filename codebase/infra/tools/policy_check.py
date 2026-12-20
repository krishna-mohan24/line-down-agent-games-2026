#!/usr/bin/env python3
"""Static guardrail checks for codebase/infra (rules G1-G17 in codebase/infra/AGENTS.md).

Python 3.9+ standard library only; runs the same on Windows, macOS and Linux.

    python3 codebase/infra/tools/policy_check.py               # Terraform + CI checks
    python3 codebase/infra/tools/policy_check.py --check-docs  # also: pointer docs list the same rule IDs
    (Windows: py codebase\\infra\\tools\\policy_check.py)

Prints one line per finding:  file:line [Gx] ERROR|WARN message -> fix
Exit code 1 if there is at least one ERROR, else 0. It is a fast, regex-level check, not a Terraform parser: it
catches the mistakes that have failed real pipelines, and `terraform validate` + `plan` still have the last word.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

INFRA = Path(__file__).resolve().parents[1]  # codebase/infra
ROOT = INFRA.parents[1]  # repo root
CI_FILE = ROOT / ".gitlab-ci.yml"
RULES_DOC = INFRA / "AGENTS.md"
POINTER_DOCS = [
    ROOT / ".github" / "copilot-instructions.md",
    ROOT / ".github" / "instructions" / "terraform.instructions.md",
    ROOT / ".cursor" / "rules" / "terraform.mdc",
    ROOT / ".agents" / "skills" / "terraform-gcp" / "SKILL.md",
]
IMPORT_DOCS = [INFRA / "CLAUDE.md", INFRA / "GEMINI.md"]

# Resource types that accept labels (G10). Cloud SQL uses settings.user_labels.
LABELABLE = {
    "google_storage_bucket",
    "google_cloud_run_v2_service",
    "google_cloud_run_v2_job",
    "google_sql_database_instance",
    "google_secret_manager_secret",
    "google_artifact_registry_repository",
    "google_pubsub_topic",
    "google_pubsub_subscription",
    "google_compute_global_address",
    "google_compute_global_forwarding_rule",
    "google_compute_address",
    "google_compute_forwarding_rule",
}
SECRET_NAME = re.compile(r"PASSWORD|SECRET|TOKEN|API_KEY", re.I)


class Finding:
    def __init__(self, path: Path, line: int, rule: str, level: str, msg: str, fix: str) -> None:
        self.path, self.line, self.rule, self.level, self.msg, self.fix = path, line, rule, level, msg, fix

    def __str__(self) -> str:
        try:
            shown = self.path.relative_to(ROOT).as_posix()
        except ValueError:
            shown = str(self.path)
        return f"{shown}:{self.line} [{self.rule}] {self.level} {self.msg} → {self.fix}"


class Block:
    """A top-level block: resource/data/variable/output/locals/provider/terraform."""

    def __init__(self, path: Path, kind: str, labels: List[str], start: int, body: str, body_offset: int,
                 text: str) -> None:
        self.path, self.kind, self.labels, self.body = path, kind, labels, body
        self.start_line = text.count("\n", 0, start) + 1
        self._text, self._body_offset = text, body_offset

    @property
    def rtype(self) -> str:
        return self.labels[0] if self.labels else ""

    @property
    def name(self) -> str:
        return self.labels[1] if len(self.labels) > 1 else ""

    def line_of(self, body_index: int) -> int:
        return self._text.count("\n", 0, self._body_offset + body_index) + 1

    def comments_before(self, n: int = 6) -> str:
        lines = self._text.splitlines()
        return "\n".join(lines[max(0, self.start_line - 1 - n):self.start_line - 1])


def strip_comments(text: str) -> str:
    """Blank out # and // comments and /* */ outside strings, keeping offsets and newlines."""
    out = list(text)
    i, n, in_str, interp = 0, len(text), False, 0
    while i < n:
        c = text[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == "$" and text[i + 1:i + 2] == "{":
                interp += 1
                in_str = False
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if interp and c == "}":
            interp -= 1
            in_str = True
            i += 1
            continue
        if c == '"':
            in_str = True
            i += 1
            continue
        if c == "#" or (c == "/" and text[i + 1:i + 2] == "/"):
            j = text.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = " "
            i = j
            continue
        if c == "/" and text[i + 1:i + 2] == "*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
            continue
        i += 1
    return "".join(out)


def matching_brace(code: str, open_idx: int) -> int:
    depth, i, in_str = 0, open_idx, False
    while i < len(code):
        c = code[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(code) - 1


TOP = re.compile(r'^(resource|data|variable|output|locals|provider|terraform|module)\b((?:\s+"[^"]*")*)\s*\{', re.M)


def parse_blocks(path: Path, text: str) -> List[Block]:
    code = strip_comments(text)
    blocks = []
    for m in TOP.finditer(code):
        open_idx = m.end() - 1
        close = matching_brace(code, open_idx)
        labels = re.findall(r'"([^"]*)"', m.group(2))
        blocks.append(Block(path, m.group(1), labels, m.start(), code[open_idx + 1:close], open_idx + 1, text))
    return blocks


def sub_blocks(body: str, name: str) -> List[Tuple[int, str]]:
    """Nested blocks `name {` inside body: (index, inner text)."""
    found = []
    for m in re.finditer(r'(?:^|\n)\s*' + re.escape(name) + r'(?:\s+"[^"]*")?\s*\{', body):
        open_idx = m.end() - 1
        close = matching_brace(body, open_idx)
        found.append((m.start(), body[open_idx + 1:close]))
    return found


def attr(body: str, name: str) -> Optional[Tuple[int, str]]:
    m = re.search(r'(?:^|\n)\s*' + re.escape(name) + r'\s*=\s*([^\n]*)', body)
    return (m.start(), m.group(1).strip()) if m else None


def list_after(body: str, name: str) -> str:
    """The text of a list attribute (`name = [ ... ]`), whitespace removed; brackets inside are fine."""
    m = re.search(r"(?:^|\n)\s*" + re.escape(name) + r"\s*=\s*\[", body)
    if not m:
        return ""
    depth, i = 0, m.end() - 1
    while i < len(body):
        if body[i] == "[":
            depth += 1
        elif body[i] == "]":
            depth -= 1
            if depth == 0:
                break
        i += 1
    return re.sub(r"\s+", "", body[m.end():i])


def check_terraform(files: List[Path], findings: List[Finding]) -> None:
    all_blocks: List[Block] = []
    texts: Dict[Path, str] = {}
    for f in files:
        text = f.read_text(encoding="utf-8")
        texts[f] = text
        all_blocks.extend(parse_blocks(f, text))

        # G14: things `terraform fmt -check` rejects that are easy to spot without Terraform.
        for no, line in enumerate(text.splitlines(), 1):
            if "\t" in line:
                findings.append(Finding(f, no, "G14", "ERROR", "tab character; terraform fmt uses 2 spaces",
                                        "run terraform fmt -recursive (or replace tabs with spaces)"))
            if line != line.rstrip():
                findings.append(Finding(f, no, "G14", "ERROR", "trailing whitespace",
                                        "run terraform fmt -recursive"))
        if text and not text.endswith("\n"):
            findings.append(Finding(f, text.count("\n") + 1, "G14", "ERROR", "file does not end with a newline",
                                    "run terraform fmt -recursive"))

        # G15: a Checkov skip needs a reason.
        for no, line in enumerate(text.splitlines(), 1):
            m = re.search(r"checkov:skip=([A-Z0-9_]+)(.*)", line)
            if m and len(m.group(2).strip(" :")) < 8:
                findings.append(Finding(f, no, "G15", "ERROR", f"checkov skip {m.group(1)} has no reason",
                                        "write '# checkov:skip=CKV_xx: <why this is intentional>'"))

    # Locals maps, for resolving account_id = "${local.prefix}-${each.key}".
    prefix = "ag"
    for b in all_blocks:
        if b.kind == "variable" and b.rtype == "prefix":
            d = attr(b.body, "default")
            if d:
                prefix = d[1].strip('"')
    local_maps: Dict[str, List[str]] = {}
    for b in all_blocks:
        if b.kind != "locals":
            continue
        for m in re.finditer(r'(?:^|\n)\s*([a-z_][a-z0-9_]*)\s*=\s*\{', b.body):
            close = matching_brace(b.body, m.end() - 1)
            inner = b.body[m.end():close]
            keys = re.findall(r'(?:^|\n)\s*"?([A-Za-z0-9_-]+)"?\s*=', inner)
            local_maps[m.group(1)] = keys
            if m.group(1).startswith("env"):
                for k in keys:
                    if SECRET_NAME.search(k):
                        findings.append(Finding(b.path, b.line_of(m.start()), "G7", "ERROR", f"local.{m.group(1)}"
                                                f" sets {k} as plain text", "use value_source { secret_key_ref }"))

    has_ci_actas = False
    has_runtime_sa = False
    resources = [b for b in all_blocks if b.kind == "resource"]

    for b in all_blocks:
        line = b.start_line
        if b.kind == "variable" and SECRET_NAME.search(b.rtype):
            findings.append(Finding(b.path, line, "G7", "ERROR", f'variable "{b.rtype}" looks like a secret',
                                    "generate it with random_password and store it in Secret Manager; never pass "
                                    "secrets as TF_VAR"))
        if b.kind == "output":
            if re.search(r"random_password\.|secret_version\.|\.secret_data|\.password\b", b.body) and \
                    not re.search(r"sensitive\s*=\s*true", b.body):
                findings.append(Finding(b.path, line, "G7", "ERROR", f'output "{b.rtype}" exposes a secret',
                                        "remove the output, or at least mark it sensitive = true"))
        if b.kind == "provider" and b.rtype == "google":
            if not re.search(r"billing_project\s*=", b.body) or \
                    not re.search(r"user_project_override\s*=\s*true", b.body):
                findings.append(Finding(b.path, line, "G8", "ERROR", "google provider lacks billing_project / "
                                        "user_project_override", "set billing_project = var.project_id and "
                                        "user_project_override = true"))
        if b.kind != "resource":
            continue
        t, body = b.rtype, b.body

        # G1: project IAM only as additive members; authoritative forms would wipe CloudOps' grants.
        if t in ("google_project_iam_policy", "google_project_iam_binding", "google_project_iam_audit_config") or \
                t.startswith("google_organization_iam_"):
            findings.append(Finding(b.path, line, "G1", "ERROR", f"{t} is authoritative project/org IAM: it replaces "
                                    "grants Terraform does not own (CloudOps', the CI service account's)",
                                    "use google_project_iam_member (additive), or grant on the resource itself"))
        if t == "google_project_service":
            findings.append(Finding(b.path, line, "G2", "ERROR", "the CI service account cannot enable APIs",
                                    "remove it and add the API to the CloudOps list in codebase/infra/README.md"))
        if t == "google_service_account_key":
            findings.append(Finding(b.path, line, "G3", "ERROR", "service account keys are disabled by org policy",
                                    "use Workload Identity Federation / the runtime service account instead"))

        if t == "google_service_account":
            has_runtime_sa = True
            a = attr(body, "account_id")
            if a:
                raw = a[1].strip().strip('"')
                candidates = [raw]
                if "each.key" in raw:
                    fe = attr(body, "for_each")
                    keys: List[str] = []
                    if fe:
                        m = re.match(r"local\.([a-z0-9_]+)", fe[1])
                        if m:
                            keys = local_maps.get(m.group(1), [])
                    candidates = [raw.replace("${each.key}", k) for k in keys] or [raw]
                for c in candidates:
                    resolved = c.replace("${local.prefix}", prefix).replace("${var.prefix}", prefix)
                    if "${" in resolved:
                        continue
                    if not (6 <= len(resolved) <= 30) or not re.fullmatch(r"[a-z][a-z0-9-]*[a-z0-9]", resolved):
                        findings.append(Finding(b.path, b.line_of(a[0]), "G6", "ERROR",
                                                f"service account id '{resolved}' ({len(resolved)} chars) breaks "
                                                "the 6-30 char [a-z][a-z0-9-] rule",
                                                "shorten the key or the prefix"))

        if t in ("google_service_account_iam_member", "google_service_account_iam_binding") and \
                "roles/iam.serviceAccountUser" in body and "ci_service_account" in body:
            has_ci_actas = True

        # G10 labels
        if t in LABELABLE:
            label_attr = "user_labels" if t == "google_sql_database_instance" else "labels"
            if not re.search(r"(?:^|\n)\s*" + label_attr + r"\s*=", body):
                findings.append(Finding(b.path, line, "G10", "ERROR", f"{t}.{b.name} has no {label_attr}",
                                        f"add {label_attr} = local.labels (merge() extra keys if needed)"))

        # Cloud Run v2
        if t in ("google_cloud_run_v2_service", "google_cloud_run_v2_job"):
            want = "template[0].containers[0].image" if t.endswith("service") \
                else "template[0].template[0].containers[0].image"
            if want not in list_after(body, "ignore_changes"):
                findings.append(Finding(b.path, line, "G4", "ERROR", f"{t}.{b.name} lets Terraform own the image",
                                        "use a placeholder image and lifecycle { ignore_changes = [client, "
                                        f"client_version, {want}] }}"))
            dp = attr(body, "deletion_protection")
            if not dp or dp[1] != "false":
                findings.append(Finding(b.path, line, "G11", "ERROR", f"{t}.{b.name} has deletion protection on "
                                        "(the v2 default), which blocks replacements",
                                        "set deletion_protection = false"))
            if "google_service_account_iam_member." not in list_after(body, "depends_on"):
                findings.append(Finding(b.path, line, "G5", "WARN", f"{t}.{b.name} does not depend on the CI "
                                        "service account's actAs grant", "add depends_on = "
                                        "[google_service_account_iam_member.ci_act_as]"))
            for idx, env in sub_blocks(body, "env"):
                n = attr(env, "name")
                v = attr(env, "value")
                if n and v and SECRET_NAME.search(n[1]):
                    findings.append(Finding(b.path, b.line_of(idx), "G7", "ERROR", f"env {n[1]} is set as plain "
                                            "text", "use value_source { secret_key_ref { secret, version } }"))
            ing = attr(body, "ingress")
            if ing and "INGRESS_TRAFFIC_ALL" in ing[1]:
                has_iam = any(r.rtype == "google_cloud_run_v2_service_iam_member" and
                              f"{t}.{b.name}." in r.body for r in resources)
                if not has_iam:
                    findings.append(Finding(b.path, line, "G17", "WARN", f"{b.name} accepts traffic from anywhere "
                                            "and has no invoker grant", "use ingress "
                                            "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER behind the LB, or keep IAM "
                                            "required and grant run.invoker to one service account"))
                elif "IAM" not in b.comments_before():
                    findings.append(Finding(b.path, line, "G17", "WARN", f"{b.name} uses INGRESS_TRAFFIC_ALL "
                                            "without a comment saying who may invoke it",
                                            "add a comment above the resource explaining the IAM protection"))
            # Plain-text env values in maps fed to dynamic "env" blocks.
            for m in re.finditer(r"(?:^|\n)\s*([A-Z][A-Z0-9_]*)\s*=", body):
                if SECRET_NAME.search(m.group(1)):
                    findings.append(Finding(b.path, b.line_of(m.start()), "G7", "ERROR", f"env {m.group(1)} is "
                                            "set as plain text", "use value_source { secret_key_ref { secret, "
                                            "version } }"))

        if t in ("google_cloud_scheduler_job",) or (t == "google_pubsub_subscription" and "oidc_token" in body):
            if "google_service_account_iam_member." not in list_after(body, "depends_on"):
                findings.append(Finding(b.path, line, "G5", "WARN", f"{t}.{b.name} runs as a service account but "
                                        "does not depend on the CI actAs grant", "add depends_on = "
                                        "[google_service_account_iam_member.ci_act_as]"))

        if t == "google_sql_database_instance":
            dp = attr(body, "deletion_protection")
            if dp and dp[1] == "false":
                findings.append(Finding(b.path, b.line_of(dp[0]), "G11", "ERROR", "Cloud SQL deletion protection "
                                        "is off", "keep deletion_protection = true (var.sql_deletion_protection)"))
            if re.search(r"ipv4_enabled\s*=\s*true", body):
                findings.append(Finding(b.path, line, "G7", "WARN", "Cloud SQL has a public IP",
                                        "use ipv4_enabled = false with private_network (Direct VPC egress)"))

        if t == "google_storage_bucket":
            n = attr(body, "name")
            if n and "random_id." not in n[1]:
                findings.append(Finding(b.path, b.line_of(n[0]), "G12", "ERROR", "bucket names are global; this "
                                        "one has no random suffix", 'name it "${local.prefix}-<what>-'
                                        '${random_id.suffix.hex}"'))

        for key in ("count", "for_each"):
            a = attr(body, key)
            if a and re.search(r"random_\w+\.|\.(id|uri|address|private_ip_address|result|email)\b", a[1]):
                findings.append(Finding(b.path, b.line_of(a[0]), "G13", "WARN", f"{key} depends on a value that "
                                        "may be unknown at plan time", "key it on static values (a local map "
                                        "or a literal set)"))

        # G17: no public principals anywhere (org policy enforces public access prevention).
        for m in re.finditer(r"allUsers|allAuthenticatedUsers", body):
            findings.append(Finding(b.path, b.line_of(m.start()), "G17", "ERROR", f"public principal in "
                                    f"{t}.{b.name}", "nothing is public: the LB reads the private frontend bucket "
                                    "as its service agent, and Cloud Run sits behind the LB with "
                                    "invoker_iam_disabled = true"))

    if has_runtime_sa and not has_ci_actas:
        findings.append(Finding(INFRA / "service_accounts.tf", 1, "G5", "ERROR", "no roles/iam.serviceAccountUser "
                                "grant for var.ci_service_account", "add google_service_account_iam_member "
                                "ci_act_as for every runtime service account"))

    lock = INFRA / ".terraform.lock.hcl"
    if not lock.exists():
        findings.append(Finding(lock, 1, "G16", "WARN", ".terraform.lock.hcl is not committed",
                                "run terraform providers lock -platform=linux_amd64 -platform=darwin_arm64 "
                                "-platform=darwin_amd64 -platform=windows_amd64 in codebase/infra and commit it"))


def check_ci(findings: List[Finding]) -> None:
    if not CI_FILE.exists():
        return
    text = CI_FILE.read_text(encoding="utf-8")
    for no, line in enumerate(text.splitlines(), 1):
        code = line.split("#", 1)[0] if line.lstrip().startswith("#") else line
        if re.search(r"-lock=false|-refresh=false|terraform\s+state\s+(rm|mv|push)|import\b.*\|\|\s*true", code):
            findings.append(Finding(CI_FILE, no, "G9", "ERROR", "unsafe Terraform flag or state surgery in CI",
                                    "remove it; fix the root cause and apply only the reviewed plan"))
        if re.search(r"(export\s+GOOGLE_CLOUD_QUOTA_PROJECT|^\s*GOOGLE_CLOUD_QUOTA_PROJECT\s*:)", code):
            findings.append(Finding(CI_FILE, no, "G8", "ERROR", "GOOGLE_CLOUD_QUOTA_PROJECT breaks impersonation "
                                    "(USER_PROJECT_DENIED)", "use gcloud config set billing/quota_project"))
        if re.search(r"GOOGLE_APPLICATION_CREDENTIALS_JSON|service[-_]account[-_]key|\.json\s*\|\s*base64", code,
                     re.I):
            findings.append(Finding(CI_FILE, no, "G3", "ERROR", "looks like a service account key in CI",
                                    "use the .gcp-auth WIF job (no keys)"))
    if "policy_check.py" not in text:
        findings.append(Finding(CI_FILE, 1, "G14", "ERROR", "CI does not run policy_check.py",
                                "add the infra:policy job"))


def rule_ids(text: str) -> List[str]:
    return sorted(set(re.findall(r"\bG(?:1[0-7]|[1-9])\b", text)), key=lambda s: int(s[1:]))


def check_docs(findings: List[Finding]) -> None:
    if not RULES_DOC.exists():
        findings.append(Finding(RULES_DOC, 1, "G14", "ERROR", "rules doc missing", "restore codebase/infra/AGENTS.md"))
        return
    want = rule_ids(RULES_DOC.read_text(encoding="utf-8"))
    for doc in POINTER_DOCS:
        if not doc.exists():
            findings.append(Finding(doc, 1, "G14", "ERROR", "pointer doc missing",
                                    "recreate it from codebase/infra/AGENTS.md"))
            continue
        have = rule_ids(doc.read_text(encoding="utf-8"))
        missing = [r for r in want if r not in have]
        extra = [r for r in have if r not in want]
        if missing or extra:
            findings.append(Finding(doc, 1, "G14", "ERROR", f"rule IDs drifted from codebase/infra/AGENTS.md "
                                    f"(missing {missing or '-'}, unknown {extra or '-'})",
                                    "update the condensed rules block to match AGENTS.md"))
    for doc in IMPORT_DOCS:
        if not doc.exists() or "@AGENTS.md" not in doc.read_text(encoding="utf-8"):
            findings.append(Finding(doc, 1, "G14", "ERROR", "must import @AGENTS.md",
                                    "make the file contain the line @AGENTS.md"))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check-docs", action="store_true", help="also check the pointer docs' rule IDs")
    args = parser.parse_args()

    findings: List[Finding] = []
    tf_files = sorted(p for p in INFRA.rglob("*.tf") if ".terraform" not in p.parts)
    check_terraform(tf_files, findings)
    check_ci(findings)
    if args.check_docs:
        check_docs(findings)

    findings.sort(key=lambda f: (f.level != "ERROR", str(f.path), f.line))
    for f in findings:
        print(f)
    errors = sum(1 for f in findings if f.level == "ERROR")
    warns = len(findings) - errors
    print(f"policy_check: {len(tf_files)} .tf files, {errors} error(s), {warns} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

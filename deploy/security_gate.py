#!/usr/bin/env python3
"""Evidence-bound image security gate.

Rejects CRITICAL/HIGH findings that are not covered by reviewed dispositions.
Runtime: any CRITICAL/HIGH fails. Builder/Postgres: must match package rule or CVE entry.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SEVERITIES = ("CRITICAL", "HIGH")
ALLOWED_DISPOSITIONS = {
    "NOT AFFECTED",
    "NOT APPLICABLE",
    "VENDOR BACKPORT",
    "AFFECTED UNFIXED",
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def iter_findings(scan: dict):
    for result in scan.get("Results") or []:
        for vuln in result.get("Vulnerabilities") or []:
            if vuln.get("Severity") in SEVERITIES:
                yield vuln


def match_finding(finding: dict, role_cfg: dict) -> dict | None:
    cve = finding.get("VulnerabilityID") or ""
    pkg = finding.get("PkgName") or ""
    for entry in role_cfg.get("cve_entries") or []:
        if entry.get("cve") == cve and entry.get("package") == pkg:
            return entry
    for rule in role_cfg.get("package_rules") or []:
        if rule.get("package") == pkg:
            return rule
    return None


def evaluate(scan_path: Path, dispositions_path: Path, role: str) -> int:
    scan = load_json(scan_path)
    dispositions = load_json(dispositions_path)
    policy = dispositions.get("policy") or {}
    if role not in ("runtime", "builder", "postgres"):
        print(f"unknown role {role}", file=sys.stderr)
        return 2
    roles = dispositions.get("roles") or {}
    if role not in roles:
        print(f"missing dispositions for role {role}", file=sys.stderr)
        return 2
    role_cfg = roles[role]
    findings = list(iter_findings(scan))
    unresolved = []
    accepted = []
    for finding in findings:
        if policy.get(role) == "reject_all_high_critical":
            unresolved.append(finding)
            continue
        match = match_finding(finding, role_cfg)
        if not match:
            unresolved.append(finding)
            continue
        disposition = match.get("disposition")
        if disposition not in ALLOWED_DISPOSITIONS:
            unresolved.append(finding)
            continue
        if match.get("disposition") == "AFFECTED UNFIXED" and not match.get("basis"):
            unresolved.append(finding)
            continue
        accepted.append(
            {**finding, "accepted_disposition": disposition, "basis": match.get("basis")}
        )

    summary = {
        "role": role,
        "scan": str(scan_path),
        "high_critical_total": len(findings),
        "accepted": len(accepted),
        "unresolved": len(unresolved),
    }
    print(json.dumps(summary))
    if unresolved:
        for finding in unresolved:
            print(
                "UNRESOLVED",
                finding.get("Severity"),
                finding.get("VulnerabilityID"),
                finding.get("PkgName"),
                finding.get("InstalledVersion"),
            )
        print(f"security_gate_FAIL role={role} unresolved={len(unresolved)}", file=sys.stderr)
        return 1
    print(f"security_gate_OK role={role} accepted={len(accepted)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", required=True, type=Path)
    parser.add_argument("--dispositions", required=True, type=Path)
    parser.add_argument("--role", required=True, choices=("runtime", "builder", "postgres"))
    args = parser.parse_args()
    return evaluate(args.scan, args.dispositions, args.role)


if __name__ == "__main__":
    sys.exit(main())

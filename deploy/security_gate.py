#!/usr/bin/env python3
"""Evidence-bound image security gate.

HIGH/CRITICAL findings pass only with an exact reviewed finding record
(CVE + package + installed version + artifact). No blanket package rules.
AFFECTED UNFIXED / UNKNOWN are never auto-accepted. Malformed scans fail closed.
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
}
REQUIRED_FINDING_FIELDS = (
    "cve",
    "package",
    "installed",
    "disposition",
    "basis",
    "affected_artifact",
)


def load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        raise SystemExit(f"scan_missing {path}")
    except json.JSONDecodeError as exc:
        raise SystemExit(f"scan_malformed {path}: {exc}")
    if not isinstance(data, dict):
        raise SystemExit(f"scan_malformed {path}: root not object")
    return data


def iter_findings(scan: dict, scan_path: Path):
    if "Results" not in scan:
        raise SystemExit(f"scan_malformed {scan_path}: missing Results")
    results = scan.get("Results")
    if not isinstance(results, list):
        raise SystemExit(f"scan_malformed {scan_path}: Results not list")
    if not results:
        raise SystemExit(f"scan_incomplete {scan_path}: empty Results")
    for result in results:
        if not isinstance(result, dict):
            raise SystemExit(f"scan_malformed {scan_path}: result not object")
        if not (result.get("Target") or result.get("ArtifactName")):
            raise SystemExit(f"scan_incomplete {scan_path}: result missing Target")
        vulns = result.get("Vulnerabilities")
        if vulns is None:
            continue
        if not isinstance(vulns, list):
            raise SystemExit(f"scan_malformed {scan_path}: Vulnerabilities not list")
        for vuln in vulns:
            if not isinstance(vuln, dict):
                raise SystemExit(f"scan_malformed {scan_path}: vulnerability not object")
            severity = vuln.get("Severity")
            if severity not in SEVERITIES:
                continue
            for field in ("VulnerabilityID", "PkgName", "InstalledVersion"):
                if not vuln.get(field):
                    raise SystemExit(
                        f"scan_malformed {scan_path}: missing {field} in {vuln}"
                    )
            yield vuln


def match_finding(
    finding: dict, reviewed: list, scan_targets: list[str]
) -> dict | None:
    cve = finding.get("VulnerabilityID") or ""
    pkg = finding.get("PkgName") or ""
    installed = finding.get("InstalledVersion") or ""
    for entry in reviewed:
        if not (
            entry.get("cve") == cve
            and entry.get("package") == pkg
            and entry.get("installed") == installed
        ):
            continue
        if not artifact_in_scan_targets(entry, scan_targets):
            continue
        return entry
    return None


def artifact_in_scan_targets(entry: dict, scan_targets: list[str]) -> bool:
    """Reviewed disposition must point at the scanned component/target."""
    if not scan_targets:
        return False
    needles = []
    if entry.get("scan_target_contains"):
        needles.append(str(entry["scan_target_contains"]).lower())
    artifact = (entry.get("affected_artifact") or "").lower()
    if artifact:
        needles.append(artifact)
        head = artifact.split("#", 1)[0]
        if head.startswith("builder:"):
            head = head.split(":", 1)[1]
        if head:
            needles.append(head)
    if not needles:
        return False
    for target in scan_targets:
        target_l = (target or "").lower()
        if not target_l:
            continue
        for needle in needles:
            if needle and (needle in target_l or target_l in needle):
                return True
    return False


def validate_reviewed_entry(entry: dict) -> str | None:
    for field in REQUIRED_FINDING_FIELDS:
        if not entry.get(field):
            return f"missing {field}"
    if entry.get("disposition") not in ALLOWED_DISPOSITIONS:
        return f"disposition {entry.get('disposition')!r} not auto-acceptable"
    return None


def evaluate(scan_path: Path, dispositions_path: Path, role: str) -> int:
    scan = load_json(scan_path)
    dispositions = load_json(dispositions_path)
    if role not in ("runtime", "builder", "postgres"):
        print(f"unknown role {role}", file=sys.stderr)
        return 2
    policy = dispositions.get("policy") or {}
    roles = dispositions.get("roles") or {}
    if role not in roles:
        print(f"missing dispositions for role {role}", file=sys.stderr)
        return 2

    reviewed = roles[role].get("findings") or []
    bad_entries = []
    for entry in reviewed:
        err = validate_reviewed_entry(entry)
        if err:
            bad_entries.append((entry.get("cve"), entry.get("package"), err))
    if bad_entries:
        for row in bad_entries:
            print("BAD_REVIEWED_ENTRY", *row, file=sys.stderr)
        print("security_gate_FAIL malformed dispositions", file=sys.stderr)
        return 2

    scan_targets = [
        (r.get("Target") or r.get("ArtifactName") or "")
        for r in (scan.get("Results") or [])
        if isinstance(r, dict)
    ]
    findings = list(iter_findings(scan, scan_path))
    unresolved = []
    accepted = []
    for finding in findings:
        if policy.get(role) == "reject_all_high_critical":
            unresolved.append((finding, "runtime policy rejects all HIGH/CRITICAL"))
            continue
        match = match_finding(finding, reviewed, scan_targets)
        if not match:
            unresolved.append((finding, "no exact CVE+package+installed record"))
            continue
        disposition = match.get("disposition")
        if disposition not in ALLOWED_DISPOSITIONS:
            unresolved.append((finding, f"disposition {disposition} not auto-acceptable"))
            continue
        accepted.append(
            {
                **finding,
                "accepted_disposition": disposition,
                "basis": match.get("basis"),
                "affected_artifact": match.get("affected_artifact"),
            }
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
        for finding, reason in unresolved:
            print(
                "UNRESOLVED",
                finding.get("Severity"),
                finding.get("VulnerabilityID"),
                finding.get("PkgName"),
                finding.get("InstalledVersion"),
                reason,
            )
        print(
            f"security_gate_FAIL role={role} unresolved={len(unresolved)}",
            file=sys.stderr,
        )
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

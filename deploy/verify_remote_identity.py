#!/usr/bin/env python3
"""Validate registry manifest digest, platform, and remote config identity."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def norm(value: str) -> str:
    value = (value or "").strip().lower()
    return value.split(":", 1)[1] if value.startswith("sha256:") else value


def require_sha256(value: str, label: str) -> str:
    candidate = value.strip()
    if not candidate.startswith("sha256:"):
        candidate = f"sha256:{norm(candidate)}"
    if not SHA256_RE.match(candidate):
        raise SystemExit(f"invalid_{label}_digest {value!r}")
    return candidate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-manifest", required=True, type=Path)
    parser.add_argument("--platform-manifest", type=Path)
    parser.add_argument("--remote-inspect", required=True, type=Path)
    parser.add_argument("--accepted-image-id", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    raw = json.loads(args.raw_manifest.read_text())
    inspect = json.loads(args.remote_inspect.read_text())
    accepted = require_sha256(args.accepted_image_id, "accepted")

    manifests = raw.get("manifests") or []
    platform = None
    config_digest = None
    if manifests:
        for entry in manifests:
            plat = entry.get("platform") or {}
            if plat.get("os") == "linux" and plat.get("architecture") == "amd64":
                platform = {"os": "linux", "architecture": "amd64"}
                config_digest = entry.get("digest")
                break
        if not platform:
            print("missing linux/amd64 in index", file=sys.stderr)
            return 1
        if args.platform_manifest:
            plat = json.loads(args.platform_manifest.read_text())
            cfg = (plat.get("config") or {}).get("digest")
            if not cfg:
                print("missing config digest in platform manifest", file=sys.stderr)
                return 1
            config_digest = cfg
            if not (plat.get("os") == "linux" and plat.get("architecture") == "amd64"):
                print(
                    f"unexpected platform {plat.get('os')}/{plat.get('architecture')}",
                    file=sys.stderr,
                )
                return 1
    else:
        platform = {
            "os": raw.get("os"),
            "architecture": raw.get("architecture"),
        }
        if platform["os"] != "linux" or platform["architecture"] != "amd64":
            print(f"unexpected platform {platform}", file=sys.stderr)
            return 1
        cfg = (raw.get("config") or {}).get("digest")
        if not cfg:
            print("missing config digest in manifest", file=sys.stderr)
            return 1
        config_digest = cfg

    manifest_digest = None
    man = inspect.get("Manifest") or inspect.get("manifest") or {}
    manifest_digest = man.get("Digest") or man.get("digest") or raw.get("digest")
    if not manifest_digest and manifests:
        # index digest may not be present; require at least platform manifest digest
        manifest_digest = config_digest
    if manifest_digest:
        manifest_digest = require_sha256(str(manifest_digest), "manifest")
    else:
        print("missing registry manifest digest", file=sys.stderr)
        return 1

    config_digest = require_sha256(str(config_digest), "config")
    if norm(config_digest) != norm(accepted):
        print(
            f"identity_MISMATCH label=remote-config-identity "
            f"expected={accepted} actual={config_digest}",
            file=sys.stderr,
        )
        report = {
            "remote_manifest_digest": manifest_digest,
            "remote_config_digest": config_digest,
            "accepted_image_id": accepted,
            "platform": platform,
            "status": "MISMATCH",
        }
        args.out.write_text(json.dumps(report, indent=2) + "\n")
        return 1

    report = {
        "remote_manifest_digest": manifest_digest,
        "remote_config_digest": config_digest,
        "accepted_image_id": accepted,
        "platform": platform,
        "status": "OK",
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print(f"identity_OK label=remote-config-identity digest={config_digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

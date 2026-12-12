#!/usr/bin/env python3
"""Publication identity verification (publish job / local registry round-trip).

Reads evidence/ produced by a registry publish or local push:
  remote-manifest-raw.json, remote-inspect.json, local-identity.json
Writes: remote-image-config.json, remote-identity.json, registry/config digests.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=Path("evidence"))
    parser.add_argument("--image", default="radar-web:candidate",
                        help="Loaded local image used for os/arch")
    parser.add_argument(
        "--verify-remote-identity",
        default=None,
        help="Path to verify_remote_identity.py (default: alongside this script)",
    )
    args = parser.parse_args()
    evidence = args.evidence

    raw = json.loads((evidence / "remote-manifest-raw.json").read_text())
    inspect = json.loads((evidence / "remote-inspect.json").read_text())
    local = json.loads((evidence / "local-identity.json").read_text())

    man = inspect.get("Manifest") or inspect.get("manifest") or {}
    header_digest = man.get("Digest") or man.get("digest") or ""
    if not header_digest:
        print("missing registry manifest digest in inspect metadata", file=sys.stderr)
        return 1
    (evidence / "registry-manifest-digest.txt").write_text(header_digest + "\n")

    manifests = raw.get("manifests") or []
    platform_args: list[str] = []
    if manifests:
        target = None
        for entry in manifests:
            plat = entry.get("platform") or {}
            if plat.get("os") == "linux" and plat.get("architecture") == "amd64":
                target = entry.get("digest")
                break
        if not target:
            print("missing linux/amd64 in index", file=sys.stderr)
            return 1
        plat_path = evidence / "remote-platform-manifest.json"
        # Caller must have written the platform manifest (GHCR index path).
        if not plat_path.exists():
            print(f"missing {plat_path}", file=sys.stderr)
            return 1
        platform_args = ["--platform-manifest", str(plat_path)]
        cfg_digest = json.loads(plat_path.read_text())["config"]["digest"]
    else:
        cfg_digest = (raw.get("config") or {}).get("digest")
    if not cfg_digest:
        print("missing remote config digest", file=sys.stderr)
        return 1
    (evidence / "remote-config-digest.txt").write_text(cfg_digest + "\n")

    cfg_path = evidence / "remote-image-config.json"
    os_arch = subprocess.check_output(
        ["docker", "inspect", "--format", "{{.Os}} {{.Architecture}}", args.image],
        text=True,
    ).strip().split()
    if len(os_arch) != 2:
        print("cannot read image os/arch", file=sys.stderr)
        return 1
    json.dump({"os": os_arch[0], "architecture": os_arch[1]}, cfg_path.open("w"), indent=2)

    helper = args.verify_remote_identity or str(
        Path(__file__).resolve().parent / "verify_remote_identity.py"
    )
    rc = subprocess.call([
        sys.executable, helper,
        "--raw-manifest", str(evidence / "remote-manifest-raw.json"),
        "--image-config", str(cfg_path),
        "--registry-manifest-digest", header_digest,
        "--accepted-manifest-digest", local["manifest_digest"],
        "--accepted-config-digest", local["config_digest"],
        "--accepted-image-id", str(evidence / "local-identity.json"),
        *platform_args,
        "--out", str(evidence / "remote-identity.json"),
    ])
    return rc


if __name__ == "__main__":
    sys.exit(main())

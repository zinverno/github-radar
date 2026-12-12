#!/usr/bin/env python3
"""Validate registry manifest digest, platform, and remote config identity.

OCI/Docker rules enforced:
- Manifest digest comes from registry manifest metadata (Docker-Content-Digest
  and/or sha256 of the exact manifest bytes). Never from config.digest.
- OS/arch come from the image config blob or the index platform descriptor.
- Remote config digest must exactly match the accepted config digest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def norm(value: str) -> str:
    value = (value or "").strip().lower()
    return value.split(":", 1)[1] if value.startswith("sha256:") else value


def require_sha256(value: str, label: str) -> str:
    candidate = (value or "").strip()
    if not candidate:
        raise SystemExit(f"missing_{label}_digest")
    if not candidate.startswith("sha256:"):
        candidate = f"sha256:{norm(candidate)}"
    if not SHA256_RE.match(candidate):
        raise SystemExit(f"invalid_{label}_digest {value!r}")
    return candidate


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def load_raw_manifest(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    try:
        return json.loads(data), data
    except json.JSONDecodeError as exc:
        raise SystemExit(f"raw_manifest_malformed {path}: {exc}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-manifest", required=True, type=Path)
    parser.add_argument("--platform-manifest", type=Path)
    parser.add_argument("--image-config", type=Path)
    parser.add_argument("--registry-manifest-digest", required=True,
                        help="Docker-Content-Digest from registry metadata")
    parser.add_argument("--accepted-manifest-digest", required=True,
                        help="Local pre-push manifest digest (informational; "
                             "registry may re-encode manifest bytes)")
    parser.add_argument("--accepted-config-digest", required=True)
    parser.add_argument("--accepted-image-id", type=Path,
                        help="Optional file with docker image ID (load identity)")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    raw, raw_bytes = load_raw_manifest(args.raw_manifest)
    registry_manifest_digest = require_sha256(
        args.registry_manifest_digest, "registry_manifest"
    )
    accepted_manifest = require_sha256(args.accepted_manifest_digest, "accepted_manifest")
    accepted_config = require_sha256(args.accepted_config_digest, "accepted_config")

    computed_manifest_digest = sha256_bytes(raw_bytes)
    if computed_manifest_digest != registry_manifest_digest:
        print(
            f"manifest_digest_mismatch header={registry_manifest_digest} "
            f"computed={computed_manifest_digest}",
            file=sys.stderr,
        )
        return 1

    # Registry may re-encode manifest bytes on push (GHCR). The pullable
    # identity is the registry manifest digest. Local pre-push digest is recorded
    # for audit; config identity is the exact gate.
    manifest_reencoded = norm(registry_manifest_digest) != norm(accepted_manifest)
    if manifest_reencoded:
        print(
            f"manifest_reencoded local={accepted_manifest} "
            f"registry={registry_manifest_digest}",
            file=sys.stderr,
        )

    media_type = raw.get("mediaType") or ""
    manifests = raw.get("manifests")
    platform = None
    platform_manifest_digest = None
    config_digest = None

    if isinstance(manifests, list):
        # OCI image index / Docker manifest list
        if not manifests:
            print("empty_image_index", file=sys.stderr)
            return 1
        selected = None
        for entry in manifests:
            plat = entry.get("platform") or {}
            if plat.get("os") == "linux" and plat.get("architecture") == "amd64":
                selected = entry
                platform = {"os": "linux", "architecture": "amd64"}
                break
        if not selected:
            print("missing linux/amd64 in index", file=sys.stderr)
            return 1
        platform_manifest_digest = require_sha256(
            selected.get("digest"), "platform_manifest"
        )
        if not args.platform_manifest:
            print("platform_manifest_required_for_index", file=sys.stderr)
            return 1
        plat_raw, plat_bytes = load_raw_manifest(args.platform_manifest)
        computed_plat = sha256_bytes(plat_bytes)
        if computed_plat != platform_manifest_digest:
            print(
                f"platform_manifest_digest_mismatch "
                f"expected={platform_manifest_digest} computed={computed_plat}",
                file=sys.stderr,
            )
            return 1
        cfg = (plat_raw.get("config") or {}).get("digest")
        if not cfg:
            print("missing config digest in platform manifest", file=sys.stderr)
            return 1
        config_digest = require_sha256(cfg, "config")
    else:
        # Single image manifest — config.digest is NOT the manifest digest.
        if "config" not in raw:
            print("image_manifest_missing_config", file=sys.stderr)
            return 1
        config_digest = require_sha256(
            (raw.get("config") or {}).get("digest"), "config"
        )
        if config_digest == registry_manifest_digest:
            # Defensive: some broken producers alias them. We still keep them distinct.
            print(
                "warning: config digest equals manifest digest; keeping fields distinct",
                file=sys.stderr,
            )

    # OS/arch from image config when provided; else index/platform manifest descriptor.
    if args.image_config:
        cfg = json.loads(args.image_config.read_text())
        os_name = cfg.get("os")
        arch = cfg.get("architecture")
        if not os_name or not arch:
            print("image_config_missing_os_arch", file=sys.stderr)
            return 1
        platform = {"os": os_name, "architecture": arch, "variant": cfg.get("variant")}
    elif platform is None:
        print(
            "platform_required: provide --image-config (os/arch from image config "
            "blob) or an index platform descriptor",
            file=sys.stderr,
        )
        return 1

    if platform.get("os") != "linux" or platform.get("architecture") != "amd64":
        print(f"unexpected platform {platform}", file=sys.stderr)
        return 1

    # Exact remote config identity
    if norm(config_digest) != norm(accepted_config):
        print(
            f"identity_MISMATCH label=remote-config-identity "
            f"expected={accepted_config} actual={config_digest}",
            file=sys.stderr,
        )
        args.out.write_text(json.dumps({
            "remote_manifest_digest": registry_manifest_digest,
            "remote_config_digest": config_digest,
            "accepted_manifest_digest": accepted_manifest,
            "accepted_config_digest": accepted_config,
            "platform": platform,
            "status": "MISMATCH_CONFIG",
        }, indent=2) + "\n")
        return 1

    if config_digest == registry_manifest_digest and accepted_config != accepted_manifest:
        print(
            "manifest_config_aliasing_error: refusing to treat config as manifest",
            file=sys.stderr,
        )
        return 1

    image_id = None
    if args.accepted_image_id and args.accepted_image_id.exists():
        raw_id = args.accepted_image_id.read_text().strip()
        if raw_id.startswith("{"):
            image_id = require_sha256(
                json.loads(raw_id).get("image_id") or "", "image_id"
            )
        else:
            image_id = require_sha256(raw_id, "image_id")

    report = {
        "remote_manifest_digest": registry_manifest_digest,
        "remote_config_digest": config_digest,
        "accepted_manifest_digest": accepted_manifest,
        "accepted_config_digest": accepted_config,
        "accepted_image_id": image_id,
        "platform_manifest_digest": platform_manifest_digest,
        "platform": platform,
        "media_type": media_type or raw.get("schemaVersion"),
        "manifest_reencoded": manifest_reencoded,
        "pull_reference_digest": registry_manifest_digest,
        "status": "OK",
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print(f"identity_OK label=remote-manifest-identity digest={registry_manifest_digest}")
    print(f"identity_OK label=remote-config-identity digest={config_digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

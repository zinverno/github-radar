#!/usr/bin/env python3
"""Extract image ID, manifest digest, and config digest for a local Docker image."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


def require(value: str | None, label: str) -> str:
    value = (value or "").strip()
    if not value:
        raise SystemExit(f"missing_{label}")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    inspect = json.loads(
        subprocess.check_output(["docker", "inspect", args.image], text=True)
    )[0]
    image_id = require(inspect.get("Id"), "image_id")
    descriptor = inspect.get("Descriptor") or {}
    manifest_digest = (descriptor.get("digest") or "").strip()

    config_digest = None
    saved_manifest_digest = None
    with tempfile.NamedTemporaryFile(suffix=".tar") as tmp:
        subprocess.check_call(
            ["docker", "save", args.image, "-o", tmp.name]
        )
        with tarfile.open(tmp.name) as tf:
            member = tf.extractfile("manifest.json")
            if member is None:
                raise SystemExit("save_missing_manifest.json")
            save_manifest = json.loads(member.read())
            if not save_manifest:
                raise SystemExit("save_empty_manifest")
            config_path = save_manifest[0].get("Config")
            if not config_path:
                raise SystemExit("save_missing_config_path")
            name = Path(config_path).name
            if len(name) != 64:
                raise SystemExit(f"unexpected_config_path {config_path}")
            config_digest = "sha256:" + name

            index_member = tf.extractfile("index.json")
            if index_member is not None:
                index = json.loads(index_member.read())
                manifests = index.get("manifests") or []
                if manifests:
                    saved_manifest_digest = (manifests[0].get("digest") or "").strip()

    if not manifest_digest:
        if saved_manifest_digest:
            manifest_digest = saved_manifest_digest
        else:
            raise SystemExit("missing_manifest_digest")

    report = {
        "image": args.image,
        "image_id": image_id,
        "manifest_digest": manifest_digest,
        "config_digest": config_digest,
        "manifest_digest_source": (
            "docker_inspect_descriptor"
            if descriptor.get("digest")
            else "docker_save_index"
        ),
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if manifest_digest == config_digest:
        print(
            "note: manifest_digest equals config_digest for this image",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())

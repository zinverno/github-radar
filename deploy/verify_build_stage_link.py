#!/usr/bin/env python3
"""Prove the scanned builder produced the shared artifacts inside the runtime image."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

PATHS = ("/app/src", "/app/web/dist")


def fingerprint(image: str) -> str:
    script = (
        "import hashlib,os,sys\n"
        "h=hashlib.sha256()\n"
        "root='/'\n"
        "for rel in sys.argv[1:]:\n"
        "    p=os.path.join(root, rel.lstrip('/'))\n"
        "    if not os.path.exists(p):\n"
        "        h.update(('missing:'+rel).encode())\n"
        "        continue\n"
        "    for dirpath, dirnames, filenames in os.walk(p):\n"
        "        dirnames.sort()\n"
        "        for name in sorted(filenames):\n"
        "            fp=os.path.join(dirpath, name)\n"
        "            if os.path.islink(fp) or not os.path.isfile(fp):\n"
        "                continue\n"
        "            h.update(os.path.relpath(fp, root).encode())\n"
        "            with open(fp,'rb') as fh:\n"
        "                for chunk in iter(lambda: fh.read(1024*1024), b''):\n"
        "                    h.update(chunk)\n"
        "print(h.hexdigest())\n"
    )
    out = subprocess.check_output(
        ["docker", "run", "--rm", image, "python3", "-c", script, *PATHS],
        text=True,
    )
    return out.strip().splitlines()[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--builder", required=True)
    parser.add_argument("--runtime", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    builder_fp = fingerprint(args.builder)
    runtime_fp = fingerprint(args.runtime)
    report = {
        "builder_image": args.builder,
        "runtime_image": args.runtime,
        "paths": list(PATHS),
        "builder_fingerprint": builder_fp,
        "runtime_fingerprint": runtime_fp,
        "status": "OK" if builder_fp == runtime_fp else "MISMATCH",
    }
    with open(args.out, "w") as fh:
        json.dump(report, fh, indent=2)
        fh.write("\n")
    print(json.dumps(report, indent=2))
    if builder_fp != runtime_fp:
        print("build_stage_link_MISMATCH", file=sys.stderr)
        return 1
    print("build_stage_link_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

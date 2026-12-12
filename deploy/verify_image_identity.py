#!/usr/bin/env python3
"""Compare two image identity digests (config/image ID). Fail closed on mismatch."""
from __future__ import annotations

import argparse
import sys


def normalize(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("sha256:"):
        value = value.split(":", 1)[1]
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", required=True, help="Accepted image ID / config digest")
    parser.add_argument("--actual", required=True, help="Loaded or remote identity")
    parser.add_argument("--label", default="image-id")
    args = parser.parse_args()
    expected = normalize(args.expected)
    actual = normalize(args.actual)
    if not expected or not actual:
        print(f"identity_empty label={args.label}", file=sys.stderr)
        return 2
    if expected != actual:
        print(
            f"identity_MISMATCH label={args.label} expected={expected} actual={actual}",
            file=sys.stderr,
        )
        return 1
    print(f"identity_OK label={args.label} digest=sha256:{expected}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

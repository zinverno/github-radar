"""Build only reviewed frontend inputs, without runtime secrets, dotenv or public/ files."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Only these reviewed local bytes may accompany the text bundle.
_BRAND_SHA256 = {
    "geist-cyrillic.woff2": "6894439694946a589d157ece003086960a6a4013d74a813dab7602efdb3d8c09",
    "geist-latin.woff2": "19f9c92546aa300c312235e3125af1b81394d8db9a4bc4a425cd5b641d2d54e1",
    "signal.svg": "a7ef6b118bfdf1d7d72ae621156f9038279e5a6e4ec4a92035112f4f30e0e283",
}


def reviewed_asset(path: Path, dist: Path) -> bool:
    if path.is_symlink():
        return False
    if path.is_dir():
        return True
    if path.suffix in {".html", ".js", ".css"}:
        return "sourceMappingURL=" not in path.read_text()
    match = re.fullmatch(
        r"assets/(geist-latin|geist-cyrillic|signal)-[a-zA-Z0-9_-]+(\.woff2|\.svg)",
        path.relative_to(dist).as_posix(),
    )
    if not match:
        return False
    expected = _BRAND_SHA256.get(match[1] + match[2])
    return expected is not None and hashlib.sha256(path.read_bytes()).hexdigest() == expected


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="radar-build-") as directory:
        staging = Path(directory)
        for name in (
            "package.json",
            "package-lock.json",
            "index.html",
            "vite.config.ts",
            "tsconfig.json",
            "src",
        ):
            source = ROOT / "web" / name
            if source.is_dir():
                shutil.copytree(source, staging / name)
            else:
                shutil.copyfile(source, staging / name)
        env = {
            "PATH": os.environ["PATH"],
            "npm_config_cache": str(staging / ".npm"),
            "npm_config_userconfig": "/dev/null",
            "npm_config_globalconfig": str(staging / "empty-global-npmrc"),
        }
        for command in (
            ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
            ["npm", "run", "build"],
        ):
            subprocess.run(command, cwd=staging, env=env, check=True)
        dist = staging / "dist"
        if not (dist / "index.html").is_file():
            raise RuntimeError("Frontend entrypoint missing")
        for path in dist.rglob("*"):
            if not reviewed_asset(path, dist):
                raise RuntimeError("Unexpected public artifact; review build inputs")
        destination = ROOT / "web" / "dist"
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(dist, destination)
        for path in sorted(destination.rglob("*")):
            if path.is_file():
                print(hashlib.sha256(path.read_bytes()).hexdigest(), path.relative_to(ROOT))


if __name__ == "__main__":
    main()

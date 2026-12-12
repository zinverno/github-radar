"""Run inside the final image: python /checks/docker_runtime.py (no credentials)."""

import ctypes
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

from github_radar.native import native_report


def main() -> None:
    assert os.getuid() == os.getgid() == 10001
    report = native_report()
    assert report["status"] == "VERIFIED"
    assert report["libpq"] == 180007
    assert report["implementation"] == "python"
    for module in ("sqlite3", "_sqlite3", "_curses", "_gdbm", "readline", "pip", "ensurepip"):
        assert importlib.util.find_spec(module) is None, module
    for executable in (
        "node", "npm", "npx", "uv", "gcc", "cc", "make", "mount",
        "2to3", "idle", "pydoc", "python-config", "python3.12-config",
    ):
        assert shutil.which(executable) is None, executable
    assert not Path("/usr/local/include/python3.12").exists()
    for package in ("libsqlite3-0", "libncursesw6", "libreadline8", "libgdbm6", "mount"):
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${db:Status-Status}", package],
            capture_output=True, text=True, check=False,
        )
        assert result.stdout.strip() != "installed", package
    assert not list(Path("/usr").rglob("*sqlite*.so*"))
    assert not list(Path("/app").rglob("node_modules"))
    assert not list(Path("/app").rglob(".env*"))
    for pem in Path("/app").rglob("*.pem"):
        assert pem == Path("/app/.venv/lib/python3.12/site-packages/certifi/cacert.pem")
        assert "PRIVATE KEY" not in pem.read_text()
    assert not list(Path("/app").rglob("*.key"))
    assert not Path("/usr/lib/systemd/systemd-homed").exists()
    assert not list(Path("/usr").rglob("Archive/Tar.pm"))
    # Debian's zlib binary does not contain the vulnerable contrib/minizip API.
    zlib = ctypes.CDLL("libz.so.1")
    assert not hasattr(zlib, "zipOpenNewFileInZip4_64")
    assert not list(Path("/usr").rglob("*minizip*.so*"))
    assert subprocess.run(["dpkg", "--audit"], capture_output=True, check=True).stdout == b""
    print(json.dumps({"runtime_inventory": "PASS", "sqlite_removed": True,
                      "minizip_absent": True, "native_gate": "VERIFIED"}))


if __name__ == "__main__":
    main()

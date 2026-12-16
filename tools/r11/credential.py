"""Private, login-scoped RouterAI credential. Only the operator's process sees plaintext."""

import argparse
import getpass
import os
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

NAME = "radar-r111-routerai"


def location():
    runtime = Path("/run/user") / str(os.getuid())
    info = runtime.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise RuntimeError("private login directory required")
    return runtime / (NAME + ".cred")


def crypt(action, data):
    return subprocess.run(
        ["/usr/bin/systemd-creds", action, "--user", "--name=" + NAME, "-", "-"],
        input=data,
        capture_output=True,
        check=True,
        timeout=15,
        env={"PATH": "/usr/bin:/bin"},
    ).stdout


def install(value):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if not 16 <= len(value) <= 1024 or any(not 33 <= c <= 126 for c in value):
        raise SystemExit("Invalid credential format")
    target = location()
    encrypted = crypt("encrypt", value)
    if crypt("decrypt", encrypted) != value:
        raise SystemExit("Credential validation failed")
    with tempfile.NamedTemporaryFile(dir=target.parent) as tmp:
        tmp.write(encrypted)
        tmp.flush()
        os.fchmod(tmp.fileno(), 0o600)
        os.link(tmp.name, target)


def load_private_key():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    source = location()
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        info = os.fstat(f.fileno())
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise RuntimeError("unsafe credential permissions")
        return crypt("decrypt", f.read(16384)).decode("ascii")


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["install", "forget", "status"])
    args = cli.parse_args()
    if args.action == "forget":
        location().unlink(missing_ok=True)
    elif args.action == "install":
        if location().exists():
            raise SystemExit("Already installed. Use forget before rotating.")
        if not sys.stdin.isatty():
            raise SystemExit("Run in your own interactive terminal")
        install(getpass.getpass("Radar RouterAI key (hidden): ").encode())
    print("Radar credential ready" if location().exists() else "No Radar credential")

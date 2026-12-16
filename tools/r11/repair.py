"""Non-recursive, revision-pinned fallback. Only after checking all README locations."""

import base64
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import httpx
from tools.r11.acquire import Capture, now, save
from tools.r11.documents import CODE, DENY, README, code_summary, matches_blob
from tools.r11.publish import read_projection
from tools.r11.sources import MAX_BLOB, sanitized, verified

DIRS = {
    ".github",
    "docs",
    "doc",
    "i18n",
    "docs/i18n",
    "docs/locales",
    "readme",
    "readmes",
    "locales",
    "translations",
}
CODE_DIRS = {"src", "app", "cmd", "examples", "test", "tests", "lib", "cli", "bin"}


def meaningful(lines):
    block = False
    for _, s in lines:
        if s.strip().startswith(("```", "~~~")):
            block = not block
            continue
        if block or "](README" in s or s.strip().startswith(("**[", "[!", "![", "`")):
            continue
        if re.fullmatch(r"(?i)(?:[\w.-]+/)*readme(?:[.-][\w.-]+)?", s.strip()):
            continue
        s = re.sub(r"<[^>]*>", "", s).strip()
        if re.search(
            r"(?i)coming soon|your project (name|description)|lorem ipsum|"
            r"replace (me|this)|^\s*#|^\s*[<!\[|]|^\s*(?:npm |pip |git )",
            s,
        ):
            continue
        if (
            len(re.findall(r"[^\W\d_]+", s)) >= 3
            or len(re.findall("[一-鿿ぁ-んァ-ン가-힣]", s)) >= 7
        ):
            return True
    return False


def repair(client, i, sha, hints=(), *, other_readmes=None):
    left = 40

    def request(url):
        nonlocal left
        if left <= 0:
            raise ValueError("project-http-limit")
        left -= 1
        return client.request(url)

    root = f"/repositories/{i}"
    identity = request(root)
    if (
        identity.get("id") != i
        or identity.get("visibility") != "public"
        or (identity["private"] or identity["disabled"] or identity["fork"])
    ):
        return dict(status="unavailable")
    entries = []
    directories = {}

    def visit(prefix, oid):
        value = request(f"{root}/git/trees/{oid}")
        if value.get("truncated") or len(value["tree"]) > 20000:
            raise ValueError("directory-limit")
        for entry in value["tree"]:
            path = prefix + entry["path"]
            if entry["type"] == "tree":
                directories[path] = entry["sha"]
            elif entry["type"] == "blob" and entry["mode"] in ("100644", "100755"):
                entries.append({**entry, "path": path})

    def read(v):
        result = request(f"{root}/git/blobs/{v['sha']}")
        raw = base64.b64decode(result["content"])
        if (
            result["encoding"] != "base64"
            or len(raw) != v["size"]
            or result["sha"] != v["sha"]
            or (not matches_blob(raw, v["sha"]))
        ):
            raise ValueError("blob-mismatch")
        return raw

    visit("", sha)
    visited = set()
    errors = []
    tried = 0
    for level in range(3):
        if level:
            for path, oid in list(directories.items()):
                if path.lower() in DIRS and path not in visited:
                    visit(path + "/", oid)
                    visited.add(path)
        matches = [
            v
            for v in entries
            if v["path"].count("/") == level
            and (
                README.fullmatch(Path(v["path"]).name)
                or re.fullmatch(
                    r"(?i)readme[._-][\w.-]+\.(?:md|rst|txt|adoc)", Path(v["path"]).name
                )
            )
        ]
        for v in sorted(
            matches,
            key=lambda v: (
                v["size"] > MAX_BLOB,
                v["path"].lower() != "readme.md",
                len(v["path"]),
                v["size"],
            ),
        ):
            if other_readmes is not None and v["sha"] == other_readmes:
                continue
            if v["size"] > MAX_BLOB or tried >= 12:
                errors.append("large-file" if v["size"] > MAX_BLOB else "alternatives-limit")
                continue
            tried += 1
            raw = read(v)
            try:
                result = verified(raw, v["sha"], v["path"])
            except UnicodeDecodeError:
                from charset_normalizer import from_bytes

                match = from_bytes(raw).best()
                if (
                    not match
                    or match.chaos > 0.1
                    or match.coherence < 0.25
                    or str(match).encode(match.encoding) != raw
                ):
                    errors.append("encoding")
                    continue
                result = dict(
                    status="verified",
                    path=v["path"],
                    blob=v["sha"],
                    encoding=match.encoding,
                    source_hash=hashlib.sha256(raw).hexdigest(),
                    size=len(raw),
                    line_count=len(str(match).splitlines()),
                    lines=sanitized(str(match)),
                )
            from tools.r11.decisions import weak

            if meaningful(result["lines"]) and not weak(result["lines"]):
                return dict(**result, method="pinned-blob", alternates=tried)
    if errors:
        return dict(status="limited", reason=errors[0], alternates=tried)
    if other_readmes is not None:
        return dict(status="no_alternative", alternates=tried)
    if tried:
        return dict(status="insufficient", reason="no_author_purpose", lines=[], alternates=tried)
    for path, oid in list(directories.items()):
        if path.lower() in CODE_DIRS:
            visit(path + "/", oid)
    for folder in sorted(
        {
            str(d)
            for path in hints
            if not DENY.search(path)
            for d in Path(path).parents
            if str(d) != "."
        },
        key=lambda s: (len(s), s),
    )[:6]:
        if folder in directories and folder.lower() not in CODE_DIRS and folder not in visited:
            visit(folder + "/", directories[folder])
    files = []
    total = 0
    inspected = 0
    for v in sorted(
        entries,
        key=lambda v: (
            not v["path"].lower().endswith((".toml", ".json")),
            len(v["path"]),
            v["path"],
        ),
    ):
        path = v["path"]
        if not CODE.search(path) or DENY.search(path) or total + v["size"] > 65536:
            continue
        if inspected == 8:
            break
        total += v["size"]
        inspected += 1
        raw = read(v)
        if b"\0" in raw:
            continue
        try:
            files.append((path, raw.decode()))
        except UnicodeDecodeError:
            continue
    result = code_summary(files)
    if result["status"] == "synthetic":
        evidence = result["evidence"]
        # Repeated component templates say nothing about the containing product.
        if len(set(v for _, _, v in evidence)) == 1 or any(
            not sanitized(v) or sanitized(v)[0][1] != v for _, _, v in evidence
        ):
            result = dict(status="insufficient", reason="template-or-private")
        else:
            result["lines"] = [
                [n, f"{p} L{line} — " + ("Declared purpose: " if " " in v else "Interface: ") + v]
                for n, (p, line, v) in enumerate(evidence, 1)
            ]
            if sum(len(s.encode()) for _, s in result["lines"]) > 6000:
                result = dict(status="limited", reason="code-budget")
    return dict(
        **result, method="bounded-signatures", files=inspected, bytes=total, alternates=tried
    )


def main(original, state):
    data, _ = read_projection(original)
    root = state / "repairs"
    client = Capture(root, 0, 850)
    for r in data["records"]:
        i = r["id"]
        pinned = state / f"pinned/{i}.json"
        if r["status"] == "author":
            if not pinned.exists() or json.loads(pinned.read_bytes())["status"] != "verify_rest":
                continue
        dest = root / f"{i}.json"
        if dest.exists():
            continue
        sha = data["details"][str(i)]["commit"]
        try:
            hints = []
            if r["status"] == "synthetic":
                import sqlite3
                from contextlib import closing

                with closing(
                    sqlite3.connect(
                        (original / "store.db").resolve().as_uri() + "?mode=ro", uri=True
                    )
                ) as db:
                    old = db.execute(
                        "select data from document where id=? and source=? and sha=?",
                        (i, r["source"], sha),
                    ).fetchone()
                    hints = [p for p, _, _ in json.loads(old[0])["evidence"]]
            result = repair(client, i, sha, hints)
        except (ValueError, RuntimeError, httpx.HTTPError, KeyError) as e:
            if str(e) in ("quota reserve", "GitHub 403", "GitHub 429", "read budget exhausted"):
                raise
            client.log(event="retry_later", id=i, reason=type(e).__name__)
            print(i, "retry", type(e).__name__, flush=True)
            continue
        save(dest, dict(**result, id=i, commit=sha, observed=now(), old=r["status"]))
        print(
            i,
            r["status"],
            result["status"],
            result.get("reason"),
            result.get("encoding"),
            flush=True,
        )


if __name__ == "__main__":
    os.umask(0o077)
    main(Path(sys.argv[1]), Path(sys.argv[2]))

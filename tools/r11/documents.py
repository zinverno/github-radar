"""Read repository data as text only. No raw Markdown, code or provider replies in logs."""

import argparse
import hashlib
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import quote

import httpx
from tools.r11.acquire import Capture, digest, now, save

CLEAN = "lines-1"
NOISE = re.compile(
    r"(?i)shields\.io|badge[./]|^\s*(?:[=*_#>-]+\s*$|\[!\[|<img|<svg|<a |<picture|"
    r"<source|<!--|<div|<p |\|?\s*:?-{3,})"
)
SECRET = re.compile(
    r"(?i)(?:api[_ -]?key|password|secret|access[_ -]?token|bearer\s+|private key|"
    r"gh[pousr]_|github_pat_|sk-[\w-]{12}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
    r"[A-Za-z0-9/+_=-]{50})"
)
README = re.compile(
    r"(?i)readme(?:[._-][a-z]{2,3}(?:[-_][a-z]{2,8})?)?(?:\.(?:md|mdx|markdown|mdown|"
    r"mkd|rst|txt|org|adoc|asciidoc|textile|rdoc|wiki))?"
)
DENY = re.compile(
    r"(?i)(?:^|/)(?:vendor|dist|out|build|target|node_modules|generated|coverage|"
    r"\.git|third.party|deps|fixtures|secrets?)(?:/|$)|(?:lock|bundle|min|"
    r"generated)\.|\.env|credential|token|key|password|secret"
)
CODE = re.compile(
    r"(?i)(?:^|/)(?:package\.json|pyproject\.toml|cargo\.toml|go\.mod|(?:main|index|"
    r"lib|cli|app|__main__|mod)\.(?:go|ts|js|rs|py|rb|c|cpp)|(?:test|"
    r"examples?)[\w/.-]*\.(?:py|js|ts|rs|go))$"
)
QUERY = """query($ids:[ID!]!){nodes(ids:$ids){... on Repository{id databaseId visibility isDisabled
defaultBranchRef{target{... on Commit{oid file(path:"README.md"){object{... on Blob{oid
byteSize isBinary text}}}}}}}}
rateLimit{remaining cost}}"""


def clean(text, limit=24000):
    lines = []
    used = set()
    size = 0
    fenced = False
    for i, raw in enumerate(text.splitlines(), 1):
        if raw.strip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced or NOISE.search(raw) or SECRET.search(raw):
            continue
        s = re.sub(r"!\[[^]]*\]\([^)]*\)|<[^>]+>|https?://\S+", " ", raw)
        s = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", s)
        s = " ".join(s.strip(" #*|\t").split())[:440]
        if len(s) < 4 or s.casefold() in used:
            continue
        if re.search(
            "(?i)your project (name|description)|replace (this|me)|todo:|add a description|"
            "lorem ipsum|create.react.app|this is a template repository",
            s,
        ):
            continue
        used.add(s.casefold())
        if size + len(s.encode()) > limit:
            break
        size += len(s.encode()) + 1
        lines.append([i, s])
    return (
        lines
        if any(
            len(re.findall(r"[^\W\d_]+", s)) >= 4
            or len(re.findall("[一-鿿ぁ-んァ-ン가-힣]", s)) >= 7
            for _, s in lines
        )
        else []
    )


def language(lines):
    s = " ".join(v for _, v in lines)[:2400].lower()
    for lang, rx in [
        ("ja", "[ぁ-んァ-ン]"),
        ("ko", "[가-힣]"),
        ("zh", "[一-鿿]"),
        ("ru", "[а-я]"),
        ("ar", "[؀-ۿ]"),
    ]:
        if len(re.findall(rx, s)) >= 6:
            return lang
    for lang, words in [
        ("es", "el los las para una"),
        ("fr", "le les des une pour"),
        ("pt", "uma dos uma com"),
        ("de", "der die das und für"),
        ("en", "the for with and to is of a"),
    ]:
        if len(set(words.split()).intersection(re.findall(r"\w+", s))) >= 2:
            return lang
    return "und"


def matches_blob(raw, oid):
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", oid):
        return False
    algorithm = hashlib.sha256 if len(oid) == 64 else hashlib.sha1
    return algorithm(f"blob {len(raw)}\0".encode() + raw).hexdigest() == oid


def document(text, blob, path):
    raw = text.encode()
    if not matches_blob(raw, blob):
        raise ValueError("blob mismatch")
    lines = clean(text)
    if not lines:
        return None
    return dict(
        status="author",
        path=path,
        blob=blob,
        source_hash=digest(raw),
        language=language(lines),
        lines=lines,
        cleaner=CLEAN,
    )


def code_summary(files):
    evidence = []
    left = 6000
    for path, text in files:
        if (
            DENY.search(path)
            or not CODE.search(path)
            or re.search("(?i)generated (file|by)|do not edit", text[:600])
        ):
            continue
        for i, s in enumerate(text.splitlines(), 1):
            if SECRET.search(s):
                continue
            match = re.search(
                r"""^\s*["']?description["']?\s*[:=]\s*["']([^"'<>]{16,180})["']""", s
            )
            sig = re.match(
                r"\s*(?:(?:export|pub|async)\s+)*(?:def|function|fn|func|"
                r"class)\s+([a-zA-Z_]\w{3,64})",
                s,
            )
            if match or sig:
                v = (match or sig)[1]
                if len(v.encode()) > left:
                    break
                left -= len(v.encode())
                evidence.append([path, i, v])
                if len(evidence) >= 16:
                    break
        if len(evidence) >= 16:
            break
    if len({x[0] for x in evidence}) < 2 or not any(" " in x[2] for x in evidence):
        return dict(status="insufficient", reason="weak-code")
    lines = [[i + 1, v] for i, (_, _, v) in enumerate(evidence)]
    return dict(
        status="synthetic",
        lines=lines,
        evidence=evidence,
        language=language(lines),
        cleaner=CLEAN,
        source_hash=digest(json.dumps(evidence).encode()),
    )


def alternative(client, row, sha):
    # A missing path is not a missing repository. Only a complete tree permits fallback.
    root = f"/repositories/{row['id']}"
    tree = client.request(f"{root}/git/trees/{sha}", params={"recursive": "1"})
    if tree.get("truncated") or len(tree["tree"]) > 20000:
        return dict(status="limited", reason="tree")
    paths = [v for v in tree["tree"] if v["type"] == "blob" and v["mode"] in ("100644", "100755")]
    docs = [
        v
        for v in paths
        if str(Path(v["path"]).parent).lower() in (".", ".github", "docs", "i18n", "docs/i18n")
        and README.fullmatch(Path(v["path"]).name)
    ]

    def read(v):
        r = client.request(f"{root}/git/blobs/{quote(v['sha'], safe='')}")
        import base64

        raw = base64.b64decode(r["content"])
        if (
            r["encoding"] != "base64"
            or r["sha"] != v["sha"]
            or len(raw) != v["size"]
            or not matches_blob(raw, v["sha"])
        ):
            raise ValueError("invalid blob")
        return raw

    for i, v in enumerate(sorted(docs, key=lambda d: (len(d["path"]), d["path"]))):
        if i >= 6 or v["size"] > 524288:
            return dict(status="limited", reason="alternate")
        result = document(read(v).decode(), v["sha"], v["path"])
        if result:
            return result
    size = 0
    attempts = 0
    files = []
    for v in sorted(
        paths, key=lambda v: ("description" not in v["path"], len(v["path"]), v["path"])
    ):
        path = v["path"]
        if not CODE.search(path) or DENY.search(path) or size + v["size"] > 65536:
            continue
        size += v["size"]
        attempts += 1
        if attempts > 8:
            break
        raw = read(v)
        if b"\0" not in raw:
            try:
                files.append((path, raw.decode()))
            except UnicodeDecodeError:
                pass
        if len(files) >= 8:
            break
    return code_summary(files)


def batch(client, rows):
    data = client.request(
        "/graphql", json={"query": QUERY, "variables": {"ids": [r["node"] for r in rows]}}
    )
    if any(x.get("type") != "NOT_FOUND" for x in data.get("errors", [])):
        raise ValueError("partial query")
    out = []
    for row, r in zip(rows, data["data"]["nodes"], strict=True):
        if not r or r["visibility"] != "PUBLIC" or r["isDisabled"]:
            out.append(dict(id=row["id"], status="unavailable"))
            continue
        if r["id"] != row["node"] or r["databaseId"] != row["id"]:
            raise ValueError("wrong repository")
        c = (r["defaultBranchRef"] or {}).get("target")
        if not c:
            out.append(dict(id=row["id"], status="insufficient", reason="empty"))
            continue
        blob = (c["file"] or {}).get("object")
        doc = None
        if blob and blob.get("text") is not None and not blob["isBinary"]:
            try:
                doc = document(blob["text"], blob["oid"], "README.md")
            except ValueError:
                doc = dict(status="invalid", reason="hash")
        out.append(
            dict(id=row["id"], commit=c["oid"], observed=now(), **(doc or {"status": "alternate"}))
        )
    return out


def collect(root, rows, limit, on_unavailable=None):
    root = Path(root)
    client = Capture(root, 0, limit)
    todo = [r for r in rows if not (root / f"{r['id']}.json").exists()]
    for i in range(0, len(todo), 20):
        part = todo[i : i + 20]
        for attempt in range(2):
            try:
                results = batch(client, part)
            except (httpx.NetworkError, httpx.TimeoutException, ValueError):
                if not attempt:
                    time.sleep(3)
                else:
                    client.log(event="retry_later", offset=i)
                continue
            for doc in results:
                if doc["status"] == "unavailable" and on_unavailable:
                    on_unavailable(doc["id"])
                save(root / f"{doc['id']}.json", doc)
            print(now(), i + len(part), len(todo), flush=True)
            break
    return client


def needs_alternative(d):
    return (
        d["status"]
        in (
            "alternate",
            "invalid",
            "forbidden",
            "rate-limit",
            "network",
            "not-found",
        )
        and d.get("attempts", 0) < 3
    )


def alternatives(client, root, rows, left, on_unavailable=None):
    for r in rows:
        path = root / f"{r['id']}.json"
        if not path.exists():
            continue
        d = json.loads(path.read_bytes())
        if left and needs_alternative(d):
            left -= 1
            try:
                result = alternative(client, r, d["commit"])
                save(path, dict(id=d["id"], commit=d["commit"], observed=now(), **result))
            except (httpx.HTTPError, ValueError, RuntimeError) as e:
                if str(e) in ("quota reserve", "read budget exhausted"):
                    raise
                status = {
                    "GitHub 403": "forbidden",
                    "GitHub 429": "rate-limit",
                    "GitHub 404": "not-found",
                    "GitHub 451": "unavailable",
                }.get(str(e), "network" if isinstance(e, httpx.HTTPError) else "invalid")
                if status == "unavailable" and on_unavailable:
                    on_unavailable(d["id"])
                save(path, {**d, "status": status, "attempts": d.get("attempts", 0) + 1})
                client.log(event="alternate_failed", id=d["id"], error=type(e).__name__)
                if isinstance(e, RuntimeError) and str(e) in [
                    "GitHub 403",
                    "GitHub 429",
                ]:
                    raise


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("input", type=Path)
    p.add_argument("--reads", type=int, default=400)
    p.add_argument("--alternates", type=int, default=0)
    a = p.parse_args()
    rows = json.loads(a.input.read_bytes())
    client = collect(a.root, rows, a.reads)
    alternatives(client, a.root, rows, a.alternates)

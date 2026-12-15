"""Private recapture of exact README blobs. Never persist raw GitHub responses."""

import json
import os
import re
import sys
import time
from pathlib import Path

import httpx
from tools.r11.acquire import Capture, digest, now, save
from tools.r11.documents import SECRET, matches_blob
from tools.r11.publish import read_projection

MAX_BLOB = 8 * 1024 * 1024
CONTACT = re.compile(
    r"(?i)https?://[^\s)>]+|(?:mailto:|tel:|discord\.gg/|t\.me/)\S+|(?<!\w)@[\w.-]+"
    r"|(?<!\w)\+\d[\d ()-]{8,}\d|(?:[A-Za-z0-9_-]+\.){2}[a-zA-Z0-9_-]{18,}"
)
SENSITIVE = re.compile(
    r"(?i)BEGIN .*PRIVATE KEY|\b(?:AKIA|ASIA)[A-Z0-9]{16}|"
    r"\b(?:token|passphrase|authorization|cookie|passwd)\s*[:=]|"
    r"\b(?:xox[baprs]-|glpat-|hf_)[\w-]{8,}|\b[\da-f]{32,}\b"
)


def sanitized(text):
    out = []
    private = False
    for n, line in enumerate(text.splitlines(), 1):
        if "-----BEGIN " in line and "PRIVATE KEY" in line:
            private = True
        if private:
            if "-----END " in line and "PRIVATE KEY" in line:
                private = False
            continue
        if not line.strip():
            continue
        if SECRET.search(line) or SENSITIVE.search(line):
            continue
        value = CONTACT.sub(" ", line)
        if value.strip():
            out.append([n, value])
    return out


def verified(raw, blob, path):
    if len(raw) > MAX_BLOB:
        raise ValueError("file limit")
    if not matches_blob(raw, blob):
        raise ValueError("blob mismatch")
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    text = raw.decode(encoding)
    if "\0" in text:
        raise ValueError("binary")
    return dict(
        status="verified",
        path=path,
        blob=blob,
        source_hash=digest(raw),
        size=len(raw),
        line_count=len(text.splitlines()),
        encoding=encoding,
        lines=sanitized(text),
    )


def pinned(client, cases):
    fields = []
    for j, r in enumerate(cases):
        value = json.dumps(r["commit"] + ":" + r["path"])
        fields.append(
            f"r{j}:node(id:{json.dumps(r['node'])})"
            "{... on Repository{id databaseId visibility isDisabled "
            f"isFork object(expression:{value})"
            "{...on Blob{oid byteSize isBinary text}}}}"
        )
    data = client.request("/graphql", json={"query": "query{" + " ".join(fields) + "}"})
    if any(e.get("type") != "NOT_FOUND" for e in data.get("errors", [])):
        raise ValueError("partial graph")
    for j, r in enumerate(cases):
        repo = data["data"][f"r{j}"]
        if repo and (repo["id"] != r["node"] or repo["databaseId"] != r["id"]):
            raise ValueError("invalid identity")
        result = dict(status="unavailable")
        if (
            repo
            and repo["visibility"] == "PUBLIC"
            and not repo["isDisabled"]
            and not repo["isFork"]
        ):
            b = repo["object"]
            result = dict(status="missing_revision")
            if b and b.get("oid") and r["blob"] in (None, b["oid"]):
                try:
                    raw = (b["text"] or "").encode()
                    if b["isBinary"] or len(raw) != b["byteSize"]:
                        raise ValueError("encoded")
                    result = verified(raw, b["oid"], r["path"])
                except ValueError:
                    result = dict(status="verify_rest")
        yield dict(id=r["id"], commit=r["commit"], observed=now(), **result)


def capture(original, state):
    data, manifest = read_projection(original)
    lookup = {r["id"]: r["node"] for r in json.loads((original / "union.json").read_bytes())}
    base = state / "pinned"
    client = Capture(base, 0, 620)
    binding = base / "control.json"
    if binding.exists() and json.loads(binding.read_bytes()) != manifest:
        raise ValueError("different control")
    save(binding, manifest)
    pending = []
    for r in data["records"]:
        i = r["id"]
        d = data["details"][str(i)]
        if r["status"] == "author" and not (base / f"{i}.json").exists():
            pending.append(
                dict(id=i, node=lookup[i], **{k: d[k] for k in ("commit", "path", "blob")})
            )
    for j in range(0, len(pending), 20):
        part = pending[j : j + 20]
        for attempt in range(3):
            try:
                for doc in pinned(client, part):
                    save(base / f"{doc['id']}.json", doc)
                break
            except (httpx.HTTPError, ValueError, KeyError, TypeError, RuntimeError) as error:
                if isinstance(error, RuntimeError) and str(error) not in (
                    "GitHub 502",
                    "GitHub 503",
                    "GitHub 504",
                ):
                    raise
                client.log(event="retry", offset=j, reason=type(error).__name__)
                if attempt == 2:
                    raise RuntimeError("batch requires review") from None
                time.sleep(2**attempt)
        if j % 200 == 0:
            print(now(), j + len(part), len(pending), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    capture(Path(sys.argv[1]), Path(sys.argv[2]))

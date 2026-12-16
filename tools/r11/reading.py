"""Section-aware, extractive README inputs. Offsets always refer to the original blob."""

import json
import os
import re
import sys
from pathlib import Path

from tools.r11.acquire import digest, save
from tools.r11.documents import language
from tools.r11.publish import key

CLEAN = "sections-3"
MODELS = {
    "analysis": (
        "Qwen3-30B-A3B-Instruct-2507",
        "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
    ),
    "embedding": (
        "Qwen3-Embedding-8B",
        "83cdf8c3a34f68862319cb1810ee7b1e2c0a44e0864ae930194ddb76bb7feb8d",
    ),
}
HEAD = re.compile(r"^#{1,6}\s+|^\*{1,3}[^*]+\*{1,3}$|^={1,4}\s+")
FOCUS = re.compile(
    r"(?i)use case|overview|purpose|what is|features?|usage|examples?|integration|"
    r"limitations?|architecture|support|optional|assistant|claude[ -]code|codex|"
    r"назначени|возможност|применени|интеграц|ограничени|"
    r"功能|使用|概要|特性|示例|特徴|制限|지원"
)
NOISE = re.compile(
    r"(?i)shields\.io|badge[./]|^\s*(?:[=*_#>|:-]+$|\[!\[|!\[|<img|<svg|<a |"
    r"<picture|<source|<!--|<div|<p |\|?\s*:?-{3,}|\[.*\]\(#)"
)
CLI = re.compile(r"^(?:\$ )?[\w.-]{2,36} (?:--?[\w-]+|[\w-]+ [\w./-]+)[\w ./=-]{0,135}$")
EMPTY_SECTION = re.compile(r"(?i)(section|chapter|part|appendix)\s+\d+")
REPETITION = re.compile(r"(?i)\b(\w{3,})(?:\s+\1){12,}\b")
PART = re.compile(r"[^\n]{1,640}(?:[.!?。！？]\s+|\s+|$)|[^\n]{1,640}")


def tokenizers(path):
    from tokenizers import Tokenizer

    result = {}
    for op, (name, sha) in MODELS.items():
        data = (path / (name + ".json")).read_bytes()
        if digest(data) != sha:
            raise ValueError("unverified tokenizer")
        tokenizer = Tokenizer.from_str(data.decode())
        result[op] = lambda text, t=tokenizer: len(t.encode(text, add_special_tokens=False).ids)
    return result


def outline(lines):
    block = None
    seen = set()
    sections = []
    candidates = []
    section = 0
    for n, line in lines:
        s = line.strip()
        if s.startswith(("```", "~~~")):
            if block is None:
                block = s[:3]
            elif block == s[:3]:
                block = None
            continue
        if (
            not s
            or NOISE.search(s)
            or EMPTY_SECTION.fullmatch(s)
            or (block and not CLI.fullmatch(s))
        ):
            continue
        if HEAD.search(s):
            sections.append(n)
            section = n
        for match in PART.finditer(s):
            phrase = match[0].strip()
            if REPETITION.search(phrase):
                continue
            if len(phrase) < 3 or phrase in seen or not re.search(r"[^\W\d_]", phrase):
                continue
            seen.add(phrase)
            candidates.append((n, section, phrase, bool(block)))
    return sections, candidates


def select(candidates, count, budget=2100, exclude=()):
    # Sample across the whole file, then sections, then fill in reading order.
    if not candidates:
        return []
    order = {}

    def take(j):
        if 0 <= j < len(candidates):
            order[j] = None

    for j in range(4):
        take(j)
    for j in (len(candidates) // 2, len(candidates) - 1):
        take(j)
    for check, cap in [
        (lambda s, b: b, 2),
        (lambda s, b: s.count("|") >= 2, 3),
        (lambda s, b: FOCUS.search(s), 10),
    ]:
        for j, (_, _, s, b) in enumerate(candidates):
            if check(s, b):
                take(j)
                if HEAD.search(s):
                    take(j + 1)
                cap -= 1
                if not cap:
                    break
    sections = set()
    for j, (_, section, s, _) in enumerate(candidates):
        if section not in sections and not HEAD.search(s):
            sections.add(section)
            take(j)
    selected = []
    used = set(map(tuple, exclude))
    for j in [*order, *(j for j in range(len(candidates)) if j not in order)]:
        n, _, s, _ = candidates[j]
        if (n, s) in used:
            continue
        cost = count(str(n) + " " + s + "\n") + 2
        if cost <= budget:
            selected.append((j, [n, s]))
            budget -= cost
        if budget < 20:
            break
    return [v for j, v in sorted(selected)]


def prepare(raw, count):
    d = {k: v for k, v in raw.items() if k != "lines"}
    d.update(cleaner=CLEAN, lines=[])
    if raw["status"] in ("verified", "synthetic"):
        headings, candidates = outline(raw["lines"])
        lines = select(candidates, count)
        d.update(
            sections=headings,
            available=len(candidates),
            lines=lines,
            partial=len(lines) < len(candidates),
            language=language(lines),
            status="synthetic" if raw["status"] == "synthetic" else "author",
        )
        if not lines:
            d.update(status="unreadable", reason="no_safe_input")
    d["source"] = key([CLEAN, d["status"], d["lines"]])
    return d


def prepare_all(root):
    count = tokenizers(root / "models")["analysis"]
    out = root / "docs"
    out.mkdir(exist_ok=True, mode=0o700)
    for folder in ("pinned", "repairs"):
        for path in sorted((root / folder).glob("[0-9]*.json")):
            dest = out / path.name
            if dest.exists() and dest.stat().st_mtime > max(
                Path(__file__).stat().st_mtime, path.stat().st_mtime
            ):
                continue
            raw = json.loads(path.read_bytes())
            if folder == "pinned" and raw["status"] == "verify_rest":
                continue
            save(dest, prepare(raw, count))


if __name__ == "__main__":
    os.umask(0o077)
    prepare_all(Path(sys.argv[1]))

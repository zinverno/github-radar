"""Cross-check the private preview against the signed selection, registry and HTTP export."""

import argparse
from collections import Counter
from pathlib import Path

import httpx
from tools.r11 import cascade_stage, study
from tools.r11.pricing import Policy
from tools.r11.publish import key, read_projection
from tools.r11.unseen import read
from tools.r12 import permit, prepare, visibility


def check_group(client, rev, group, chosen, rows, exported, stats):
    seen = []
    for offset in range(0, len(chosen) + 20, 20):
        response = client.get("projects", params=dict(rev=rev, group=group, offset=offset))
        response.raise_for_status()
        page = response.json()
        if (
            page["total"] != len(chosen)
            or page["revision"] != rev
            or len(page["items"]) != min(20, max(0, len(chosen) - offset))
        ):
            raise ValueError("inconsistent page")
        seen.extend(x["id"] for x in page["items"])
    if seen != sorted(chosen, key=lambda i: (-rows[i]["stars"], i)):
        raise ValueError("omitted, duplicated or misordered ID")
    counts = Counter(exported[i]["classification"] for i in chosen)
    for name in ("ai", "non-ai", "unknown", "failed", "pending", "disputed", "unavailable"):
        if counts[name] != stats["nonAI" if name == "non-ai" else name]:
            raise ValueError("incorrect denominator")
    if stats["decided"] != counts["ai"] + counts["non-ai"] or sum(counts.values()) != len(seen):
        raise ValueError("incorrect coverage")
    print(group, len(seen), dict(counts), flush=True)


def check(folder, port):
    root, capture = folder / "data", folder / "capture"
    membership, rows = prepare.membership(capture)
    data, _ = read_projection(root / "reranked")
    summary = data["summary"]
    if (
        summary["membership"] != key(membership)
        or not summary["preview"]
        or summary["rules"] != "r12"
    ):
        raise ValueError("different edition")
    permit.open_registration(root, summary["binding"])
    selected = read(capture, "selection")
    revoked = set(read(root, "state/public/revoked"))
    visibility.boundary(read(capture, "a/top"), revoked, selected)
    edition = {r["id"]: r for r in data["records"]}
    if (
        edition.keys() != rows.keys()
        or len(edition) != len(data["records"])
        or revoked & rows.keys()
        or key(cascade_stage.statistics(data["records"])) != key(summary["statistics"])
    ):
        raise ValueError("inconsistent edition")
    for group in ("a", "b"):
        order = sorted((r[group], i) for i, r in edition.items() if r[group])
        if order != list(enumerate(selected[group], 1)):
            raise ValueError("different rank")
    for i, rec in edition.items():
        doc = study.source(root, i)
        detail = data["details"][str(i)]
        if rec["source"] != doc["source"] or any(
            detail.get(k) != doc.get(k) for k in ("commit", "blob", "path")
        ):
            raise ValueError("stale pin")
        if rec["status"] == "author":
            lines = dict(study.full(root, doc))
            if any(
                e["quote"] not in lines.get(e["line"], "") for e in rec.get("basis", {}).values()
            ):
                raise ValueError("evidence outside document")
        if len(rec["similar"]) > 12 or any(j == i or j not in rows for j, _ in rec["similar"]):
            raise ValueError("invalid neighborhood")
    rev = data["version"]
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}/api/v1/catalog/", timeout=60, trust_env=False
    ) as client:
        response = client.get("report", params=dict(rev=rev, export=True))
        response.raise_for_status()
        report = response.json()
        expected = {i: (row["a"], row["b"]) for i, row in edition.items()}
        exported = {row["id"]: row for row in report["members"]}
        ids = client.get("ids").raise_for_status().json()
        if (
            report["revision"] != rev
            or ids["revision"] != rev
            or report["summary"] != summary
            or len(exported) != len(report["members"])
            or len(ids["members"]) != len(expected)
            or {i: (a, b) for i, a, b in ids["members"]} != expected
            or exported.keys() != edition.keys()
            or any(any(row[k] != edition[i][k] for k in row) for i, row in exported.items())
        ):
            raise ValueError("inconsistent export")
        a, b = set(selected["a"]), set(selected["b"])
        for g, chosen in (("a", a), ("b", b), ("both", a & b), ("all", a | b)):
            check_group(client, rev, g, chosen, rows, exported, summary["statistics"][g]["binary"])
    verified = prepare.verify_cache(
        root, Policy(root, revised=True), prepare.Inputs(root, rows), read(root, "current-corpus")
    )
    if verified.get("analysis", 0) != sum(
        bool(x.get("technical")) for x in edition.values()
    ) or verified.get("embedding", 0) != sum(bool(x["vector"]) for x in edition.values()):
        raise ValueError("artifact counts disagree")
    print("verified operations", verified, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--port", type=int, default=18765)
    args = cli.parse_args()
    check(args.folder.resolve(), args.port)

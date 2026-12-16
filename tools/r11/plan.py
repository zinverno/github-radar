"""Bind operation requests and verified tokenizer estimates to an immutable manifest."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import digest, save
from tools.r11.pricing import CONFIG, Policy, quote
from tools.r11.publish import key
from tools.r11.reading import CLEAN, MODELS


def binding():
    return key(
        [
            CONFIG,
            MODELS,
            CLEAN,
            router.request_body("analysis", CONFIG["analysis"], []),
            router.SCHEMA,
            router.Analysis.model_json_schema(),
            router.LIMIT,
        ]
    )


def operations(i, doc, cfg, count):
    result = {}
    if doc["status"] in ("author", "synthetic") and doc["lines"]:
        for op in ("analysis", "embedding"):
            body = router.payload(cfg, doc, op, probing=not i)
            dim = cfg["dimensions"] if op == "embedding" else None
            n, maximum = quote(op, body, count[op], cfg["rates"][op])
            result[op] = dict(job=router.identity(i, op, body, dim, doc), tokens=n, maximum=maximum)
    return result


def read_doc(root, i):
    d = json.loads((root / f"docs/{i}.json").read_bytes())
    if d["id"] != i or key([d["cleaner"], d["status"], d["lines"]]) != d["source"]:
        raise ValueError("unbound source")
    return d


def manifest(root, policy, stage):
    cfg = policy.settings()
    batch = {}
    if stage == "probe":
        batch[0] = operations(0, router.probe_doc(), cfg, policy.count)
    else:
        if stage != "estimate":
            probe = json.loads((root / "probe.json").read_bytes())
            if probe["binding"] != binding() or probe["dimensions"] <= 0:
                raise ValueError("probe required")
            cfg["dimensions"] = probe["dimensions"]
        if stage in ("estimate", "initial"):
            ids = [r["id"] for r in json.loads((root / "control.json").read_bytes())]
        else:
            ids = json.loads((root / (stage + ".json")).read_bytes())["ids"]
        for i in ids:
            doc = read_doc(root, i)
            batch[i] = dict(
                source=doc["source"],
                commit=doc["commit"],
                blob=doc.get("blob"),
                operations=operations(i, doc, cfg, policy.count),
            )
            if stage == "initial" and doc["lines"]:
                from tools.r11 import review
                from tools.r11.unseen import full

                raw = full(root, doc)
                batch[i]["questions"] = {}
                for kind in ("role", "card"):
                    question = review.question(doc, raw, policy.count["analysis"], kind)
                    if question["lines"]:
                        batch[i]["questions"][kind] = review.estimate(i, question, cfg)
    counts = Counter()
    for entry in batch.values():
        counts["reviewMax"] += max(
            (v["maximum"] for v in entry.get("questions", {}).values()), default=0
        )
        for op, job in entry.get("operations", entry).items():
            counts[op] += 1
            counts[op + "Tokens"] += job["tokens"]
            counts[op + "MicroRub"] += job["maximum"]
            counts["microRub"] += job["maximum"]
    files = ["control", "pilot", "heldout"] + ([] if stage == "estimate" else ["labels"])
    files.extend(["fresh", "fresh-labels"])
    return dict(
        stage=stage,
        binding=binding(),
        dimensions=cfg["dimensions"],
        counts=dict(counts),
        documents=batch,
        checksums={k: digest((root / (k + ".json")).read_bytes()) for k in files},
    )


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument(
        "stage", choices=["probe", "pilot", "heldout", "fresh", "challenges", "estimate", "initial"]
    )
    cli.add_argument("--execute")
    args = cli.parse_args()
    policy = Policy(args.root)
    plan = manifest(args.root, policy, args.stage)
    sha = key(plan)
    print(sha, plan["counts"], flush=True)
    save(args.root / (args.stage + "-" + sha + ".json"), plan)
    if args.execute:
        if sha != args.execute or args.stage != "probe":
            raise ValueError("probe manifest required")
        policy.approved = {item["job"] for item in plan["documents"][0].values()}
        try:
            result = router.probe(policy.path, policy.settings())
            save(args.root / "probe.json", dict(**result, binding=binding(), manifest=sha))
            print(result)
        finally:
            print(policy.usage())


if __name__ == "__main__":
    os.umask(0o077)
    main()

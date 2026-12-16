"""Private paid position tests. No repository identifiers, user data or expected roles in input."""

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tools.r11 import router
from tools.r11.acquire import save
from tools.r11.cases import CASES
from tools.r11.plan import binding, operations
from tools.r11.pricing import Policy
from tools.r11.publish import key
from tools.r11.reading import outline, select
from tools.r11.sources import sanitized


def inputs(policy, review):
    config = policy.settings()
    jobs = []
    texts = []
    for index, (text, _) in enumerate(CASES):
        for pos in (0, 6, 18, 70):
            raw = "\n".join(
                [
                    "[Home](#home)",
                    "![badge](https://shields.io)",
                    *(f"Section {j}" for j in range(pos)),
                    text,
                    *(f"Appendix {j}: " + "filler " * 40 for j in range(120)),
                ]
            )
            lines = select(outline(sanitized(raw))[1], policy.count["analysis"], budget=2100)
            if [pos + 3, text] not in lines:
                raise ValueError("lost purpose")
            doc = dict(status="author", cleaner="position-1", lines=lines, review=review)
            texts.append(doc)
            jobs.append(
                dict(case=index, pos=pos, **operations(0, doc, config, policy.count)["analysis"])
            )
    return jobs, texts


def run(root, execute, review=False):
    policy = Policy(root)
    config = policy.settings()
    jobs, texts = inputs(policy, review)
    sha = key([jobs, binding()])
    print(sha, sum(row["maximum"] for row in jobs), flush=True)
    if not execute:
        return
    if execute != sha:
        raise ValueError("incorrect variant plan")
    policy.approved = {item["job"] for item in jobs}

    def send(j):
        try:
            a = router._request(policy.path, config, "pilot", 0, texts[j], "analysis")
        except RuntimeError as err:
            if "invalid" in str(err) or "review previous" in str(err):
                return dict(**jobs[j], role="error")
            raise
        return dict(
            **jobs[j], role=a["role"], claude=a["claude"]["label"], codex=a["codex"]["label"]
        )

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(send, range(len(jobs))))
    save(
        root / ("variations-review.json" if review else "variations.json"),
        dict(manifest=sha, cases=results),
    )
    print(sum(r["role"] == CASES[r["case"]][1] for r in results), len(results))


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--execute")
    cli.add_argument("--review", action="store_true")
    args = cli.parse_args()
    run(args.root, args.execute, args.review)

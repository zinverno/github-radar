"""Regenerate R08 tables from the published capture. No network or DB required."""

import csv
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations
from pathlib import Path
from statistics import correlation, median, quantiles

HERE = Path(__file__).resolve().parent
SITE = "https://vps01.tail708167.ts.net:10000"
BANDS = ["0-99", "100-999", "1000-9999", "10000+"]
MIN_SUPPORT = 5


def catalog():
    with (HERE / "catalog.csv").open(encoding="utf-8", newline="") as src:
        rows = list(csv.DictReader(src))
    assert len({r["github_id"] for r in rows}) == len(rows) == 500
    assert len({r["full_name"].lower() for r in rows}) == 500
    for row in rows:
        for key in ("stars", "forks"):
            row[key] = int(row[key])
        row["topics"] = frozenset(row["topics"].split())
        row["band"] = BANDS[sum(row["stars"] >= n for n in (100, 1000, 10000))]
        row["age_days"] = (
            datetime.fromisoformat(row["captured_at"]) - datetime.fromisoformat(row["created_at"])
        ).days
        assert row["age_days"] >= 0
    return rows


def write(name, columns, rows):
    with (HERE / f"{name}.csv").open("w", encoding="utf-8", newline="") as dest:
        csv.writer(dest, lineterminator="\n").writerows([columns.split(), *rows])


def ranks(xs):
    start = 1
    mids = {}
    for value, count in sorted(Counter(xs).items()):
        mids[value] = start + (count - 1) / 2
        start += count
    return [mids[x] for x in xs]


def rho(xs, ys):
    if min(len(set(xs)), len(set(ys))) < 2:
        return None
    return round(correlation(ranks(xs), ranks(ys)), 6)


def measure(rows, remove=frozenset()):
    members = defaultdict(set)
    pairs = Counter()
    for r in rows:
        tags = sorted(r["topics"] - remove)
        for t in tags:
            members[t].add(r["github_id"])
        pairs.update(combinations(tags, 2))
    degree, reach = [], []
    for r in rows:
        tags = r["topics"] - remove
        others = set().union(*(members[t] for t in tags)) - {r["github_id"]}
        degree.append(len(tags))
        reach.append(len(others))
    freq = Counter({k: len(v) for k, v in members.items()})
    return freq, pairs, degree, reach


def associations(freq, pairs, n):
    for (a, b), both in sorted(pairs.items(), key=lambda e: (-e[1], e[0])):
        na, nb = freq[a], freq[b]
        assert 0 < both <= min(na, nb) <= n
        yield [
            a,
            b,
            n,
            na,
            nb,
            both,
            round(both / (na + nb - both), 6),
            round(n * both / (na * nb), 6),
        ]


def main():
    rows = catalog()
    freq, pairs, degree, reach = measure(rows)
    assert Counter(r["band"] for r in rows) == dict(zip(BANDS, [150, 150, 125, 75], strict=True))
    assert (len(freq), sum(freq.values())) == (2712, 6309)
    assert ranks([9, 1, 1, 4]) == [4, 1.5, 1.5, 3]
    assert rho([1, 1, 3], [2, 2, 1]) == -1 and rho([1, 1], [1, 2]) is None
    assert list(associations({"a": 3, "b": 2}, {("a", "b"): 2}, 6))[0][-2:] == [0.666667, 2.0]
    write(
        "topics",
        "topic n share",
        [[k, v, v / len(rows)] for k, v in sorted(freq.items(), key=lambda x: (-x[1], x[0]))],
    )
    languages = Counter(r["language"] or "(missing)" for r in rows)
    write(
        "languages", "language n share", [[k, v, v / len(rows)] for k, v in languages.most_common()]
    )
    write(
        "connectivity",
        "github_id topics other_repositories",
        [[r["github_id"], d, h] for r, d, h in zip(rows, degree, reach, strict=True)],
    )
    sets = {
        "all": rows,
        "under_10000": [r for r in rows if r["stars"] < 10000],
        "expansion_only": [r for r in rows if r["stage"] != "87"],
        "first_250": [r for r in rows if r["stage"] != "500"],
    }
    for band in BANDS:
        sets["stars_" + band] = [r for r in rows if r["band"] == band]
    # Remove tags present in at least 10% of all 500. Keep every repository.
    common = {t for t, k in freq.items() if k >= 50}
    sets["no_common_tags"] = rows
    for tag in sorted({r["discovered_by"] for r in sets["expansion_only"]}):
        sets["omit_" + tag] = [r for r in rows if r["stage"] == "87" or r["discovered_by"] != tag]
    sensitivity = []
    distribution = []
    entries = []
    for group, items in sets.items():
        f, p, d, h = measure(items, common if group == "no_common_tags" else set())
        xs = [r["stars"] for r in items]
        sensitivity.append(
            [
                group,
                len(items),
                len(f),
                sum(f.values()),
                len(p),
                sum(k >= MIN_SUPPORT for k in p.values()),
                rho(xs, d),
                rho(xs, h),
            ]
        )
        if not group.startswith("omit_"):
            for key, vals in {
                "stars": xs,
                "forks": [r["forks"] for r in items],
                "age_days": [r["age_days"] for r in items],
                "degree": d,
                "reach": h,
            }.items():
                q = quantiles(vals, n=4, method="inclusive")
                distribution.append(
                    [group, key, len(vals), min(vals), q[0], median(vals), q[2], max(vals)]
                )
        if group not in {"all", "under_10000", "expansion_only", "no_common_tags"}:
            continue
        supported = [row for row in associations(f, p, len(items)) if row[5] >= MIN_SUPPORT]
        write("pairs_" + group, "a b N n_a n_b shared jaccard lift", supported)
        if group == "all":
            for a, b, _, _, _, k, _, lift in supported:
                for r in rows:
                    if r["stars"] < 100 and {a, b} <= r["topics"]:
                        entries.append(
                            [
                                a,
                                b,
                                k,
                                lift,
                                r["stars"],
                                r["full_name"],
                                SITE + "/repositories/" + r["full_name"],
                            ]
                        )
    write(
        "sensitivity",
        "sample N topics links pairs pairs_ge5 rho_stars_degree rho_stars_reach",
        sensitivity,
    )
    write("distributions", "sample metric N min q1 median q3 max", distribution)
    write("entry_points", "a b shared lift stars repository radar_url", entries)


if __name__ == "__main__":
    main()

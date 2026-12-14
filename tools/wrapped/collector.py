"""Read the two fixed GitHub windows. No database or credentials here."""

import asyncio
import copy
import re
import time
from collections import OrderedDict, deque
from datetime import UTC, date, datetime

LOGIN = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}")
YEAR = 2026
CUTOFF = "12-12"
VERSION = ("personal-v1.1", YEAR, CUTOFF)
SPLITS = (("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", CUTOFF))
COUNTS = ("commits", "pulls", "issues", "reviews", "restricted", "totalRepos")
WINDOW = """
  startedAt endedAt
  commits: totalCommitContributions
  pulls: totalPullRequestContributions
  reviews: totalPullRequestReviewContributions
  issues: totalIssueContributions
  restricted: restrictedContributionsCount
  totalRepos: totalRepositoriesWithContributedCommits
  contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
"""
REPO = """
fragment PublicRepo on Repository {
  databaseId nameWithOwner visibility primaryLanguage { name }
  repositoryTopics(first:12) { nodes { topic { name } } pageInfo { hasNextPage } }
}
"""
PAIRED = """
query OPERATION($login:String!, $from:DateTime!, $to:DateTime!, $a:DateTime!, $b:DateTime!) {
  rateLimit { cost remaining resetAt }
  user(login:$login) { id login createdAt
    current: contributionsCollection(from:$from,to:$to) { ...Stats PROJECTS }
    previous: contributionsCollection(from:$a,to:$b) { ...Stats }
  }
}
fragment Stats on ContributionsCollection { FIELDS }
"""
CONNECTIONS = """
  issueContributions(first:1) { totalCount }
  pullRequestContributions(first:1) { totalCount }
  pullRequestReviewContributions(first:1) { totalCount }
"""
IDS = """
commitContributionsByRepository(maxRepositories:100) {
  repository { databaseId visibility }
  contributions(first:1) { totalCount }
}
"""
PROJECTS = """
commitContributionsByRepository(maxRepositories:100) {
  repository { ...PublicRepo }
  contributions(first:100) {
    nodes { occurredAt commitCount } pageInfo { hasNextPage }
  }
}
"""
OWNED = """
owned: repositories(first:20,after:$cursor,ownerAffiliations:[OWNER],privacy:PUBLIC,
                    orderBy:{field:UPDATED_AT,direction:DESC}) {
  totalCount nodes { ...PublicRepo } pageInfo { hasNextPage endCursor }
}
"""
QUERIES = {
    "stats": PAIRED.replace("OPERATION", "Calendar")
    .replace("FIELDS", WINDOW)
    .replace("PROJECTS", ""),
    "check": PAIRED.replace("OPERATION", "Check")
    .replace("FIELDS", WINDOW + CONNECTIONS)
    .replace("PROJECTS", IDS),
    "split": PAIRED.replace("OPERATION", "Part")
    .replace("FIELDS", WINDOW)
    .replace("PROJECTS", PROJECTS)
    + REPO,
    "repos": """
query Portfolio($login:String!, $from:DateTime!, $to:DateTime!, $cursor:String) {
  rateLimit { cost remaining resetAt }
  user(login:$login) { id login createdAt
    current: contributionsCollection(from:$from,to:$to) { startedAt endedAt PROJECTS }
    OWNED
  }
}
""".replace("PROJECTS", PROJECTS).replace("OWNED", OWNED)
    + REPO,
    "owned": """
query More($login:String!, $cursor:String!) {
  rateLimit { cost remaining resetAt }
  user(login:$login) { id login createdAt OWNED }
}
""".replace("OWNED", OWNED)
    + REPO,
}


class Unavailable(Exception):
    """Short codes only. No raw GitHub errors are forwarded."""


def paired(login, start="01-01", end=CUTOFF):
    return {
        "login": login,
        "from": f"{YEAR}-{start}T00:00:00Z",
        "to": f"{YEAR}-{end}T23:59:59Z",
        "a": f"{YEAR - 1}-{start}T00:00:00Z",
        "b": f"{YEAR - 1}-{end}T23:59:59Z",
    }


def count(value):
    if type(value) is not int or value < 0:
        raise Unavailable("invalid_count")
    return value


def bounds(w, year, lo="01-01", hi=CUTOFF):
    first, last = f"{year}-{lo}", f"{year}-{hi}"
    if datetime.fromisoformat(w["startedAt"]) != datetime.fromisoformat(first + "T00:00:00Z") or (
        datetime.fromisoformat(w["endedAt"]) != datetime.fromisoformat(last + "T23:59:59Z")
    ):
        raise Unavailable("wrong_window")
    return date.fromisoformat(first), date.fromisoformat(last)


def days(w, year, joined, lo="01-01", hi=CUTOFF):
    first, last = bounds(w, year, lo, hi)
    result = [None] * ((last - first).days + 1)
    cal = w["contributionCalendar"]
    for week in cal["weeks"]:
        for item in week["contributionDays"]:
            i = (date.fromisoformat(item["date"]) - first).days
            if not 0 <= i < len(result) or result[i] is not None:
                raise Unavailable("invalid_date")
            result[i] = count(item["contributionCount"])
    offset = min(max((joined - first).days, 0), len(result))
    if (
        any(result[:offset])
        or None in result[offset:]
        or sum(result[offset:]) != count(cal["totalContributions"])
    ):
        raise Unavailable("calendar_gap")
    return [None] * offset + result[offset:]


def window(w, check, year, joined, issues):
    bounds(w, year)
    _, end = bounds(check, year)
    if joined > end:
        return None
    data = {}
    for key in COUNTS:
        n = w.get(key)
        ok = type(n) is int and n >= 0 and type(check.get(key)) is int and check[key] == n
        if key in ("issues", "pulls", "reviews"):
            field = {"issues": "issue", "pulls": "pullRequest", "reviews": "pullRequestReview"}[key]
            connection = check.get(field + "Contributions") or {}
            ok = ok and type(connection.get("totalCount")) is int and connection["totalCount"] == n
        data[key] = n if ok else None
        if not ok:
            issues.append(f"{year}_{key}")
    try:
        values = days(w, year, joined)
        if values != days(check, year, joined):
            raise Unavailable("calendar_conflict")
        data["days"] = values
    except (Unavailable, KeyError, ValueError, TypeError):
        data["days"] = []
        issues.append(f"{year}_calendar")
    return data


def more(page, limit):
    flag = page["pageInfo"]["hasNextPage"]
    if type(flag) is not bool or not isinstance(page["nodes"], list) or len(page["nodes"]) > limit:
        raise Unavailable("invalid_page")
    return flag


def public_id(row):
    if row["visibility"] != "PUBLIC" or not count(row["databaseId"]):
        raise Unavailable("non_public")
    return row["databaseId"]


def repository(row):
    key = public_id(row)
    name = row["nameWithOwner"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", name) or name.split("/")[1] in (
        ".",
        "..",
    ):
        raise Unavailable("invalid_repo")
    topics = row["repositoryTopics"]
    return dict(
        id=key,
        name=name,
        language=row["primaryLanguage"]["name"] if row["primaryLanguage"] else None,
        moreTags=more(topics, 12),
        tags=[x["topic"]["name"] for x in topics["nodes"]],
        commits=None,
    )


def groups(w):
    result = {}
    for item in w["commitContributionsByRepository"]:
        key = public_id(item["repository"])
        if key in result or len(result) >= 100:
            raise Unavailable("invalid_repos")
        result[key] = item
    return result


def breakdown(w, lo="01-01", hi=CUTOFF):
    first, last = bounds(w, YEAR, lo, hi)
    rows = {}
    for key, item in groups(w).items():
        repo = repository(item["repository"])
        page = item["contributions"]
        clipped = more(page, 100)
        seen = {}
        for node in page["nodes"]:
            day = datetime.fromisoformat(node["occurredAt"]).astimezone(UTC).date()
            if day in seen or not first <= day <= last or not count(node["commitCount"]):
                raise Unavailable("invalid_commit_day")
            seen[day] = node["commitCount"]
        repo["commits"] = None if clipped else sum(seen.values())
        rows[key] = (repo, seen)
    return rows


def reconcile(result, check, annual, parts):
    """Recover long series or a capped grouping only when all days and totals reconcile."""
    verify = result["verification"]
    issues = verify["issues"]
    rows = breakdown(annual)
    compare = groups(check)
    if set(rows) != set(compare):
        raise Unavailable("changed_repositories")
    sums = {}
    merged = dict(rows)
    complete = True
    for (lo, hi), part in zip(SPLITS, parts, strict=True):
        w = part["current"]
        quarter = breakdown(w, lo, hi)
        complete &= len(quarter) == count(w["totalRepos"])
        subtotal = 0
        for key, (repo, values) in quarter.items():
            merged.setdefault(key, (repo, {}))
            if repo["commits"] is None or merged[key][0]["language"] != repo["language"]:
                complete = False
            sums.setdefault(key, {}).update(values)
            subtotal += sum(values.values())
        complete &= subtotal == count(w["commits"])
    current = result["current"]
    complete &= (
        len(sums) == len(merged) == current["totalRepos"]
        and sum(sum(v.values()) for v in sums.values()) == current["commits"]
    )
    for key, (repo, seen) in rows.items():
        days_for_id = sums.get(key, {})
        expected = count(compare[key]["contributions"]["totalCount"])
        complete &= all(days_for_id.get(d) == n for d, n in seen.items())
        complete &= sum(days_for_id.values()) == expected
        if repo["commits"] is not None:
            complete &= repo["commits"] == expected
    if complete:
        for key, (repo, _) in merged.items():
            repo["commits"] = sum(sums[key].values())
        result["projects"] = [row for row, _ in merged.values()]
        verify["recovered"] = verify["truncated"]
    else:
        issues.append("repository_coverage")
    return complete


async def collect(login, send):
    """Two reads of the same interval determine the calendar. Splits audit additivity."""
    args = paired(login)
    user = await send("stats", args)
    if not user:
        raise Unavailable("missing_user")
    identity = user["id"], user["createdAt"]
    if not user["id"] or user["login"].lower() != login:
        raise Unavailable("identity_changed")
    joined = datetime.fromisoformat(user["createdAt"]).astimezone(UTC).date()
    if joined > date.fromisoformat(f"{YEAR}-{CUTOFF}"):
        raise Unavailable("after_cutoff")

    async def read(kind, params):
        row = await send(kind, params)
        if not row or (row["id"], row["createdAt"]) != identity or row["login"].lower() != login:
            raise Unavailable("identity_changed")
        return row

    issues = []
    check = await read("check", args)
    verify = dict(repositories=False, checked=False, issues=issues, truncated=0, recovered=0)
    result = dict(
        login=user["login"],
        createdAt=user["createdAt"],
        synthetic=False,
        problem=None,
        current=window(user["current"], check["current"], YEAR, joined, issues),
        previous=window(user["previous"], check["previous"], YEAR - 1, joined, issues),
        projects=None,
        owned=None,
        ownedTotal=None,
        moreOwned=None,
        verification=verify,
    )
    try:
        data = await read("repos", {k: args[k] for k in ("login", "from", "to")})
        owned = data["owned"]
        total = count(owned["totalCount"])
        own = [repository(r) for r in owned["nodes"]]
        if len({r["id"] for r in own}) != len(own):
            raise Unavailable("invalid_page")
        if more(owned, 20) != (len(own) < total) or len(own) > total:
            raise Unavailable("invalid_page")
        result.update(owned=own, ownedTotal=total, moreOwned=len(own) < total)
        annual = data["current"]
        initial = [row for row, _ in breakdown(annual).values()]
        verify["truncated"] = sum(r["commits"] is None for r in initial)
        result["projects"] = initial
        parts = [await read("split", paired(login, *bounds_)) for bounds_ in SPLITS]
        for label, year in (("current", YEAR), ("previous", YEAR - 1)):
            full = result[label]
            if full is None:
                continue
            split_days = []
            for (lo, hi), part in zip(SPLITS, parts, strict=True):
                split_days.extend(days(part[label], year, joined, lo, hi))
            if split_days != full["days"]:
                issues.append(f"{year}_split_calendar")
            for key in COUNTS[:-1]:
                if sum(count(p[label][key]) for p in parts) != full[key]:
                    issues.append(f"{year}_split_{key}")
        complete = reconcile(result, check["current"], annual, parts)
        verify["repositories"] = complete
        verify["checked"] = (
            complete
            and bool(result["current"]["days"])
            and all(
                result["current"][k] is not None for k in ("commits", "pulls", "issues", "reviews")
            )
            and not any(i.startswith(f"{YEAR}_split_") for i in issues)
        )
        if result["moreOwned"]:
            cursor = owned["pageInfo"]["endCursor"]
            if not cursor or not isinstance(cursor, str):
                raise Unavailable("invalid_cursor")
            second = (await read("owned", dict(login=login, cursor=cursor)))["owned"]
            combined = own + [repository(r) for r in second["nodes"]]
            if (
                count(second["totalCount"]) != total
                or len({r["id"] for r in combined}) != len(combined)
                or len(combined) > total
                or more(second, 20) != (len(combined) < total)
            ):
                raise Unavailable("invalid_page")
            result.update(owned=combined, moreOwned=len(combined) < total)
    except (Unavailable, KeyError, ValueError, TypeError, AttributeError, TimeoutError) as error:
        if isinstance(error, Unavailable) and str(error) in ("identity_changed", "non_public"):
            raise
        result["problem"] = "incomplete"
        issues.append("partial")
    result["fetchedAt"] = datetime.now(UTC).isoformat()
    return result


class Collector:
    """One event loop, one active profile, two waiting and four cached entries."""

    def __init__(self, send):
        self.send = send
        self.cache = OrderedDict()
        self.pending = {}
        self.gate = asyncio.Semaphore(1)
        self.starts = deque()

    async def read(self, username):
        if not isinstance(username, str) or not LOGIN.fullmatch(username):
            raise Unavailable("invalid_login")
        key = (VERSION, username.lower())
        now = time.monotonic()
        while self.starts and self.starts[0] <= now - 60:
            self.starts.popleft()
        if len(self.starts) >= 12:
            raise Unavailable("busy")
        self.starts.append(now)
        if key in self.cache:
            expires, profile = self.cache[key]
            if expires > now:
                self.cache.move_to_end(key)
                return copy.deepcopy(profile)
            del self.cache[key]
        if key not in self.pending:
            if len(self.pending) >= 3:
                raise Unavailable("busy")
            task = asyncio.create_task(self._run(key))
            self.pending[key] = task
            task.add_done_callback(lambda future: self.pending.pop(key, None))
        return copy.deepcopy(await asyncio.shield(self.pending[key]))

    async def _run(self, key):
        calls = 0

        async def send(name, params):
            nonlocal calls
            if calls >= 8 or params["login"] != key[1] or name not in QUERIES:
                raise Unavailable("budget_stop")
            calls += 1
            return await self.send(name, params)

        async with asyncio.timeout(45), self.gate:
            data = await collect(key[1], send)
        if not data["problem"]:
            self.cache[key] = (time.monotonic() + 900, data)
            if len(self.cache) > 4:
                self.cache.popitem(last=False)
        return data

"""One private registration. R11.9 is evidence for the method, never a payment permit."""

import hashlib
from pathlib import Path

from tools.r11 import cascade, flash_run, negative, registry, risk, router, study
from tools.r11.acquire import now
from tools.r11.pricing import PRO, REVISED, Policy
from tools.r11.publish import key
from tools.r11.unseen import read
from tools.r12 import budget, expand, prepare


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def binding(root):
    folder = Path(__file__).parent
    quote = read(root, "quote")
    membership, rows = prepare.membership(root.parent / "capture")
    plan = read(root, "current-corpus")
    old = root.parent.parent / "r119/data"
    gate = read(old, "quality-r119")
    history = read(root, "origin")
    if (
        history["pointer"]["version"] != expand.BASE
        or history["review"] != key(read(root, "state/private-review"))
        or history["gate"] != key(gate)
        or history["binding"] != gate["binding"]
        or not gate["passed"]
        or not all(gate["checks"].values())
        or gate["decision"] != cascade.VERSION
        or quote["membership"] != key(membership)
        or quote["plan"] != key(plan)
        or set(plan) != set(map(str, rows))
        or expand.identity(read(root, "replacement/union")) != rows
        or read(root, "rank/top") != read(root.parent / "capture", "a/top")
        or rows.keys() & set(read(root, "state/public/revoked"))
        or negative.maximum() != budget.REVIEW
    ):
        raise ValueError("unverified expansion lineage")
    return dict(
        base=expand.BASE,
        history=sha(root / "origin.json"),
        legacy={
            name: sha(old / (name + ".json"))
            for name in ("current-corpus", "r115-labels", "r116-labels")
        },
        masks={
            name: sha(root / (name + ".json"))
            for name in ("outcomes", "r115-notes", "state/dense", "state/private-review")
        },
        semantic=sha(root / "r119-semantic.json"),
        local=sha(root / "local-index.json"),
        pacing=sha(root / "r118-freeze.json"),
        quote=key(quote),
        gate=key(gate),
        membership=key(membership),
        plan=key(plan),
        algorithm=cascade.VERSION,
        prices=REVISED,
        pro=PRO,
        operation=negative.VERSION,
        dimensions=flash_run.DIM,
        risk=risk.THRESHOLD,
        quota=budget.QUOTA,
        blockSize=budget.BLOCK,
        code={
            x.name: sha(x)
            for x in folder.glob("*.py")
            if x.stem
            in (
                "permit",
                "origin",
                "prepare",
                "budget",
                "documents",
                "execute",
                "signals",
                "expand",
                "visibility",
                "checkpoints",
            )
        },
        previousCode={
            x.name: sha(x)
            for x in folder.parent.joinpath("r11").glob("*.py")
            if not x.name.startswith("test_")
        },
        documents={s: sha(root / f"flash-docs/{s}.json") for s in plan},
    )


def register(root):
    permit = root / "r12-registration.json"
    if permit.exists():
        raise ValueError("registration already exists")
    policy = Policy(root, revised=True)
    policy.refresh()
    Policy(root, pro=True).refresh()
    record = binding(root)
    plan = read(root, "current-corpus")
    estimate = read(root, "quote")["estimate"]
    if budget.estimate(plan, sorted(map(int, plan)), policy.path) != estimate:
        raise ValueError("stale quote")
    if cascade.binding(root.parent.parent / "r119/data") != read(root, "origin")["binding"]:
        raise ValueError("changed reference algorithm")
    record["at"] = now()
    expand.write_once(permit, record)
    print("R12 registration", key(record), flush=True)


def open_registration(root, registration):
    record = read(root, "r12-registration")
    if (
        not registration
        or key(record) != registration
        or record != dict(binding(root), at=record["at"])
    ):
        raise ValueError("wrong or altered R12 permit")
    return record


def check_block(root, record, plan, ids, op):
    if op not in ("embedding", "analysis") or len(set(ids)) != len(ids) or not ids:
        raise ValueError("bad operation")
    if (
        record != read(root, "r12-registration")
        or record["prices"] != REVISED
        or record["dimensions"] != flash_run.DIM
    ):
        raise ValueError("unregistered or changed operation")
    if key(plan) != record["plan"]:
        raise ValueError("changed manifest")
    quote = read(root, "quote")
    if key(quote) != record["quote"]:
        raise ValueError("changed queue")
    q = quote["estimate"]
    if op == "analysis":
        if ids not in q["blocks"]:
            raise ValueError("not a registered analysis block")
    elif not set(ids) <= set(q["vectors"]):
        raise ValueError("not a registered vector")
    if set(map(int, ids)) & set(read(root, "state/public/revoked")):
        raise ValueError("withdrawn")
    for s in ids:
        if sha(root / f"flash-docs/{s}.json") != record["documents"][s]:
            raise ValueError("document changed")
        doc = study.source(root, int(s))
        study.full(root, doc)
    return {plan[s]["jobs"][op]["job"]: (int(s), plan[s]["jobs"][op]["maximum"]) for s in ids}


class Jobs(Policy):
    def __init__(self, root, record, plan, ids, op):
        super().__init__(root, revised=True)
        self.stage = "vectors" if op == "embedding" else "initial"
        self.operation = op
        self.limits = check_block(root, record, plan, ids, op)
        self.root = root
        self.approved = set(self.limits)

    def authorize(self, path, job, op, body, phase, config):
        if (
            job not in self.limits
            or op != self.operation
            or phase != ("vectors" if op == "embedding" else "initial")
        ):
            raise ValueError("foreign operation")
        i, maximum = self.limits[job]
        d = study.source(self.root, i)
        if registry.job_key(i, d, op, config) != job or body != router.payload(config, d, op):
            raise ValueError("foreign request")
        value = super().authorize(path, job, op, body, phase, config)
        if value != maximum:
            raise ValueError("changed price")
        return value


class Reviews(Policy):
    def __init__(self, root, record, ids, rows, specs):
        super().__init__(root, pro=True)
        self.stage = "initial"
        self.root = root
        self.reg = key(record)
        self.specs = {int(s): key(v) for s, v in specs.items()}
        quote = read(root, "quote")
        if (
            record != read(root, "r12-registration")
            or key(quote) != record["quote"]
            or ids not in quote["estimate"]["blocks"]
            or len(specs) > len(ids) * record["quota"] // record["blockSize"]
            or set(ids) != rows.keys()
            or record["pro"] != PRO
            or record["operation"] != negative.VERSION
        ):
            raise ValueError("unregistered review block")
        if (
            cascade.eligible(
                root,
                self,
                dict(blocks=dict(initial=[ids]), quota=record["quota"], binding=self.reg),
                "initial",
                0,
                rows,
            )
            != specs
        ):
            raise ValueError("foreign review job")

    def authorize_review(self, i, spec):
        if (
            self.stage != "initial"
            or self.cfg != PRO
            or self.specs.get(i) != key(spec)
            or i in read(self.root, "state/public/revoked")
            or key(read(self.root, "r12-registration")) != self.reg
        ):
            raise ValueError("unregistered compact request")
        body = negative.body(spec["packet"])
        n = self.count["analysis"](negative.dump(body)) + 256
        if n != spec["tokens"] or spec["maximum"] != negative.maximum(n):
            raise ValueError("invalid review tariff")
        with self.lock:
            self.refresh()
        return body

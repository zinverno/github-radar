"""Private assertion-level review. A verified pointer alone never grants approval."""

from tools.r11.publish import key

VERSION = "field-review-1"
OPTIONAL = ("tasks", "technology", "directions", "interactions")


def inventory(entry):
    a = entry["value"]
    result = {}
    if not a:
        return result

    def add(field, claim, *evidence):
        result[field] = dict(
            claim=claim, evidence=[e for e in evidence if e], source=entry["fullText"]
        )

    p, b = a["purpose"], a["roleEvidence"]
    refs = entry.get("references", {"purpose": [p], "basis": [b]})
    add("purpose", p, *refs["purpose"])
    for k in ("ru", "en", "product"):
        add(k, a[k], *refs["purpose"])
    for k in ("role", "rationale", "aiFeature"):
        if k != "aiFeature" or a[k]:
            add(k, a[k], *refs["purpose"], *refs["basis"])
    for k in OPTIONAL:
        for j, c in enumerate(a[k]):
            add(
                f"{k}.{j}",
                c.get("label") or [c["left"], c["right"]],
                dict(line=c["line"], quote=c["quote"]),
            )
    for k, relations in entry["claims"].items():
        if not relations:
            add(k + ".absent", "absent")
        for label, e in relations.items():
            add(k + "." + label, label, *entry.get("toolReferences", {}).get(k, {}).get(label, [e]))
    return result


def evidence(entry):
    return dict(
        version=VERSION,
        decision=key(entry),
        fields={f: key(c) for f, c in inventory(entry).items()},
    )


def checked(entry, record):
    if (
        record.get("digest") != key({k: v for k, v in record.items() if k != "digest"})
        or record.get("proof") != evidence(entry)
        or not record.get("reviewer")
        or not record.get("at")
        or set(record["fields"]) != set(inventory(entry))
    ):
        raise ValueError("unbound claim audit")
    for result in record["fields"].values():
        if (
            result["verdict"] not in ("supported", "rejected", "uncertain")
            or not result["reason"].strip()
        ):
            raise ValueError("incomplete audit")
    return {f for f, v in record["fields"].items() if v["verdict"] == "supported"}


def mandatory(fields):
    return {f for f in fields if f.split(".")[0] not in OPTIONAL}


def filter_card(entry, record):
    """Preserve rejected material privately. No unreviewed optional field is projected."""
    a = entry["value"].copy()
    accepted = checked(entry, record) if record else set()
    required = mandatory(inventory(entry))
    valid = (
        required <= accepted
        and entry["audit"]["resolved"]
        and all(a[k] for k in ("purpose", "product", "ru", "en"))
    )
    removed = []
    for field in OPTIONAL:
        keep = []
        for j, claim in enumerate(a[field]):
            name = f"{field}.{j}"
            if name in accepted and (
                field != "interactions"
                or {claim["left"], claim["right"]} <= {c["label"] for c in a["tasks"]}
            ):
                keep.append(claim)
            else:
                removed.append(name)
        a[field] = keep
    return a, valid, removed

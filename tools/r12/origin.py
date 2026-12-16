"""Reproduce the admitted R11.9 decisions and preserve original field masks."""

from tools.r11 import cascade_stage, preview_review
from tools.r11.publish import key, read_projection
from tools.r11.unseen import read
from tools.r12.expand import BASE, write_once


def reproduce(source, prior, root):
    data, pointer = read_projection(source / "reranked")
    if data["version"] != BASE:
        raise ValueError("unexpected catalog")
    with cascade_stage.receipts_at_enrollment(source, prior) as archive:
        gate, entries, decisions = cascade_stage.verified(archive)
    if (
        not gate["passed"]
        or not all(gate["checks"].values())
        or key(gate) != data["summary"]["binaryProof"]
    ):
        raise ValueError("R11.9 has no verifiable binary admission")
    rejected = cascade_stage.objections(read(source, "r119-labels")["cases"], decisions, gate)
    if sorted(entries[i]["seal"] for i in rejected) != read(source, "r119-preview-veto")["seals"]:
        raise ValueError("changed historical veto")
    corrections = {i for i, d in decisions.items() if d["final"] == "ai"}
    preview_review.withhold(entries, {entries[i]["seal"] for i in rejected | corrections})
    reference = dict(
        pointer=pointer,
        gate=key(gate),
        binding=gate["binding"],
        rejected=sorted(rejected),
        entries=entries,
        decisions=decisions,
        review=key(read(source, "state/private-review")),
    )
    write_once(root / "origin.json", reference)
    print(
        "verified prior projection",
        len(entries),
        len(decisions),
        len(rejected),
        key(reference),
        flush=True,
    )

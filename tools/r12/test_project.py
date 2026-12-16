"""Lineage checks for the local edition, independent of provider credentials."""

import unittest

from tools.r11 import claims, study
from tools.r11.publish import key
from tools.r12.project import carry_veto, rebind


def sample(line, rejected):
    purpose = dict(line=line, quote="Search notes with a local model")
    value = dict(
        purpose=purpose,
        roleEvidence=purpose,
        ru="Поиск",
        en="Search",
        product="editor",
        role="other",
        rationale="notes",
        aiFeature="",
        tasks=[],
        directions=[],
        technology=[],
        interactions=[],
    )
    entry = dict(fullText=key(line), value=value, claims={})
    masks = claims.visibility(entry, {}, rejected)
    return dict(
        entry=entry,
        job="same",
        proof="payment",
        visibility=masks,
        unresolved=rejected,
        checks={},
        seal=key(["payment", masks, entry]),
    )


class ProjectionTests(unittest.TestCase):
    def test_moving_a_claim_does_not_clear_a_veto_or_confirm_new_text(self):
        previous = sample(1, dict(purpose="insufficient", role="disputed", ru="unclear"))
        current = sample(2, {})
        carry_veto(previous, None, current)
        allowed = study.reviewed(current, None)
        self.assertIn("en", allowed)
        self.assertFalse({"purpose", "role", "rationale", "ru"} & allowed)
        self.assertFalse(current["visibility"]["checked"])
        current["entry"]["value"]["en"] = "Something else"
        with self.assertRaises(ValueError):
            study.reviewed(current, None)

    def test_rebinding_same_payment_cannot_unmask_an_earlier_rationale(self):
        before = sample(1, dict(rationale="disputed"))
        after = sample(4, {})
        after["entry"]["value"]["rationale"] = "Earlier revision"
        carry_veto(before, None, after)
        self.assertNotIn("rationale", study.reviewed(after, None))

    def test_prior_pro_correction_only_replaces_role(self):
        previous = sample(1, dict(role="replaced", ru="unclear"))
        current = sample(1, {})
        carry_veto(previous, None, current, correction=True)
        allowed = study.reviewed(current, None)
        self.assertIn("role", allowed)
        self.assertNotIn("ru", allowed)

    def test_rebind_only_unique_matching_section_and_keep_original(self):
        quote = "Search notes with a local model"
        receipt = dict(verdict="AI", relation="feature", owner="project", refs=[1], span=quote)
        original = dict(
            source="pro",
            review=dict(result=receipt),
            request=dict(packet=[[1, 2, "# Features", quote]]),
        )
        new = [[3, "# Features"], [4, quote]]
        self.assertEqual(rebind(original, new)["request"]["packet"][0][1], 4)
        self.assertEqual(original["request"]["packet"][0][1], 2)
        self.assertIsNone(rebind(original, [[3, "# Roadmap"], [4, quote]]))
        self.assertIsNone(rebind(original, new + [[5, quote]]))
        self.assertIsNone(rebind(original, [[3, "# Features"], [4, "Search notes"]]))

    def test_incomplete_or_duplicate_tail_is_rejected(self):
        import httpx
        from tools.r12.verify import check_group

        expected = list(range(1, 23))
        rows = {i: dict(stars=100, classification="unknown") for i in expected}
        stats = dict(
            ai=0, nonAI=0, unknown=22, pending=0, disputed=0, failed=0, unavailable=0, decided=0
        )

        def reply(request):
            start = int(request.url.params["offset"])
            data = [dict(id=i) for i in actual[start : start + 20]]
            return httpx.Response(200, json=dict(revision="test", items=data, total=22))

        with httpx.Client(
            base_url="https://test.invalid/", transport=httpx.MockTransport(reply)
        ) as c:
            actual = expected
            check_group(c, "test", "b", expected, rows, rows, stats)
            for actual in (expected[:-1], expected[:-1] + [1], expected + [23]):
                with self.assertRaises(ValueError):
                    check_group(c, "test", "b", expected, rows, rows, stats)

# R04.3.3 — Publication Gate Final Correction

**Date:** 2026-12-12
**Base:** `9ea2ac8` (runtime/deployment architecture unchanged)

## security_gate.py
- Auto-accept only `NOT AFFECTED` / `NOT APPLICABLE` / `VENDOR BACKPORT`.
- `AFFECTED UNFIXED` and `UNKNOWN` rejected.
- Matching is **CVE + package + installed version** (exact). New CVE or version bump fails.
- Blanket `linux-libc-dev` / `tar` package rules removed; 582 CVE-bound builder records + 26 gosu records.
- npm `tar` is **not** blanket-safe: bundled 7.5.22 HIGH set closed by integrity-pinned **8.0.2** in builder (`CVE-2026-140239` etc. no longer present).
- Missing/malformed scans fail closed.

## publish-runtime-image.yml
- Remote identity uses `deploy/verify_remote_identity.py` (`import os` bug removed).
- Requires `sha256:` 64-hex manifest + config digests; verifies `linux/amd64` platform.
- `remote-identity.json` (+ manifests) uploaded as `publication-evidence`.
- Scanned builder linked to runtime via `verify_build_stage_link.py` (same Dockerfile/SHA, `/app/src` + `/app/web/dist` fingerprint).

## Evidence
- `security_gate_OK` runtime 0 / builder 582 / postgres 26
- `build_stage_link_OK` fingerprint `a3f8dd0f…`
- `NEGATIVE_TESTS_OK` N1–N5 including new CVE, version change, UNFIXED, malformed, tar
- `SMOKE_OK` + `native VERIFIED`

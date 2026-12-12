# R04.3.2 — Delivery Safety Fix

**Date:** 2026-12-12  
**Branch:** `feat/r04-local-runtime`  
**Base reviewed:** `bca02f3` (application runtime and deployment architecture unchanged)

## 1. Publication workflow

| Defect | Fix |
| --- | --- |
| HIGH only printed | `deploy/security_gate.py` rejects unresolved **HIGH and CRITICAL** |
| Scanned Ubuntu base only | Builds and scans **actual `build` stage** (`radar-builder:candidate`) |
| No evidence bind | `docs/release/R04_2_EVIDENCE/accepted-security-dispositions.json` — package rules (linux-libc-dev, npm tar) + gosu CVE matrix + libc vendor entries |
| Checksum path | Producer writes `evidence/radar-web-image.tar` + basename SHA-256; consumer `cd evidence && sha256sum -c` |
| Image ID | `verify_image_identity.py` compares loaded ID to accepted ID **before push** |
| Remote verify | After push: registry **manifest digest** + **remote config digest** vs accepted image ID (not local `docker inspect`) |
| Scope | `github.ref == refs/heads/main` **and** `GITHUB_SHA == expected_sha == HEAD` ancestor of `origin/main` |
| SBOM/provenance | CycloneDX + buildx provenance attached to the same verified artifact |
| Negative tests | `deploy/publication-negative-tests.sh` (rejected findings, corrupted archive, identity mismatch) — also in hosted CI |

## 2. Smoke isolation

| Defect | Fix |
| --- | --- |
| Deleted `deploy/compose/tls-prod` | TLS generated in `mktemp -d`; `R04_TLS_DIR` isolated; **tls-prod untouched** |
| Shared project / volumes | Unique `-p r04-smoke-$$` project and disposable volume |
| Teardown of `docker-compose.yml` | Removed; cleanup only this project |
| Occupied endpoint | Fails if `127.0.0.1:$PORT` is listening |
| Printed-only checks | Asserts HTTP codes, memory/CPU limits, `127.0.0.1` bind, empty DB port bindings |
| Persistence | Fixture `repositories.github_id=990001` verified after restart **and** in `pg_restore` DB |
| SCRAM | Owner and public DSNs use `channel_binding=require` |

## 3. Local execution evidence

```
security_gate_OK runtime 0 unresolved
security_gate_OK builder 604 accepted (linux-libc-dev 582 + tar 22)
security_gate_OK postgres 26 accepted (gosu stdlib)
NEGATIVE_TESTS_OK (N1 N1b N1c N2 N3 N3b N4 N5)
SMOKE_OK project=r04-smoke-1831960
  fixture_insert=1 fixture_persisted_after_restart=1 fixture_in_restore=1
  spa=200 repos=200 ai=404 ws=404 post=405
  web_memory=536870912 db_memory=1073741824 bind=127.0.0.1:18082
```

## 4. Decisions (unchanged architecture)

| Gate | Decision |
| --- | --- |
| Merge / manual GHCR | Pending green hosted CI on final SHA |
| Public Beta / VPS | **NO-GO** |

No merge, GHCR dispatch, or VPS changes.

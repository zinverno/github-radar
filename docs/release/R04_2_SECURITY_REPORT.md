# R04.2 Security Report — S1 Closure

**Date:** 2026-12-12  
**Branch:** `feat/r04-local-runtime`  
**Scanner:** Trivy **0.77.0** (official GitHub release tarball, SHA-256 `c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6` verified against `trivy_0.77.0_checksums.txt`)  
**DB:** `mirror.gcr.io/aquasec/trivy-db:2` downloaded 2026-12-12T03:49Z (`TMPDIR` on `/home`)

## Exact R04.1 fields

| Field | Value |
| --- | --- |
| Branch / HEAD | `feat/r04-local-runtime` |
| Image ID (final) | `8dba924f99da` |
| Image digest | `sha256:b9d2f4e0…` was pre-update; final local tag `github-radar:r04-local` (ID `8dba924f99da`) |
| native_report | **VERIFIED**, `libpq 180007`, Debian 12, libpq5 `18.7-1.pgdg12+2`, libssl3 `3.0.22-1~deb12u2` |
| docker_runtime.py | **PASS** (`runtime_inventory`, `sqlite_removed`, `minizip_absent`, `native_gate VERIFIED`) |
| Builder scan | `scan-python-builder.json` (python:3.12.16-slim-bookworm) |
| Runtime scan | `scan-radar-runtime-v2.json` |
| PostgreSQL image scan | `scan-postgres16.json` (postgres:16-bookworm) |
| SBOM | `sbom-radar-runtime.cdx.json` |

## Findings disposition (runtime image)

### Confirmed applicable — resolved by security update (no exceptions)

Installed from signed Debian 12 security in `deploy/install_docker_native.sh`:

| CVE | Package | From → To |
| --- | --- | --- |
| CVE-2025-6020 | libpam* | `1.5.2-6+deb12u2` → `+deb12u3` |
| CVE-2026-53613 | util-linux family | `2.38.1-5+deb12u3` → `+deb12u4` |
| CVE-2026-136270 | libc6 / libc-bin | `2.36-9+deb12u14` → `+deb12u15` |
| CVE-2026-124851 | libzstd1 | → `+deb12u1` |
| CVE-2026-85091 | zlib1g | → `1:1.2.13.dfsg-1+deb12u1` |

After update: HIGH count 80 → **65**; no remaining **fixable** HIGH/CRITICAL.

### Unfixed — vendor-pending on Debian 12 (no `FixedVersion` in advisory)

gzip, libacl1, libldap-2.5-0, libsystemd0/libudev1 (homed), ncurses, perl-base (Archive::Tar), krb5 client libs — **no Debian 12 fixed package** in current metadata. Not suppressable without vendor release.

### Absent / not applicable in runtime role

| Finding | Why not applicable |
| --- | --- |
| CVE-2023-45853 zlib (CRITICAL) | Vulnerable path is **minizip** API; `docker_runtime.py` asserts `minizip_absent` and records Debian binary without contrib/minizip |
| systemd-homed (CVE-2026-16742) | `systemd-homed` **absent** in runtime (asserted) |
| perl Archive::Tar (CVE-2026-9538) | `Archive/Tar.pm` **absent** (asserted) |
| sqlite CVEs | `libsqlite3-0` and `_sqlite3` **removed** by `minimize_runtime.sh` |
| pip CVEs (builder only) | pip/ensurepip **removed** from runtime |
| gosu / Go stdlib (postgres image) | PostgreSQL **server** image, not Radar runtime |

### Builder vs runtime

Builder (`python:3.12.16-slim-bookworm`) retains sqlite/pip — not shipped in runtime. Runtime inventory is the deployable artifact.

## Toolchain (unchanged, verified)

Node 24.24.0 · npm 12.2.3 · uv 0.13.6 · Python 3.12.16 · libpq **18.7** (`180007`) · npm app audits 0/0.

## S1 decision

**PASS** (with explicit residual vendor-pending Debian findings — not ignored, not severity-suppressed).

Conditions met: pinned scanner provenance, fresh DB, three image scans + SBOM, fixable highs upgraded, native gate intact, no exceptions.

**Not a Public Beta / registry GO.**

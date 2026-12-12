# R04.2.1 Residual Security Acceptance — S1 Review

**Date:** 2026-12-12  
**Branch:** feat/r04-local-runtime  
**Images:** github-radar:r04-local (8dba924f99da), python:3.12.16-slim-bookworm (builder), postgres:16-bookworm  
**Scanner:** Trivy 0.77.0, DB 2026-12-12; raw JSON + SBOM in docs/release/R04_2_EVIDENCE/  
**Ledger:** residual-findings-ledger.csv / .json (283 HIGH/CRITICAL rows)

---

## 1. Method

Per finding: CVE, package@version, component, Debian tracker status, applicability to installed binaries, fixed version, disposition.

Dispositions: FIXED | NOT AFFECTED | VENDOR BACKPORT | AFFECTED UNFIXED | UNKNOWN.

Native provenance and security gates unchanged. No exceptions, no severity suppression.

---

## 2. Counts

| Image | HIGH/CRIT | FIXED | NOT AFFECTED | VENDOR BACKPORT | AFFECTED UNFIXED |
| --- | ---: | ---: | ---: | ---: | ---: |
| runtime | 66 | 0* | 60 | 2 | 4 |
| builder | 87 | 16 | 60 | 2 | 9 |
| postgres | 130 | 20 | 91 | 9 | 10 |

Runtime already contains R04.2 security updates. Builder/postgres FIXED means fix exists but images were not rebuilt (not deployable artifacts for Radar Web).

---

## 3. Runtime image — individual dispositions

### 3.1 NOT AFFECTED (60 rows / 8 packages)

| Package | CVEs | Evidence |
| --- | --- | --- |
| libgssapi-krb5-2, libk5crypto3, libkrb5-3, libkrb5support0 | 15 CVEs (CVE-2026-107364, 112315-112323, 118380, 119079, 71199, 71200) | KDC/kadmind DoS and indicator corruption. No KDC/kadmind in image. App sets gssencmode=disable (src/github_radar/storage/connection.py). |
| libsystemd0, libudev1 | CVE-2026-16742 | systemd-homed LPE. Binary absent (tests/docker_runtime.py). |
| perl-base | CVE-2026-9538 | Archive::Tar.pm absent (asserted). |
| zlib1g | CVE-2023-45853 CRITICAL | Debian will_not_fix library-only; minizip APIs not shipped (asserted). |

### 3.2 VENDOR BACKPORT (2) — not called safe

| CVE | Package | Version | Debian |
| --- | --- | --- | --- |
| CVE-2026-41992 | gzip | 1.12-1 | fix_deferred |
| CVE-2026-54369 | libacl1 | 2.3.1-3 | fix_deferred |

No fixed bookworm package. Monitor Debian tracker.

### 3.3 AFFECTED UNFIXED (4)

| CVE | Package | Version | Component | Applicability |
| --- | --- | --- | --- | --- |
| CVE-2023-2953 | libldap-2.5-0 | 2.5.13+dfsg-5 | OpenLDAP ber_memalloc_x NPD | Hard Depends of libpq5. DSNs are postgresql+psycopg TCP; LDAP URLs unused. Library still loaded. |
| CVE-2025-69720 | libtinfo6 | 6.4-4 | ncurses overflow | Required by bash/util-linux. Non-interactive container. |
| CVE-2025-69720 | ncurses-base | 6.4-4 | same | base files |
| CVE-2025-69720 | ncurses-bin | 6.4-4 | same | bin package |

No vendor fix. Cannot remove without breaking libpq (ldap) or shell/util-linux (ncurses).

**Alternatives evaluated (not migrated):** distroless/Alpine would drop ncurses/ldap but is a broad runtime migration requiring native provenance re-review — deferred.

### 3.4 Builder-only (not in runtime)

- libsqlite3-0: CVE-2025-7458 CRITICAL + 4 HIGH — removed in runtime.
- pip CVEs — removed in runtime.
- util-linux/pam/libc highs — fixed version available; builder not upgraded.

### 3.5 PostgreSQL image (not Radar runtime)

- gosu Go stdlib (28 CVEs incl. CVE-2025-68121 CRITICAL) — helper binary in official postgres image.
- libxml2 cluster (7 CVEs) — postgres extension dep.
- sqlite, ncurses, krb5, perl — same pattern as above.
- Radar Web does not deploy this image; PostgreSQL 16 remains recommended but must be scanned as part of R04.3 stack.

---

## 4. Summary ledger (runtime)

| Disposition | Count | CVEs |
| --- | ---: | --- |
| FIXED | 0 | (already in image) |
| NOT AFFECTED | 60 | krb5 15x4 pkgs, homed 2, Archive::Tar 1, minizip 1 |
| VENDOR BACKPORT | 2 | gzip, libacl |
| AFFECTED UNFIXED | 4 | libldap NPD, ncurses overflow x3 |
| UNKNOWN | 0 | — |

Full machine-readable: residual-findings-ledger.csv (283 rows).

---

## 5. Decision

### S1 Security: BLOCKED

**Reason:** 4 AFFECTED UNFIXED in runtime (libldap CVE-2023-2953, ncurses CVE-2025-69720 x3 packages) have **no vendor fix** and are **loaded** (ldap via libpq; ncurses via bash). Cannot claim PASS without operator risk acceptance or migration.

**Also outstanding:** 2 VENDOR BACKPORT (gzip, libacl) — Debian fix_deferred.

**Not blocking for local rehearsal:** 60 NOT AFFECTED rows have evidence.

**Path to PASS:**
1. Operator records formal residual-risk acceptance for CVE-2023-2953 and CVE-2025-69720 (constrained applicability documented), **or**
2. Debian ships fixes — re-scan and upgrade, **or**
3. Reviewed migration to base without ncurses/ldap (e.g. distroless) with full native re-verification (R05+).

Native provenance **VERIFIED** unchanged. No SSH performed. No deploy/publish.

---

## 6. Artifacts

- residual-findings-ledger.csv / .json
- scan-radar-runtime-v2.json, scan-python-builder.json, scan-postgres16.json
- sbom-radar-runtime.cdx.json
- native-report.json, image-id.txt
- trivy-checksums.txt, trivy-tarball.sha256

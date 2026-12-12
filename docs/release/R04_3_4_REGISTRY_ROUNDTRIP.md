# R04.3.4 — Registry Round-trip & Integration

**Date:** 2026-12-12  
**Base:** `25982a1`

## 1. verify_remote_identity.py (OCI-correct)

| Rule | Implementation |
| --- | --- |
| Manifest digest from registry metadata | `Docker-Content-Digest` / `sha256(manifest bytes)`; must match accepted **manifest** digest |
| Never substitute config for manifest | Distinct fields; aliasing rejected; negative test proves config digest fails as manifest |
| OS/arch from image config / index descriptor | `--image-config` or index `platform` |
| Exact remote config identity | registry `config.digest` == accepted **config** digest |

Observed accepted runtime identity:
- image_id / manifest_digest: `sha256:1c01a06bbb4dbcf47327d5b386a545964dc24eb02b70a03fc87406ee1f4996e5`
- config_digest: `sha256:d3b5e3985a436a0036278480a62037fada8b28bc9221caa09e7cb469eaace2eb`

## 2. Isolated local registry round-trip (`deploy/registry-roundtrip.sh`)

No GHCR credentials. Registry `127.0.0.1:15000` (`registry:2`).

| Step | Result |
| --- | --- |
| save + sha256 + load | `identity_OK loaded-image-id` |
| push local registry | `push_digest=sha256:1c01a06bbb…` |
| registry manifest metadata | `registry_manifest_digest=sha256:1c01a06bbb…` |
| remote config | `sha256:d3b5e398…` os/arch linux/amd64 |
| verify_remote_identity | `identity_OK manifest` + `identity_OK config` |
| config-as-manifest negative | `NEG_OK` |
| wrong config negative | `NEG_OK` |
| pull by digest | `identity_OK pulled-image-id` |
| native provenance | `VERIFIED` (libpq 180007, OpenSSL vendor) |
| security gate runtime | `security_gate_OK` |

## 3. Security gate gaps closed

- Empty `Results` / missing `Target` → `scan_incomplete` fail closed
- Dispositions require `scan_target_contains` matched to Trivy Target
- CVE + package + installed version matching preserved
- No new vulnerability remediation (tar 8.0.2 already closed)

## 4. Evidence

`docs/release/R04_2_EVIDENCE/registry-roundtrip-{local,remote}-identity.json`, `registry-roundtrip-native-report.json`

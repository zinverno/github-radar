# R02 Dependency Change Inventory

Baseline: origin/main 435cee9 (clean main).
Method: minimal supported updates; no audit fix --force; no overrides; no exceptions.

| Package | From | To | Scope | Rationale |
| --- | --- | --- | --- | --- |
| react-router-dom / react-router | 7.18.4 | 7.18.7 | production | GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj; fixed >=7.18.5 |
| typescript-eslint | 8.71.1 | 8.75.0 | dev | minimatch ^11 chain; keep eslint 9 |
| minimatch (ts-estree) | 10.2.6 | 11.0.12 | dev | GHSA-g3hv-75wg-m249 + GHSA-c859-jr93-m5j4 (need >=11.0.8) |
| cross-spawn | 7.0.6 | 7.1.2 | dev | GHSA-ghv9 / GHSA-m6qr / GHSA-w3gc; fixed >=7.1.1 |
| ws | 8.22.0 | 8.23.2 | dev | GHSA-37g9-w4hg-h9qr; fixed >=8.23.0 |
| npm toolchain | 11.11.0 | 12.2.3 | build | bundled undici 6.29.0 high → 6.29.1 clean |
| Node (CI) | 24.14.1 / 22 | 24.24.0 | build | OpenSSL 3.5.10 vs 3.5.5 |

Unchanged: uv.lock, Python pins (uv audit clean), eslint 9 major, Docker remediation (out of scope).

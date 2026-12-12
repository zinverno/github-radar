#!/usr/bin/env bash
# Executable negative tests for publication gates (no registry write).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
GATE=deploy/security_gate.py
IDENT=deploy/verify_image_identity.py
DISPOSITIONS=docs/release/R04_2_EVIDENCE/accepted-security-dispositions.json
TMP="$(mktemp -d /tmp/r04-pub-neg-XXXXXX)"
trap 'rm -rf "$TMP"' EXIT
fail=0

echo "== N1. rejected findings (runtime HIGH must fail) =="
python3 - <<'PY' > "$TMP/scan-runtime-high.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"CVE-TEST-0001","PkgName":"libtest","InstalledVersion":"1.0"}]}]}))
PY
if python3 "$GATE" --scan "$TMP/scan-runtime-high.json" --dispositions "$DISPOSITIONS" --role runtime; then
  echo "N1_FAIL gate accepted HIGH"; fail=1
else
  echo "N1_OK"
fi

echo "== N1b. builder HIGH without disposition must fail =="
python3 - <<'PY' > "$TMP/scan-builder-high.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"CRITICAL","VulnerabilityID":"CVE-TEST-0002","PkgName":"unknown-pkg","InstalledVersion":"1.0"}]}]}))
PY
if python3 "$GATE" --scan "$TMP/scan-builder-high.json" --dispositions "$DISPOSITIONS" --role builder; then
  echo "N1b_FAIL"; fail=1
else
  echo "N1b_OK"
fi

echo "== N1c. reviewed builder package rule passes =="
python3 - <<'PY' > "$TMP/scan-builder-ok.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"CVE-TEST-0003","PkgName":"linux-libc-dev","InstalledVersion":"6.8.0"}]}]}))
PY
if python3 "$GATE" --scan "$TMP/scan-builder-ok.json" --dispositions "$DISPOSITIONS" --role builder; then
  echo "N1c_OK"
else
  echo "N1c_FAIL reviewed rule rejected"; fail=1
fi

echo "== N2. corrupted archive checksum must fail =="
mkdir -p "$TMP/evidence"
echo "not-a-tar" > "$TMP/evidence/radar-web-image.tar"
(cd "$TMP/evidence" && sha256sum radar-web-image.tar > radar-web-image.tar.sha256)
# corrupt after checksum
echo "corrupted" >> "$TMP/evidence/radar-web-image.tar"
if (cd "$TMP/evidence" && sha256sum -c radar-web-image.tar.sha256 >/dev/null 2>&1); then
  echo "N2_FAIL corrupted archive accepted"; fail=1
else
  echo "N2_OK"
fi

echo "== N3. identity mismatch must fail =="
if python3 "$IDENT" --expected sha256:aaaa --actual sha256:bbbb --label loaded-image; then
  echo "N3_FAIL mismatch accepted"; fail=1
else
  echo "N3_OK"
fi

echo "== N3b. identity match passes =="
if python3 "$IDENT" --expected sha256:cccc --actual cccc --label loaded-image; then
  echo "N3b_OK"
else
  echo "N3b_FAIL"; fail=1
fi

echo "== N4. postgres gosu CVE without disposition must fail =="
python3 - <<'PY' > "$TMP/scan-pg-unknown.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"CRITICAL","VulnerabilityID":"CVE-TEST-9999","PkgName":"stdlib","InstalledVersion":"v1.24.6"}]}]}))
PY
if python3 "$GATE" --scan "$TMP/scan-pg-unknown.json" --dispositions "$DISPOSITIONS" --role postgres; then
  echo "N4_FAIL"; fail=1
else
  echo "N4_OK"
fi

echo "== N5. postgres reviewed gosu CVE passes =="
python3 - <<'PY' > "$TMP/scan-pg-ok.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"CRITICAL","VulnerabilityID":"CVE-2025-68121","PkgName":"stdlib","InstalledVersion":"v1.24.6"}]}]}))
PY
if python3 "$GATE" --scan "$TMP/scan-pg-ok.json" --dispositions "$DISPOSITIONS" --role postgres; then
  echo "N5_OK"
else
  echo "N5_FAIL reviewed pg disposition rejected"; fail=1
fi

if [ "$fail" -ne 0 ]; then
  echo "NEGATIVE_TESTS_FAIL"
  exit 1
fi
echo "NEGATIVE_TESTS_OK"

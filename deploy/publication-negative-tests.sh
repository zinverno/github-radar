#!/usr/bin/env bash
# Executable negative tests for publication gates (no registry write).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
GATE=deploy/security_gate.py
IDENT=deploy/verify_image_identity.py
IDENT2=deploy/verify_remote_identity.py
DISPOSITIONS=docs/release/R04_2_EVIDENCE/accepted-security-dispositions.json
TMP="$(mktemp -d /tmp/r04-pub-neg-XXXXXX)"
trap 'rm -rf "$TMP"' EXIT
fail=0

check_fail() {
  local name="$1"; shift
  if "$@"; then
    echo "${name}_FAIL gate accepted"; fail=1
  else
    echo "${name}_OK"
  fi
}

check_pass() {
  local name="$1"; shift
  if "$@"; then
    echo "${name}_OK"
  else
    echo "${name}_FAIL gate rejected"; fail=1
  fi
}

echo "== N1. runtime HIGH must fail =="
python3 - <<'PY' > "$TMP/scan-runtime-high.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"CVE-TEST-0001","PkgName":"libtest","InstalledVersion":"1.0"}]}]}))
PY
check_fail N1 python3 "$GATE" --scan "$TMP/scan-runtime-high.json" --dispositions "$DISPOSITIONS" --role runtime

echo "== N1b. builder finding without record must fail =="
python3 - <<'PY' > "$TMP/scan-builder-unknown.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"CRITICAL","VulnerabilityID":"CVE-TEST-0002","PkgName":"unknown-pkg","InstalledVersion":"1.0"}]}]}))
PY
check_fail N1b python3 "$GATE" --scan "$TMP/scan-builder-unknown.json" --dispositions "$DISPOSITIONS" --role builder

echo "== N1c. new CVE on known package must fail (no blanket rule) =="
python3 - <<'PY' > "$TMP/scan-builder-new-cve.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"CVE-TEST-0003","PkgName":"linux-libc-dev","InstalledVersion":"6.8.0-155.155"}]}]}))
PY
check_fail N1c python3 "$GATE" --scan "$TMP/scan-builder-new-cve.json" --dispositions "$DISPOSITIONS" --role builder

echo "== N1d. changed installed version must fail =="
python3 - <<'PY' > "$TMP/scan-builder-new-ver.json"
import json
# reuse a real reviewed CVE id from dispositions but wrong version
import pathlib
doc=json.loads(pathlib.Path("docs/release/R04_2_EVIDENCE/accepted-security-dispositions.json").read_text())
entry=doc["roles"]["builder"]["findings"][0]
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":entry.get("severity","HIGH"),"VulnerabilityID":entry["cve"],"PkgName":entry["package"],"InstalledVersion":"9.9.9-changed"}]}]}))
PY
check_fail N1d python3 "$GATE" --scan "$TMP/scan-builder-new-ver.json" --dispositions "$DISPOSITIONS" --role builder

echo "== N1e. AFFECTED UNFIXED disposition must fail =="
python3 - <<'PY' > "$TMP/dispositions-unfixed.json"
import json
doc={
  "policy": {"runtime": "reject_all_high_critical"},
  "roles": {"builder": {"findings": [{
    "cve": "CVE-TEST-UNFIXED", "package": "libx", "installed": "1.0",
    "disposition": "AFFECTED UNFIXED", "basis": "vendor pending",
    "affected_artifact": "builder:Dockerfile.ubuntu#build"
  }]}},
}
print(json.dumps(doc))
PY
python3 - <<'PY' > "$TMP/scan-unfixed.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"CVE-TEST-UNFIXED","PkgName":"libx","InstalledVersion":"1.0"}]}]}))
PY
check_fail N1e python3 "$GATE" --scan "$TMP/scan-unfixed.json" --dispositions "$TMP/dispositions-unfixed.json" --role builder

echo "== N1f. npm tar blanket-safety must fail without CVE record =="
python3 - <<'PY' > "$TMP/scan-tar.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"CVE-2026-140239","PkgName":"tar","InstalledVersion":"7.5.22"}]}]}))
PY
check_fail N1f python3 "$GATE" --scan "$TMP/scan-tar.json" --dispositions "$DISPOSITIONS" --role builder

echo "== N1g. malformed/missing scan must fail =="
echo 'not-json' > "$TMP/broken.json"
check_fail N1g python3 "$GATE" --scan "$TMP/broken.json" --dispositions "$DISPOSITIONS" --role builder
echo '{"foo":1}' > "$TMP/no-results.json"
check_fail N1gb python3 "$GATE" --scan "$TMP/no-results.json" --dispositions "$DISPOSITIONS" --role builder

echo "== N1h. reviewed exact finding passes =="
python3 - <<'PY' > "$TMP/scan-exact.json"
import json, pathlib
doc=json.loads(pathlib.Path("docs/release/R04_2_EVIDENCE/accepted-security-dispositions.json").read_text())
e=doc["roles"]["builder"]["findings"][0]
print(json.dumps({"Results":[{"Target":e.get("scan_target_contains") or e.get("affected_artifact") or "x","Vulnerabilities":[{"Severity":e.get("severity","HIGH"),"VulnerabilityID":e["cve"],"PkgName":e["package"],"InstalledVersion":e["installed"]}]}]}))
PY
check_pass N1h python3 "$GATE" --scan "$TMP/scan-exact.json" --dispositions "$DISPOSITIONS" --role builder


echo "== N1i. empty Results must fail =="
python3 -c 'import json; print(json.dumps({"Results": []}))' > "$TMP/scan-empty.json"
check_fail N1i python3 "$GATE" --scan "$TMP/scan-empty.json" --dispositions "$DISPOSITIONS" --role builder

echo "== N1j. result without Target must fail =="
python3 -c 'import json; print(json.dumps({"Results":[{"Vulnerabilities":[]}]}))' > "$TMP/scan-notarget.json"
check_fail N1j python3 "$GATE" --scan "$TMP/scan-notarget.json" --dispositions "$DISPOSITIONS" --role builder

echo "== N1k. disposition against wrong scan target must fail =="
python3 -c 'import json; print(json.dumps({"policy":{},"roles":{"builder":{"findings":[{"cve":"CVE-TEST-TARGET","package":"liby","installed":"1.0","disposition":"NOT AFFECTED","basis":"other artifact only","affected_artifact":"builder:other#build","scan_target_contains":"totally-other-image"}]}}}))' > "$TMP/dispositions-wrong-target.json"
python3 -c 'import json; print(json.dumps({"Results":[{"Target":"radar-builder:x (ubuntu 24.04)","Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"CVE-TEST-TARGET","PkgName":"liby","InstalledVersion":"1.0"}]}]}))' > "$TMP/scan-wrong-target.json"
check_fail N1k python3 "$GATE" --scan "$TMP/scan-wrong-target.json" --dispositions "$TMP/dispositions-wrong-target.json" --role builder

echo "== N2. corrupted archive checksum must fail =="
mkdir -p "$TMP/evidence"
echo "not-a-tar" > "$TMP/evidence/radar-web-image.tar"
(cd "$TMP/evidence" && sha256sum radar-web-image.tar > radar-web-image.tar.sha256)
echo "corrupted" >> "$TMP/evidence/radar-web-image.tar"
if (cd "$TMP/evidence" && sha256sum -c radar-web-image.tar.sha256 >/dev/null 2>&1); then
  echo "N2_FAIL corrupted archive accepted"; fail=1
else
  echo "N2_OK"
fi

echo "== N3. identity mismatch must fail =="
check_fail N3 python3 "$IDENT" --expected sha256:aaaa --actual sha256:bbbb --label loaded-image
check_pass N3b python3 "$IDENT" --expected sha256:cccc --actual cccc --label loaded-image

echo "== N4. postgres unknown CVE must fail =="
python3 - <<'PY' > "$TMP/scan-pg-unknown.json"
import json
print(json.dumps({"Results":[{"Vulnerabilities":[{"Severity":"CRITICAL","VulnerabilityID":"CVE-TEST-9999","PkgName":"stdlib","InstalledVersion":"v1.24.6"}]}]}))
PY
check_fail N4 python3 "$GATE" --scan "$TMP/scan-pg-unknown.json" --dispositions "$DISPOSITIONS" --role postgres

echo "== N5. postgres reviewed exact CVE+version passes =="
python3 - <<'PY' > "$TMP/scan-pg-ok.json"
import json, pathlib
doc=json.loads(pathlib.Path("docs/release/R04_2_EVIDENCE/accepted-security-dispositions.json").read_text())
e=doc["roles"]["postgres"]["findings"][0]
print(json.dumps({"Results":[{"Target":e.get("scan_target_contains") or e.get("affected_artifact") or "x","Vulnerabilities":[{"Severity":e.get("severity","CRITICAL"),"VulnerabilityID":e["cve"],"PkgName":e["package"],"InstalledVersion":e["installed"]}]}]}))
PY
check_pass N5 python3 "$GATE" --scan "$TMP/scan-pg-ok.json" --dispositions "$DISPOSITIONS" --role postgres


echo "== N6. re-encoded manifest with wrong config must fail =="
python3 - <<'PY' > "$TMP/raw-manifest.json"
import json
print(json.dumps({
  "schemaVersion": 2,
  "mediaType": "application/vnd.oci.image.manifest.v1+json",
  "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc", "size": 1},
  "layers": []
}))
PY
python3 - <<'PY' > "$TMP/image-config.json"
import json
print(json.dumps({"os": "linux", "architecture": "amd64"}))
PY
MANIFEST_DIGEST="sha256:$(python3 -c 'import hashlib,pathlib; print(hashlib.sha256(pathlib.Path("'"$TMP"'/raw-manifest.json").read_bytes()).hexdigest())')"
if python3 "$IDENT2" --raw-manifest "$TMP/raw-manifest.json" --image-config "$TMP/image-config.json" \
  --registry-manifest-digest "$MANIFEST_DIGEST" \
  --accepted-manifest-digest "sha256:$(python3 -c 'print("11"*32)')" \
  --accepted-config-digest "sha256:$(python3 -c 'print("22"*32)')" \
  --out "$TMP/ri.json"; then
  echo "N6_FAIL wrong config accepted with reencoded manifest"; fail=1
else
  echo "N6_OK"
fi

if [ "$fail" -ne 0 ]; then
  echo "NEGATIVE_TESTS_FAIL"
  exit 1
fi
echo "NEGATIVE_TESTS_OK"

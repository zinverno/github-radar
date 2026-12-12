#!/usr/bin/env bash
# Isolated local Docker Registry round-trip for the accepted runtime artifact.
# No GHCR credentials. No public registry publication.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

IMAGE_IN="${R04_RT_IMAGE:-github-radar:r04-ubuntu}"
PORT="${R04_RT_PORT:-15000}"
REGISTRY="127.0.0.1:${PORT}"
REPO="${REGISTRY}/radar-web-rt"
TAG="rt-$$"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/r04-rt-XXXXXX")"
REG_NAME="r04-rt-registry-$$"

cleanup() {
  docker rm -f "$REG_NAME" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

fail() { echo "ROUNDTRIP_FAIL $*" >&2; exit 1; }

echo "== 0. isolation =="
if ss -lnt | awk '{print $4}' | grep -Eq "(^|:)${PORT}\$"; then
  fail "registry port ${PORT} busy"
fi
echo "REGISTRY=${REGISTRY} IMAGE_IN=${IMAGE_IN} WORK=${WORK}"

echo "== 1. extract accepted identity =="
python3 deploy/extract_image_identity.py --image "$IMAGE_IN" --out "$WORK/local-identity.json"
IMAGE_ID=$(python3 -c "import json;print(json.load(open('$WORK/local-identity.json'))['image_id'])")
MANIFEST_DIGEST=$(python3 -c "import json;print(json.load(open('$WORK/local-identity.json'))['manifest_digest'])")
CONFIG_DIGEST=$(python3 -c "import json;print(json.load(open('$WORK/local-identity.json'))['config_digest'])")
echo "image_id=$IMAGE_ID"
echo "manifest_digest=$MANIFEST_DIGEST"
echo "config_digest=$CONFIG_DIGEST"

echo "== 2. save + checksum + load =="
docker save "$IMAGE_IN" -o "$WORK/radar-web-image.tar"
(cd "$WORK" && sha256sum radar-web-image.tar > radar-web-image.tar.sha256)
(cd "$WORK" && sha256sum -c radar-web-image.tar.sha256)
docker rmi "${REPO}:${TAG}" >/dev/null 2>&1 || true
docker load -i "$WORK/radar-web-image.tar" >/dev/null
# load may restore original tag; re-tag for round-trip
docker tag "$IMAGE_IN" "${REPO}:${TAG}"
LOADED_ID=$(docker inspect --format='{{.Id}}' "$IMAGE_IN")
python3 deploy/verify_image_identity.py --expected "$IMAGE_ID" --actual "$LOADED_ID" --label loaded-image-id

echo "== 3. isolated local registry =="
docker run -d --name "$REG_NAME" -p "127.0.0.1:${PORT}:5000" registry:2 >/dev/null
for i in $(seq 1 30); do
  curl -fsS "http://${REGISTRY}/v2/" >/dev/null 2>&1 && break
  sleep 1
done
curl -fsS "http://${REGISTRY}/v2/" >/dev/null || fail "registry not up"

echo "== 4. push to local registry =="
PUSH_OUT=$(docker push "${REPO}:${TAG}" 2>&1)
echo "$PUSH_OUT" | tail -3
echo "$PUSH_OUT" | grep -q 'digest: sha256:' || fail "push did not report digest"
PUSH_DIGEST=$(echo "$PUSH_OUT" | awk '/digest: sha256:/{for(i=1;i<=NF;i++) if($i ~ /^sha256:/){print $i; exit}}')
echo "push_digest=$PUSH_DIGEST"

echo "== 5. resolve registry manifest metadata =="
ACCEPT_HEADER="application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.index.v1+json, application/vnd.oci.image.config.v1+json"
curl -fsS -D "$WORK/manifest-headers.txt" -H "Accept: ${ACCEPT_HEADER}" \
  "http://${REGISTRY}/v2/radar-web-rt/manifests/${TAG}" -o "$WORK/raw-manifest.json"
REG_DIGEST=$(awk 'tolower($1)=="docker-content-digest:"{print $2}' "$WORK/manifest-headers.txt" | tr -d '\r')
test -n "$REG_DIGEST" || fail "missing Docker-Content-Digest"
echo "registry_manifest_digest=$REG_DIGEST"

# config blob from manifest
python3 - <<PY
import json, urllib.request, pathlib
raw=json.loads(pathlib.Path("$WORK/raw-manifest.json").read_text())
if "manifests" in raw:
    # index: select linux/amd64
    sel=None
    for m in raw["manifests"]:
        p=m.get("platform") or {}
        if p.get("os")=="linux" and p.get("architecture")=="amd64":
            sel=m; break
    assert sel, "no linux/amd64"
    pathlib.Path("$WORK/platform-manifest-digest.txt").write_text(sel["digest"]+"\n")
    req=urllib.request.Request(
        f"http://${REGISTRY}/v2/radar-web-rt/manifests/{sel['digest']}",
        headers={"Accept": "${ACCEPT_HEADER}"},
    )
    plat=urllib.request.urlopen(req).read()
    pathlib.Path("$WORK/platform-manifest.json").write_bytes(plat)
    cfg_digest=json.loads(plat)["config"]["digest"]
else:
    pathlib.Path("$WORK/platform-manifest-digest.txt").write_text("")
    cfg_digest=raw["config"]["digest"]
pathlib.Path("$WORK/remote-config-digest.txt").write_text(cfg_digest+"\n")
cfg=urllib.request.urlopen(f"http://${REGISTRY}/v2/radar-web-rt/blobs/{cfg_digest}").read()
pathlib.Path("$WORK/image-config.json").write_bytes(cfg)
cfg_j=json.loads(cfg)
print("remote_config_digest", cfg_digest)
print("config_os_arch", cfg_j.get("os"), cfg_j.get("architecture"))
assert cfg_j.get("os")=="linux" and cfg_j.get("architecture")=="amd64"
PY

echo "== 6. exercise publication verification scripts =="
cp deploy/verify_remote_identity.py deploy/verify_image_identity.py \
   deploy/extract_image_identity.py "$WORK/"
python3 deploy/verify_image_identity.py \
  --expected "$CONFIG_DIGEST" \
  --actual "$(cat "$WORK/remote-config-digest.txt")" \
  --label remote-config-vs-accepted

if [ -s "$WORK/platform-manifest-digest.txt" ]; then
  PLATFORM_ARGS=(--platform-manifest "$WORK/platform-manifest.json")
else
  PLATFORM_ARGS=()
fi

# This must pass: manifest digest != config digest kept distinct
python3 deploy/verify_remote_identity.py \
  --raw-manifest "$WORK/raw-manifest.json" \
  --image-config "$WORK/image-config.json" \
  --registry-manifest-digest "$REG_DIGEST" \
  --accepted-manifest-digest "$MANIFEST_DIGEST" \
  --accepted-config-digest "$CONFIG_DIGEST" \
  --accepted-image-id "$WORK/local-identity.json" \
  ${PLATFORM_ARGS[@]+"${PLATFORM_ARGS[@]}"} \
  --out "$WORK/remote-identity.json" || fail "verify_remote_identity rejected valid round-trip"

# Negative: substituting config digest for manifest digest must fail
if python3 deploy/verify_remote_identity.py \
  --raw-manifest "$WORK/raw-manifest.json" \
  --registry-manifest-digest "$CONFIG_DIGEST" \
  --accepted-manifest-digest "$MANIFEST_DIGEST" \
  --accepted-config-digest "$CONFIG_DIGEST" \
  --image-config "$WORK/image-config.json" \
  --out "$WORK/remote-identity-bad.json"; then
  fail "config digest accepted as manifest digest"
else
  echo "NEG_OK config_digest_not_manifest"
fi

# Negative: wrong accepted config must fail
if python3 deploy/verify_remote_identity.py \
  --raw-manifest "$WORK/raw-manifest.json" \
  --registry-manifest-digest "$REG_DIGEST" \
  --accepted-manifest-digest "$MANIFEST_DIGEST" \
  --accepted-config-digest "sha256:$(python3 -c 'print("ab"*32)')" \
  --image-config "$WORK/image-config.json" \
  --out "$WORK/remote-identity-bad2.json"; then
  fail "wrong config accepted"
else
  echo "NEG_OK wrong_config_rejected"
fi

echo "== 7. pull by digest =="
docker rmi "${REPO}@${REG_DIGEST}" >/dev/null 2>&1 || true
docker pull "${REPO}@${REG_DIGEST}" >/dev/null
PULLED_ID=$(docker inspect --format='{{.Id}}' "${REPO}@${REG_DIGEST}")
python3 deploy/verify_image_identity.py --expected "$IMAGE_ID" --actual "$PULLED_ID" --label pulled-image-id
PULLED_OS=$(docker inspect --format='{{.Os}}/{{.Architecture}}' "${REPO}@${REG_DIGEST}")
test "$PULLED_OS" = "linux/amd64" || fail "pulled platform $PULLED_OS"

echo "== 8. native provenance on pulled artifact =="
NATIVE=$(docker run --rm "${REPO}@${REG_DIGEST}" .venv/bin/python -m github_radar.native)
echo "$NATIVE" | tee "$WORK/native-report.json"
echo "$NATIVE" | grep -q '"status": "VERIFIED"' || fail "native not VERIFIED"

echo "== 9. security gate on accepted scans (round-trip context) =="
python3 deploy/security_gate.py \
  --scan docs/release/R04_2_EVIDENCE/scan-radar-ubuntu.json \
  --dispositions docs/release/R04_2_EVIDENCE/accepted-security-dispositions.json \
  --role runtime

# persist evidence
OUT_DIR="${R04_RT_EVIDENCE:-docs/release/R04_2_EVIDENCE}"
mkdir -p "$OUT_DIR"
cp "$WORK/local-identity.json" "$WORK/remote-identity.json" "$WORK/native-report.json" \
   "$WORK/raw-manifest.json" "$WORK/image-config.json" "$OUT_DIR/" 2>/dev/null || true
cp "$WORK/remote-identity.json" "$OUT_DIR/registry-roundtrip-remote-identity.json"
cp "$WORK/local-identity.json" "$OUT_DIR/registry-roundtrip-local-identity.json"
cp "$WORK/native-report.json" "$OUT_DIR/registry-roundtrip-native-report.json"

echo "ROUNDTRIP_OK manifest=$REG_DIGEST config=$(cat "$WORK/remote-config-digest.txt")"

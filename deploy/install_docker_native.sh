#!/usr/bin/env bash
# Docker only: signed Debian + PGDG metadata, exact reviewed libpq 18.7.
set -euo pipefail
. /etc/os-release
test "$ID:$VERSION_ID:$(dpkg --print-architecture)" = debian:12:amd64
test "$(id -u)" = 0
python -c 'import sys; assert sys.version_info[:3] == (3, 12, 16)'
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gnupg
# OpenSSL / libssl: Debian 12 vendor security baseline (exact).
apt-get install -y --no-install-recommends libssl3=3.0.22-1~deb12u2 openssl=3.0.22-1~deb12u2
# Security updates for remaining runtime OS packages (signed Debian 12).
apt-get install -y --no-install-recommends \
  zlib1g=1:1.2.13.dfsg-1+deb12u1 \
  libzstd1=1.5.4+dfsg2-5+deb12u1 \
  libc6=2.36-9+deb12u15 libc-bin=2.36-9+deb12u15 \
  util-linux=2.38.1-5+deb12u4 bsdutils=1:2.38.1-5+deb12u4 \
  libblkid1=2.38.1-5+deb12u4 libmount1=2.38.1-5+deb12u4 \
  libsmartcols1=2.38.1-5+deb12u4 libuuid1=2.38.1-5+deb12u4 \
  libpam0g=1.5.2-6+deb12u3 libpam-modules=1.5.2-6+deb12u3 \
  libpam-modules-bin=1.5.2-6+deb12u3 libpam-runtime=1.5.2-6+deb12u3
# PGDG key (signed APT metadata).
curl --fail --silent --show-error https://www.postgresql.org/media/keys/ACCC4CF8.asc \
  --output /usr/share/keyrings/radar-pgdg.asc
echo '0144068502a1eddd2a0280ede10ef607d1ec592ce819940991203941564e8e76  /usr/share/keyrings/radar-pgdg.asc' | sha256sum --check
fingerprint=$(gpg --show-keys --with-colons /usr/share/keyrings/radar-pgdg.asc | awk -F: '$1 == "fpr" {print $10; exit}')
test "$fingerprint" = B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8
printf '%s\n' 'deb [signed-by=/usr/share/keyrings/radar-pgdg.asc] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main' \
  > /etc/apt/sources.list.d/radar-pgdg.list
# Pin only the reviewed client library from PGDG.
cat > /etc/apt/preferences.d/radar-pgdg <<'EOF'
Package: libpq5
Pin: version 18.7-1.pgdg12+2
Pin-Priority: 1001

Package: *
Pin: origin apt.postgresql.org
Pin-Priority: -1
EOF
apt-get update
cd /tmp
apt-get download libpq5=18.7-1.pgdg12+2
echo '1da70ff2dbebd26da6b6a225f65b0d2a9a959dd6cfa7b0119af763c5e8b3a9e0  libpq5_18.7-1.pgdg12+2_amd64.deb' | sha256sum --check
apt-get install -y --no-install-recommends ./libpq5_18.7-1.pgdg12+2_amd64.deb
mkdir -p /usr/share/radar-provenance
cp /var/lib/apt/lists/*InRelease /usr/share/radar-provenance/ 2>/dev/null || true
apt-cache policy libpq5 libssl3 openssl > /usr/share/radar-provenance/apt-policy.txt
apt-get purge -y --auto-remove curl gnupg
dpkg-query -W -f='${binary:Package}\t${Version}\n' > /usr/share/radar-provenance/packages.tsv
rm -rf /var/lib/apt/lists/* /tmp/libpq5_18.7-1.pgdg12+2_amd64.deb /root/.gnupg
python -m pip uninstall --yes pip
rm -rf /usr/local/lib/python3.12/ensurepip

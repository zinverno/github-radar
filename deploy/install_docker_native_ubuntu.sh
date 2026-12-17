#!/usr/bin/env bash
# Docker Ubuntu 24.04: signed PGDG libpq 18.7 + vendor security OpenSSL.
set -euo pipefail
. /etc/os-release
test "$ID:$VERSION_ID:$(dpkg --print-architecture)" = ubuntu:24.04:amd64
test "$(id -u)" = 0
export DEBIAN_FRONTEND=noninteractive
apt-get update
# USN-9867-1: the pinned Noble base predates both shadow fixes.
apt-get install -y --no-install-recommends ca-certificates curl gnupg \
  login=1:4.13+dfsg1-4ubuntu3.4 passwd=1:4.13+dfsg1-4ubuntu3.4
# OpenSSL: Ubuntu 24.04 vendor security (native baseline allows 3.0.13-0ubuntu3.16+).
apt-get install -y --no-install-recommends libssl3t64=3.0.13-0ubuntu3.18 openssl=3.0.13-0ubuntu3.18
# PGDG key (signed APT).
curl --fail --silent --show-error https://www.postgresql.org/media/keys/ACCC4CF8.asc \
  --output /usr/share/keyrings/radar-pgdg.asc
echo '0144068502a1eddd2a0280ede10ef607d1ec592ce819940991203941564e8e76  /usr/share/keyrings/radar-pgdg.asc' | sha256sum --check
fingerprint=$(gpg --show-keys --with-colons /usr/share/keyrings/radar-pgdg.asc | awk -F: '$1 == "fpr" {print $10; exit}')
test "$fingerprint" = B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8
printf '%s\n' 'deb [signed-by=/usr/share/keyrings/radar-pgdg.asc] https://apt.postgresql.org/pub/repos/apt noble-pgdg main' \
  > /etc/apt/sources.list.d/radar-pgdg.list
cat > /etc/apt/preferences.d/radar-pgdg <<'PREF'
Package: libpq5
Pin: version 18.7-1.pgdg24.04+2
Pin-Priority: 1001

Package: *
Pin: origin apt.postgresql.org
Pin-Priority: -1
PREF
apt-get update
cd /tmp
apt-get download libpq5=18.7-1.pgdg24.04+2
echo 'c982d16d81c3dacba5b85797af37c5e6b34a73e20ddbbf41a61098276db53a3d  libpq5_18.7-1.pgdg24.04+2_amd64.deb' | sha256sum --check
apt-get install -y --no-install-recommends ./libpq5_18.7-1.pgdg24.04+2_amd64.deb
mkdir -p /usr/share/radar-provenance
cp /var/lib/apt/lists/*InRelease /usr/share/radar-provenance/ 2>/dev/null || true
apt-cache policy libpq5 libssl3t64 openssl > /usr/share/radar-provenance/apt-policy.txt
apt-get purge -y --auto-remove curl gnupg
dpkg-query -W -f='${binary:Package}\t${Version}\n' > /usr/share/radar-provenance/packages.tsv
rm -rf /var/lib/apt/lists/* /tmp/libpq5_*.deb /root/.gnupg
python3 -m pip uninstall --yes pip 2>/dev/null || true
rm -rf /usr/lib/python3.12/ensurepip /usr/lib/python3/dist-packages/pip
# Remove infocmp/tic CLI (CVE-2025-69720 path); keep libtinfo6 for bash.
rm -f /usr/bin/infocmp /usr/bin/tic /usr/bin/toe /usr/bin/tabs /usr/bin/tset

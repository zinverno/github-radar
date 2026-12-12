#!/usr/bin/env bash
set -euo pipefail
# Keep system python3.12 (depends on libsqlite3-0). Remove modules/CLIs only.
export DEBIAN_FRONTEND=noninteractive
apt-get purge -y --auto-remove python3.12-dev python3.12-doc linux-libc-dev mount \
  libpython3.12-dev binutils binfmt-support || true
rm -rf /usr/lib/python3.12/sqlite3 /usr/lib/python3.12/curses /usr/lib/python3.12/ensurepip
rm -f /usr/lib/python3.12/lib-dynload/_sqlite3*.so /usr/lib/python3.12/lib-dynload/_curses*.so \
      /usr/lib/python3.12/lib-dynload/_gdbm*.so /usr/lib/python3.12/lib-dynload/readline*.so 2>/dev/null || true
rm -f /usr/bin/infocmp /usr/bin/tic /usr/bin/toe /usr/bin/tabs /usr/bin/tset
rm -rf /usr/lib/python3/dist-packages/pip /usr/share/doc /usr/share/man
dpkg --audit
dpkg-query -W -f='${binary:Package}\t${Version}\n' > /usr/share/radar-provenance/packages.tsv

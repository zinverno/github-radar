#!/usr/bin/env bash
set -euo pipefail
# PostgreSQL-only service: remove unused optional Python libraries and mount CLI.
apt-get purge -y --auto-remove libsqlite3-0 libncursesw6 libreadline8 libgdbm6 mount
rm -rf /usr/local/lib/python3.12/sqlite3 /usr/local/lib/python3.12/curses
rm /usr/local/lib/python3.12/lib-dynload/{_sqlite3,_curses,_curses_panel,_gdbm,readline}.*.so
# Keep the interpreter; omit development headers and interactive/documentation commands.
rm -rf /usr/local/include/python3.12 /usr/local/lib/python3.12/idlelib
rm /usr/local/bin/{2to3*,idle*,pydoc*,python*-config}
dpkg --audit
dpkg-query -W -f='${binary:Package}\t${Version}\n' > /usr/share/radar-provenance/packages.tsv

#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$root"
mkdir -p backups
dest="$(mktemp -d "$root/backups/recovery.XXXXXXXX")"
trap 'printf "Incomplete backup: %s\\n" "$dest" >&2' ERR
git rev-parse HEAD > "$dest/revision"
cp app.py "$dest/app.py"
python - "$root/oap.db" "$dest/oap.db" <<'PY'
import pathlib, sqlite3, sys
source = pathlib.Path(sys.argv[1]).resolve()
with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src:
    with sqlite3.connect(sys.argv[2]) as dst:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("Backup integrity check failed")
PY
(cd "$dest" && sha256sum revision app.py oap.db > SHA256SUMS && sha256sum -c SHA256SUMS)
printf 'Verified file backup: %s (restore not tested; not a full deployment backup)\n' "$dest"

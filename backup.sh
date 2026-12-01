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
python - "$dest" <<'PY'
import pathlib, sqlite3, sys, tempfile
folder = pathlib.Path(sys.argv[1])
with tempfile.TemporaryDirectory(prefix="restore-check-", dir=folder) as scratch:
    with sqlite3.connect((folder / "oap.db").as_uri() + "?mode=ro", uri=True) as src:
        with sqlite3.connect(str(pathlib.Path(scratch) / "restored.db")) as restored:
            src.backup(restored)
            if restored.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Isolated restore integrity failed")
            if list(src.iterdump()) != list(restored.iterdump()):
                raise RuntimeError("Isolated restore content mismatch")
PY
printf 'Verified file backup: %s (isolated SQLite restore checked; not a full deployment backup)\n' "$dest"

import pathlib
import subprocess
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parents[1]

def test_deployment_script_syntax():
    for name in ("status.sh", "health.sh", "backup.sh"):
        subprocess.run(["bash", "-n", str(ROOT / name)], check=True)

def test_backup_from_other_directory(tmp_path):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", str(checkout)], check=True)
    subprocess.run(["git", "-C", str(checkout), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-m", "test"], check=True)
    (checkout / "app.py").write_text("pass\n")
    with sqlite3.connect(checkout / "oap.db") as db:
        db.execute("create table example (value text)")
        db.execute("insert into example values ('receipt')")
    script = checkout / "backup.sh"
    script.write_bytes((ROOT / "backup.sh").read_bytes())
    subprocess.run(["bash", str(script)], cwd=tmp_path, check=True)
    backup, = (checkout / "backups").iterdir()
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=backup, check=True)
    with sqlite3.connect(backup / "oap.db") as db:
        assert db.execute("select value from example").fetchall() == [("receipt",)]

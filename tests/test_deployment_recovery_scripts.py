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

def test_health_redirect_contract(tmp_path):
    import os
    fake = tmp_path / "curl"
    fake.write_text("""#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
path = args[-1].split(":5000", 1)[1]
headers = args[args.index("--dump-header") + 1]
routes = {"/world": ("200", ""), "/settings": ("302", "/enter-my-world?next=/my-world/settings"), "/mission/ollama": ("302", "/enter-my-world?next=/mission/ollama")}
code, location = routes[path]
if path == "/settings" and os.environ.get("BAD_ROUTE"):
    code, location = "404", ""
if path == "/mission/ollama" and os.environ.get("BAD_AUTH"):
    code, location = "302", "/world"
with open(headers, "w") as f:
    f.write("Location: " + location + "\\n")
print(code, end="")
""")
    fake.chmod(0o700)
    env = dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"])
    for fault in ("BAD_ROUTE", "BAD_AUTH"):
        env.pop(fault, None)
    cmd = ["bash", str(ROOT / "health.sh")]
    assert subprocess.run(cmd, env=env).returncode == 0
    for fault in ("BAD_ROUTE", "BAD_AUTH"):
        assert subprocess.run(cmd, env=dict(env, **{fault: "1"})).returncode != 0

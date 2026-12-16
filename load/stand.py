"""Run from the repository root. Start a disposable Compose project for stage 7."""
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IMAGE = "ghcr.io/carpaccho/countmein@sha256:d030230427ba9e57c0931c587cc914d9eb8dd944e738afc556c3cf42e89d17a6"


def main():
    out = Path(sys.argv[1]).resolve()
    if out.exists():
        raise SystemExit("Select a new output directory")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in ("docker-compose.yml", "compose.release.yml", "prometheus.yml"):
            shutil.copy(name, root)
        shutil.copytree("grafana", root / "grafana")
        (root / ".env.compose").write_text(Path(".env.compose.example").read_text().replace(
            "POSTGRES_PASSWORD=", "POSTGRES_PASSWORD=" + secrets.token_hex(24)))
        env = dict(os.environ, COUNTMEIN_IMAGE=IMAGE, COUNTMEIN_USER="stage7",
                   COUNTMEIN_PASSWORD=secrets.token_hex(24))
        compose = ["docker", "compose", "-p", "stage7" + secrets.token_hex(5),
                   "-f", "docker-compose.yml", "-f", "compose.release.yml"]

        def run(*args, **kwargs):
            return subprocess.run([*compose, *args], env=env, cwd=root, check=True, text=True, **kwargs)

        try:
            run("up", "--no-build", "-d", "--wait")
            run("run", "--rm", "--no-deps", "-T", "api", "python", "-c",
                "import sys,getpass; p=sys.stdin.read(); getpass.getpass=lambda _:p; "
                "from app.create_user import main; main()", "stage7", "Stage 7",
                input=env["COUNTMEIN_PASSWORD"])
            subprocess.run([sys.executable, Path(__file__).with_name("run.py").resolve(), out],
                           check=True, env=env)
            with (out / "run.txt").open("a", encoding="utf-8") as f:
                print("\n" + IMAGE, file=f)
                print(run("version", capture_output=True).stdout, file=f)
                print(subprocess.check_output(["docker", "info", "--format",
                      "Docker {{.ServerVersion}} / {{.NCPU}} CPUs / {{.MemTotal}} bytes RAM"],
                      text=True), file=f)
        finally:
            run("down", "--volumes")


if __name__ == "__main__":
    main()

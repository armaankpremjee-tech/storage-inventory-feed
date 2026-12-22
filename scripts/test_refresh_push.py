"""Runs the commit step of refresh.yml in throwaway repositories: python3 scripts/test_refresh_push.py

The real case, 2, 3 and 8 Dec 2026: main had moved while a run was waiting or reading, so its
push was refused and the run failed with its snapshot lost.
"""
import os
import pathlib
import re
import subprocess
import tempfile
import textwrap

WORKFLOW = pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/refresh.yml"


def commit_step():
    return textwrap.dedent(WORKFLOW.read_text().split("- name: Commit when anything changed", 1)[1].split("run: |\n", 1)[1])


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def run(main_moves=None, refuse=False, step=None):
    """1 run whose copy of status.json says 'new'; main_moves is what another run pushed meanwhile."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        git(tmp, "init", "-q", "--bare", "-b", "main", "origin.git")
        git(tmp, "clone", "-q", "origin.git", "other")
        git(tmp / "other", "checkout", "-q", "-b", "main")
        (tmp / "other/status.json").write_text("old\n")
        git(tmp / "other", "add", "-A")
        git(tmp / "other", "commit", "-qm", "start")
        git(tmp / "other", "push", "-q", "origin", "main")
        git(tmp, "clone", "-q", "origin.git", "job")
        if main_moves:
            for name, text in main_moves.items():
                (tmp / "other" / name).write_text(text)
            git(tmp / "other", "add", "-A")
            git(tmp / "other", "commit", "-qm", "another run")
            git(tmp / "other", "push", "-q", "origin", "main")
        if refuse:
            hook = tmp / "origin.git/hooks/pre-receive"
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
        (tmp / "job/status.json").write_text("new\n")
        done = subprocess.run(["bash", "-e", "-c", step or commit_step()], cwd=tmp / "job", capture_output=True, text=True,
                              env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"})
        files = git(tmp / "origin.git", "ls-tree", "--name-only", "main").split()
        return done.returncode, {f: git(tmp / "origin.git", "show", f"main:{f}") for f in files}, done.stdout


def main():
    moved = {"status.json": "from the run before\n", "readme": "x\n"}
    plain = re.sub(r"\n *# main can still move.*", "\ngit push\n", commit_step(), flags=re.S)
    code, files, _ = run(moved, step=plain)
    assert code and files["status.json"] == "from the run before", "the plain push should lose the snapshot"

    code, files, _ = run(moved)
    assert code == 0 and files == {"status.json": "new", "readme": "x"}, files
    code, files, _ = run({"readme": "x\n"})
    assert code == 0 and files == {"status.json": "new", "readme": "x"}, files
    code, files, _ = run()
    assert code == 0 and files == {"status.json": "new"}, files
    code, files, out = run(refuse=True)
    assert code == 1 and "::error::" in out and files == {"status.json": "old"}, (code, out)

    checkout = WORKFLOW.read_text().split("actions/checkout@v4", 1)[1].split("- name:", 1)[0]
    assert "ref: main" in checkout, "the run must start from the newest main"
    print("refresh push: all cases pass")


if __name__ == "__main__":
    main()

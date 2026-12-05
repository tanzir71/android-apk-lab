#!/usr/bin/env python3
"""Deploy by hand: build, check, and commit _site/ to the gh-pages branch.

    python tools/deploy_pages.py            # build, check, commit to gh-pages; prints the push command
    python tools/deploy_pages.py --push     # ...and push it

Use this when GitHub Actions can't run (for example, the Actions quota is used
up). It needs GitHub Pages set to "Deploy from a branch: gh-pages / (root)",
which is an owner setting. The pages.yml workflow does the same job when Actions
is available; then Pages is set to "GitHub Actions" instead.

The branch holds only the built site plus .nojekyll. Each deploy adds one commit
that names the source commit, so `git log gh-pages` is the deploy history.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRANCH = "gh-pages"
TRAILER = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"


def git(*args: str, cwd: Path = ROOT, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--push", action="store_true", help="push gh-pages to origin after committing")
    ap.add_argument("--skip-check", action="store_true", help="don't run tools/check.py (not recommended)")
    args = ap.parse_args()

    dirty = git("status", "--porcelain", "--untracked-files=no").stdout.strip()
    if dirty:
        print("Tracked files have uncommitted changes. Commit them first, so the deploy names a real commit:\n" + dirty, file=sys.stderr)
        return 1
    src_branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    src_sha = git("rev-parse", "--short", "HEAD").stdout.strip()

    site = Path(tempfile.mkdtemp(prefix="apklab-site-"))
    work = Path(tempfile.mkdtemp(prefix="apklab-pages-"))
    shutil.rmtree(work)  # git worktree add wants to create it
    try:
        subprocess.run([sys.executable, "tools/build.py", "--out", str(site)], cwd=ROOT, check=True)
        if not args.skip_check:
            subprocess.run([sys.executable, "tools/check.py", "--site", str(site)], cwd=ROOT, check=True)

        git("fetch", "origin", BRANCH, check=False)
        if git("rev-parse", "--verify", "--quiet", f"origin/{BRANCH}", check=False).returncode == 0:
            git("worktree", "add", "--detach", str(work), f"origin/{BRANCH}")
        else:
            git("worktree", "add", "--orphan", "-b", f"{BRANCH}-new", str(work))

        for item in work.iterdir():
            if item.name == ".git":
                continue
            shutil.rmtree(item) if item.is_dir() else item.unlink()
        shutil.copytree(site, work, dirs_exist_ok=True)
        (work / ".nojekyll").touch()

        git("add", "-A", cwd=work)
        if not git("status", "--porcelain", cwd=work).stdout.strip():
            print(f"{BRANCH} already matches {src_branch} {src_sha}. Nothing to deploy.")
            return 0
        msg = f"Deploy {src_branch} {src_sha}\n\nBuilt by hand with tools/deploy_pages.py.\n\n{TRAILER}\n"
        subprocess.run(["git", "-c", "core.autocrlf=false", "commit", "-q", "-F", "-"], cwd=work, input=msg, text=True, check=True)
        new = git("rev-parse", "HEAD", cwd=work).stdout.strip()
        git("branch", "-f", BRANCH, new)
        print(f"Committed {new[:7]} to {BRANCH}: Deploy {src_branch} {src_sha}")
        if args.push:
            subprocess.run(["git", "push", "origin", f"{BRANCH}:{BRANCH}"], cwd=ROOT, check=True)
            print("Pushed. GitHub Pages rebuilds from the branch in a minute or two.")
        else:
            print(f"Push it with:  git push origin {BRANCH}:{BRANCH}")
        return 0
    finally:
        git("worktree", "remove", "--force", str(work), check=False)
        git("branch", "-D", f"{BRANCH}-new", check=False)
        shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

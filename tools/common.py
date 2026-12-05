"""Shared helpers for the APK Lab tools: paths, YAML/JSON IO and the gh CLI."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
APPS_DIR = ROOT / "apps"
DATA_DIR = ROOT / "data"
RELEASES_DIR = DATA_DIR / "releases"
SITE_DIR = ROOT / "site"
OUT_DIR = ROOT / "_site"
SCHEMA_DIR = ROOT / "tools" / "schema"


class GhError(RuntimeError):
    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


def load_yaml(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def load_site_config() -> dict:
    return load_yaml(ROOT / "site.yaml")


def load_apps() -> list[dict]:
    """Every apps/<slug>/app.yaml, sorted by slug."""
    apps = []
    for path in sorted(APPS_DIR.glob("*/app.yaml")):
        app = load_yaml(path)
        app["_dir"] = path.parent
        apps.append(app)
    return apps


def gh_bin() -> str:
    found = shutil.which("gh")
    if not found:
        raise GhError("The GitHub CLI (gh) is not installed or not on PATH.")
    return found


def gh_api(path: str, *, paginate: bool = False, accept: str | None = None, raw: bool = False) -> Any:
    """Call `gh api` and return parsed JSON (or bytes when raw=True).

    Raises GhError with the HTTP status when gh reports one.
    """
    cmd = [gh_bin(), "api", path]
    if paginate:
        cmd.append("--paginate")
    if accept:
        cmd += ["-H", f"Accept: {accept}"]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()
        status = None
        for code in (404, 403, 401, 409, 422, 451):
            if f"HTTP {code}" in err:
                status = code
                break
        raise GhError(f"gh api {path}: {err}", status)
    if raw:
        return proc.stdout
    text = proc.stdout.decode("utf-8", "replace").strip()
    if not text:
        return None
    if paginate and text.startswith("[") and "][" in text:
        # --paginate concatenates JSON arrays; join them.
        text = text.replace("]\n[", ",").replace("][", ",")
    return json.loads(text)


def gh_json(args: list[str]) -> Any:
    proc = subprocess.run([gh_bin(), *args], capture_output=True)
    if proc.returncode != 0:
        raise GhError(f"gh {' '.join(args)}: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return json.loads(proc.stdout.decode("utf-8"))


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


def env_token() -> str | None:
    return os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or os.environ.get("APK_LAB_READ_TOKEN")

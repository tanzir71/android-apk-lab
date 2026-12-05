#!/usr/bin/env python3
"""Find the owner's Android apps, their latest releases and screen candidates.

Spec: handoff/02-discovery.md. Output is JSON on stdout (commit it as
data/inventory.json) and a human table on stderr.

    python tools/discover.py --owner tanzir71 > data/inventory.json

Needs `gh auth login` (scopes repo + read:org) or GH_TOKEN in the environment.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import fnmatch
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import APPS_DIR, RELEASES_DIR, GhError, eprint, gh_api, gh_json, load_json, load_yaml  # noqa: E402

ANDROID_MARKERS = [
    re.compile(r"(^|/)AndroidManifest\.xml$"),
    re.compile(r"^android/app/build\.gradle(\.kts)?$"),
    re.compile(r"^app/build\.gradle(\.kts)?$"),
]

SCREEN_RULES = [
    ("fastlane/metadata/android/*/images/phoneScreenshots/*", 100),
    ("docs/assets/screen-*", 80),
    ("docs/img/*", 80),
    ("handover/screens/*", 60),
    ("handover/design/screens/*", 60),
    ("design/screens/*", 60),
    ("public/landing/*", 50),
    ("test/goldens/*", 10),
]
SCREEN_EXCLUDE = re.compile(
    r"(icon|mipmap|drawable|favicon|og[-_.]|/og/|ios/|web/icons/|node_modules/|logo|banner)", re.I
)
IMAGE_EXT = (".png", ".webp", ".jpg", ".jpeg")

ABI_PATTERNS = [
    ("arm64-v8a", re.compile(r"arm64|aarch64|v8a", re.I)),
    ("armeabi-v7a", re.compile(r"armeabi|armv7|v7a", re.I)),
    ("x86_64", re.compile(r"x86_64|x64", re.I)),
    ("x86", re.compile(r"x86|i686", re.I)),
    ("universal", re.compile(r"universal|release|app-release", re.I)),
]


def classify_abi(name: str) -> str:
    for abi, rx in ABI_PATTERNS:
        if rx.search(name):
            return abi
    return "unknown"


def is_android_tree(paths: list[str]) -> bool:
    pathset = set(paths)
    for p in paths:
        for rx in ANDROID_MARKERS:
            if rx.search(p):
                return True
    has_android_dir = any(p.startswith("android/") for p in paths)
    if has_android_dir and ("pubspec.yaml" in pathset or any(p.startswith("capacitor.config.") for p in paths)):
        return True
    return False


def score_screens(tree: list[dict]) -> list[dict]:
    found = []
    for entry in tree:
        if entry.get("type") != "blob":
            continue
        path = entry["path"]
        if not path.lower().endswith(IMAGE_EXT):
            continue
        if SCREEN_EXCLUDE.search(path):
            continue
        score = 0
        for pattern, value in SCREEN_RULES:
            if fnmatch.fnmatch(path, pattern):
                score = max(score, value)
        if score:
            found.append({"path": path, "sha": entry.get("sha"), "size": entry.get("size"), "score": score})
    # Prefer .webp over .png with the same stem.
    by_stem: dict[str, dict] = {}
    for item in found:
        stem = item["path"].rsplit(".", 1)[0]
        prev = by_stem.get(stem)
        if prev is None or (item["path"].endswith(".webp") and not prev["path"].endswith(".webp")):
            by_stem[stem] = item
    items = list(by_stem.values())

    def is_dark(p: str) -> bool:
        return bool(re.search(r"dark|night", p, re.I))

    # Light first; keep at most one dark variant.
    items.sort(key=lambda i: (-i["score"], is_dark(i["path"]), i["path"]))
    out, dark_kept = [], False
    for item in items:
        if is_dark(item["path"]):
            if dark_kept:
                continue
            dark_kept = True
        out.append(item)
        if len(out) == 6:
            break
    return out


def latest_release(full: str) -> dict | None:
    rel = None
    try:
        rel = gh_api(f"repos/{full}/releases/latest")
    except GhError as exc:
        if exc.status != 404:
            raise
    if rel is None:
        try:
            rels = gh_api(f"repos/{full}/releases?per_page=5") or []
        except GhError as exc:
            if exc.status == 404:
                return None
            raise
        rels = [r for r in rels if not r.get("draft")]
        if not rels:
            return None
        rels.sort(key=lambda r: r.get("published_at") or "", reverse=True)
        rel = rels[0]
    assets = rel.get("assets", [])
    apks, manifests = [], []
    for a in assets:
        name = a["name"]
        rec = {"name": name, "size": a["size"], "url": a["browser_download_url"]}
        if name.lower().endswith(".apk"):
            rec["abi"] = classify_abi(name)
            apks.append(rec)
        elif name == "latest.json" or name.endswith(".sha256") or name.upper() == "SHA256SUMS":
            manifests.append(rec)
    out = {
        "tag": rel.get("tag_name"),
        "name": rel.get("name"),
        "published_at": rel.get("published_at"),
        "prerelease": rel.get("prerelease", False),
        "html_url": rel.get("html_url"),
        "apks": apks,
        "manifest_files": manifests,
    }
    latest_json = next((m for m in manifests if m["name"] == "latest.json"), None)
    if latest_json:
        try:
            asset = next(a for a in assets if a["name"] == "latest.json")
            raw = gh_api(f"repos/{full}/releases/assets/{asset['id']}", accept="application/octet-stream", raw=True)
            out["manifest"] = json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - discovery must keep going
            out["manifest_error"] = str(exc)
    return out


def readme_text(full: str) -> str:
    try:
        data = gh_api(f"repos/{full}/readme")
    except GhError:
        return ""
    try:
        return base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""


def inspect_repo(owner: str, repo: dict) -> dict:
    full = f"{owner}/{repo['name']}"
    rec = {
        "repo": full,
        "name": repo["name"],
        "visibility": "private" if repo.get("isPrivate") else "public",
        "pushed_at": repo.get("pushedAt"),
        "description": repo.get("description") or "",
        "url": repo.get("url"),
        "homepage": repo.get("homepageUrl") or None,
        "android": False,
        "release_host": repo["name"].endswith("-releases"),
        "access": "ok",
    }
    tree: list[dict] = []
    try:
        res = gh_api(f"repos/{full}/git/trees/HEAD?recursive=1")
        tree = res.get("tree", []) if res else []
        rec["tree_truncated"] = bool(res and res.get("truncated"))
    except GhError as exc:
        if exc.status == 409:  # empty repository
            rec["empty"] = True
        elif exc.status in (403, 404):
            rec["access"] = "no access"
            return rec
        else:
            rec["error"] = str(exc)
    paths = [t["path"] for t in tree]
    rec["android"] = is_android_tree(paths)

    try:
        rel = latest_release(full)
    except GhError as exc:
        rel = None
        if exc.status in (403, 404):
            rec["release_access"] = "no access"
        else:
            rec["release_error"] = str(exc)
    rec["latest_release"] = rel
    rec["has_release"] = bool(rel and rel["apks"])
    if rec["has_release"]:
        # A repo that ships APKs is an Android app host even if the tree doesn't say so.
        rec["android"] = True

    if rec["release_host"]:
        text = readme_text(full)
        source = re.findall(rf"{re.escape(owner)}/([A-Za-z0-9_.-]+)", text)
        source = [s for s in source if s != repo["name"]]
        rec["release_host_for"] = f"{owner}/{source[0]}" if source else repo["name"][: -len("-releases")]

    if rec["android"]:
        rec["screens"] = score_screens(tree)
        if not rec["homepage"]:
            has_docs = "docs/index.html" in paths
            has_pages_wf = any(re.match(r"\.github/workflows/.*pages.*\.ya?ml$", p) for p in paths)
            if has_docs or has_pages_wf:
                rec["homepage"] = f"https://{owner}.github.io/{repo['name']}/"
    return rec


def existing_apps() -> list[dict]:
    apps = []
    for path in sorted(APPS_DIR.glob("*/app.yaml")):
        app = load_yaml(path)
        pkg = None
        rel_path = RELEASES_DIR / f"{app['slug']}.json"
        if rel_path.exists():
            pkg = load_json(rel_path).get("package")
        apps.append({
            "slug": app["slug"],
            "name": app.get("name", ""),
            "source": ((app.get("source") or {}).get("repo") or "").lower(),
            "release": ((app.get("release") or {}).get("repo") or "").lower(),
            "package": pkg,
        })
    return apps


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("android", "").replace("releases", "").replace("app", ""))


def match_slug(rec: dict, apps: list[dict]) -> tuple[str | None, str | None]:
    repo = rec["repo"].lower()
    for a in apps:
        if repo in (a["source"], a["release"]):
            return a["slug"], "repo"
    pkg = None
    manifest = (rec.get("latest_release") or {}).get("manifest") or {}
    pkg = manifest.get("package") or manifest.get("applicationId")
    if pkg:
        for a in apps:
            if a["package"] == pkg:
                return a["slug"], "package"
    n = norm(rec["name"])
    for a in apps:
        if n and (n == norm(a["slug"]) or n == norm(a["name"])):
            return a["slug"], "name"
    return None, None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner", action="append", required=True, help="GitHub user or org (repeatable)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8")

    apps = existing_apps()
    records: list[dict] = []
    skipped: list[dict] = []
    for owner in args.owner:
        repos = gh_json([
            "repo", "list", owner, "--limit", "500", "--json",
            "name,isPrivate,isArchived,isFork,pushedAt,url,description,homepageUrl",
        ])
        keep = []
        for r in repos:
            if r.get("isArchived"):
                skipped.append({"repo": f"{owner}/{r['name']}", "why": "archived"})
            elif r.get("isFork"):
                skipped.append({"repo": f"{owner}/{r['name']}", "why": "fork"})
            else:
                keep.append(r)
        eprint(f"{owner}: {len(repos)} repos, inspecting {len(keep)} (skipped {len(repos) - len(keep)} archived/forks)")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            records += list(pool.map(lambda r: inspect_repo(owner, r), keep))

    android = [r for r in records if r["android"] or r.get("access") == "no access"]
    for r in android:
        slug, how = match_slug(r, apps)
        r["slug"] = slug
        r["matched_by"] = how
        r["candidate"] = slug is None and r["android"] and r["has_release"]

    # Known apps whose repos discovery could not see.
    seen = {r["repo"].lower() for r in records}
    missing = []
    for a in apps:
        for key in ("source", "release"):
            if a[key] and a[key] not in seen:
                missing.append({"slug": a["slug"], "repo": a[key], "access": "no access or not found"})

    android.sort(key=lambda r: (r["slug"] is None, r["slug"] or "", r["repo"]))
    out = {
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "owners": args.owner,
        "repos_inspected": len(records),
        "android": android,
        "missing": missing,
        "skipped": skipped,
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")

    # Human table on stderr.
    eprint("")
    eprint(f"{'repo':38} {'vis':7} {'slug':24} {'release':12} {'apks':38} screens")
    for r in android:
        rel = r.get("latest_release") or {}
        apks = ", ".join(f"{a['abi']} {a['size'] / 1e6:.1f}MB" for a in rel.get("apks", [])) or "-"
        tag = rel.get("tag") or ("no access" if r.get("access") != "ok" else "-")
        slug = r["slug"] or ("CANDIDATE" if r.get("candidate") else "-")
        eprint(f"{r['repo']:38} {r['visibility']:7} {slug:24} {tag:12} {apks[:38]:38} {len(r.get('screens', []))}")
    for m in missing:
        eprint(f"{m['repo']:38} {'?':7} {m['slug']:24} {'no access':12}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

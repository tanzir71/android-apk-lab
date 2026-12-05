#!/usr/bin/env python3
"""Refresh data/releases/<slug>.json from each app's GitHub Releases.

Spec: handoff/05-data-and-pipeline.md.

    python tools/ingest.py --all            # every app
    python tools/ingest.py --slug rosid     # one app
    python tools/ingest.py --all --force    # re-read versions already recorded

For each app it finds the newest release on `release.repo` (or the committed
`legacy_apk`), downloads the APK assets, checks them against any published
checksums, reads the facts and runs the gates. A gate failure leaves that
app's file untouched and makes the run exit non-zero.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apk import ApkError, ApkFacts, extract, file_sha256, read_icon  # noqa: E402
from common import (  # noqa: E402
    APPS_DIR, DATA_DIR, RELEASES_DIR, ROOT, SITE_DIR, GhError, eprint, gh_api, gh_bin, load_json, load_site_config, load_yaml,
    dump_json,
)

ABI_ORDER = ["arm64-v8a", "armeabi-v7a", "x86_64", "x86", "universal"]
DEFAULT_ABI = "arm64-v8a"
SCREEN_WIDTHS = (720, 360)
ICON_SIZE = 128
UA = "apk-lab-ingest"


class GateError(Exception):
    """A release failed a gate: the app's data is not updated."""


# ------------------------------------------------------------------ release lookup


def newest_release(repo: str) -> dict | None:
    try:
        return gh_api(f"repos/{repo}/releases/latest")
    except GhError as exc:
        if exc.status != 404:
            raise
    try:
        rels = gh_api(f"repos/{repo}/releases?per_page=10") or []
    except GhError as exc:
        if exc.status == 404:
            return None
        raise
    rels = [r for r in rels if not r.get("draft")]
    rels.sort(key=lambda r: r.get("published_at") or "", reverse=True)
    return rels[0] if rels else None


def pick_assets(release: dict, patterns: dict | None) -> list[tuple[str, dict]]:
    """[(abi_hint, asset)] using app.yaml asset_patterns; first match per ABI wins."""
    apks = [a for a in release.get("assets", []) if a["name"].lower().endswith(".apk")]
    picked: list[tuple[str, dict]] = []
    used: set[str] = set()
    if patterns:
        # Specific ABIs first so a catch-all universal pattern can't steal a split.
        for abi in sorted(patterns, key=lambda a: ABI_ORDER.index(a) if a in ABI_ORDER else 99):
            for a in apks:
                if a["name"] not in used and fnmatch.fnmatch(a["name"], patterns[abi]):
                    picked.append((abi, a))
                    used.add(a["name"])
                    break
    else:
        picked = [("unknown", a) for a in apks]
    return picked


def published_checksums(release: dict, repo: str) -> tuple[dict, dict]:
    """({asset name: sha256}, latest.json manifest or {}) from the release's own files."""
    sums: dict[str, str] = {}
    manifest: dict = {}
    for a in release.get("assets", []):
        name = a["name"]
        if not (name.endswith(".sha256") or name.upper() == "SHA256SUMS" or name == "latest.json"):
            continue
        raw = download_bytes(a, repo)
        text = raw.decode("utf-8", "replace")
        if name == "latest.json":
            manifest = json.loads(text)
            for item in manifest.get("apks", []):
                sums[item.get("file") or item["url"].rsplit("/", 1)[-1]] = item["sha256"].lower()
            if manifest.get("file") and manifest.get("sha256"):
                sums[manifest["file"]] = manifest["sha256"].lower()
            continue
        for line in text.splitlines():
            m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(\S+)?", line.strip())
            if m:
                target = m.group(2) or name[: -len(".sha256")]
                sums[Path(target).name] = m.group(1).lower()
    return sums, manifest


# ------------------------------------------------------------------ downloads


def download_bytes(asset: dict, repo: str) -> bytes:
    req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except Exception:  # noqa: BLE001 - private repos need the API
        return gh_api(f"repos/{repo}/releases/assets/{asset['id']}", accept="application/octet-stream", raw=True)


def download_asset(asset: dict, repo: str, dest: Path) -> Path:
    """Stream an APK asset to dest, checking Content-Length and the asset size."""
    if dest.exists() and dest.stat().st_size == asset["size"]:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
            length = resp.headers.get("Content-Length")
            if length is not None and int(length) != asset["size"]:
                raise GateError(f"{asset['name']}: Content-Length {length} != release size {asset['size']}")
            shutil.copyfileobj(resp, fh, 1 << 20)
    except GateError:
        raise
    except Exception as exc:  # noqa: BLE001 - fall back to the API (private repos)
        eprint(f"  direct download failed ({exc}); using gh api")
        with open(tmp, "wb") as fh:
            proc = subprocess.run(
                [gh_bin(), "api", f"repos/{repo}/releases/assets/{asset['id']}", "-H", "Accept: application/octet-stream"],
                stdout=fh, stderr=subprocess.PIPE,
            )
        if proc.returncode != 0:
            raise GateError(f"{asset['name']}: download failed: {proc.stderr.decode('utf-8', 'replace')[:300]}") from exc
    if tmp.stat().st_size != asset["size"]:
        raise GateError(f"{asset['name']}: downloaded {tmp.stat().st_size} bytes, release says {asset['size']}")
    tmp.replace(dest)
    return dest


# ------------------------------------------------------------------ facts -> record


def version_record(arts: list[tuple[ApkFacts, str, str]], meta: dict) -> dict:
    """Merge per-artifact facts into one version entry. arts: (facts, url, name)."""
    first = arts[0][0]
    for facts, _, name in arts[1:]:
        # Split APKs usually add an ABI offset to versionCode, so only the
        # package and version name must agree.
        for attr in ("package", "version"):
            if getattr(facts, attr) != getattr(first, attr):
                raise GateError(f"{name}: {attr} {getattr(facts, attr)} differs from {getattr(first, attr)} in the same release")
        if [s.sha256 for s in facts.signers] != [s.sha256 for s in first.signers]:
            raise GateError(f"{name}: signed by a different key from the other files in the same release")
        if set(facts.permissions) != set(first.permissions):
            raise GateError(f"{name}: permissions differ from the other files in the same release")
    artifacts = []
    for facts, url, name in arts:
        artifacts.append({
            "abi": facts.abi,
            "name": name,
            "url": url,
            "bytes": facts.bytes,
            "sha256": facts.sha256,
            "versionCode": facts.version_code,
            "native_abis": facts.native_abis,
        })
    artifacts.sort(key=lambda a: ABI_ORDER.index(a["abi"]) if a["abi"] in ABI_ORDER else 99)
    universal = next((f for f, _, _ in arts if f.abi == "universal"), None)
    all_abis = sorted({abi for f, _, _ in arts for abi in f.native_abis}, key=lambda a: ABI_ORDER.index(a) if a in ABI_ORDER else 99)
    # The version's build number is the one of the file most people download.
    by_abi = {a["abi"]: a["versionCode"] for a in artifacts}
    version_code = by_abi.get(DEFAULT_ABI) or by_abi.get("universal") or max(by_abi.values())
    return {
        "version": first.version,
        "versionCode": version_code,
        "tag": meta.get("tag"),
        "published_at": meta.get("published_at"),
        "release_url": meta.get("release_url"),
        "notes_md": (meta.get("notes_md") or "").strip(),
        "label": first.label,
        "minSdk": first.min_sdk,
        "targetSdk": first.target_sdk,
        "artifacts": artifacts,
        "native_abis": all_abis,
        "abis_in_universal": universal.native_lib_mb_by_abi if universal else None,
        "signers": [s.as_dict() for s in first.signers],
        "schemes": first.schemes,
        "permissions": first.permissions,
        "app_private_permissions": first.app_private_permissions,
        "internet": first.internet,
        "attestation": meta.get("attestation"),
        "source": meta["source"],
        "extracted_with": first.backend,
    }


def run_gates(app: dict, rec: dict, existing: dict | None, perm_labels: dict, *, is_history: bool, allow_internet: bool) -> None:
    slug = app["slug"]
    signer = app["signer"]
    pins = set(signer["sha256"])
    if is_history:
        pins |= {p["sha256"] for p in signer.get("previous", [])}
    problems = []
    for s in rec["signers"]:
        if s["sha256"] not in pins:
            problems.append(
                f"signer {s['sha256']} ({s['subject']}) is not pinned in apps/{slug}/app.yaml signer.sha256. "
                "If this key change is deliberate, add it there."
            )
        elif s["debug"] and not signer.get("debug_ok") and s["sha256"] in signer["sha256"]:
            problems.append(f"signed with an Android debug key ({s['sha256']}) but signer.debug_ok is false")
    if existing:
        if existing.get("package") and existing["package"] != rec["_package"]:
            problems.append(f"package changed from {existing['package']} to {rec['_package']}")
        if not is_history:
            newest = max((v["versionCode"] for v in existing.get("versions", [])), default=0)
            if rec["versionCode"] <= newest:
                problems.append(f"versionCode {rec['versionCode']} is not higher than the newest recorded ({newest})")
            had_internet = any(v.get("internet") for v in existing.get("versions", []))
            if rec["internet"] and not had_internet and existing.get("versions") and not allow_internet:
                problems.append("INTERNET is newly requested by an app that never had it (re-run with --allow-new-internet if intended)")
    unknown = [p for p in rec["permissions"] if p not in perm_labels]
    if unknown:
        problems.append("permissions missing from data/permissions.yaml: " + ", ".join(unknown))
    if not is_history:
        notes = app.get("permission_notes") or {}
        need = [p for p in rec["permissions"] if perm_labels.get(p, {}).get("level") in ("runtime", "special") and p not in notes]
        if need:
            problems.append(f"runtime or special permissions without a note in apps/{slug}/app.yaml permission_notes: " + ", ".join(need))
    if problems:
        raise GateError("\n    ".join(problems))


# ------------------------------------------------------------------ screens and icons


def fetch_file(repo: str, path: str, ref: str | None) -> bytes:
    site = load_site_config()
    if repo.lower() == site["repo"].lower():
        local = ROOT / path
        if local.exists():
            return local.read_bytes()
    q = f"?ref={ref}" if ref else ""
    return gh_api(f"repos/{repo}/contents/{path}{q}", accept="application/vnd.github.raw", raw=True)


def write_webp(img, dest: Path, width: int) -> tuple[int, int]:
    from PIL import Image

    im = img.convert("RGB") if img.mode not in ("RGB", "RGBA") else img
    if im.width > width:
        h = round(im.height * width / im.width)
        im = im.resize((width, h), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "WEBP", quality=82, method=6)
    return im.width, im.height


def ingest_screens(app: dict, release_tag: str | None) -> list[dict]:
    from PIL import Image

    slug = app["slug"]
    out_dir = SITE_DIR / "static" / "screens" / slug
    if out_dir.exists():
        shutil.rmtree(out_dir)
    result = []
    own = {r.lower() for r in ((app.get("source") or {}).get("repo"), (app.get("release") or {}).get("repo")) if r}
    for i, item in enumerate(app.get("screens") or [], 1):
        ref = item.get("ref") or (release_tag if item["repo"].lower() in own else None)
        try:
            raw = fetch_file(item["repo"], item["path"], ref)
        except GhError as exc:
            if ref and exc.status == 404:
                raw = fetch_file(item["repo"], item["path"], None)
                ref = None
            else:
                raise GateError(f"screen {item['repo']}/{item['path']}@{ref}: {exc}") from exc
        img = Image.open(io.BytesIO(raw))
        img.load()
        stem = re.sub(r"[^a-z0-9]+", "-", Path(item["path"]).stem.lower()).strip("-")
        files = {}
        size = None
        # Never upscale: a narrow source gets one file at its own width.
        widths = [w for w in SCREEN_WIDTHS if w < img.width] or [img.width]
        if img.width < SCREEN_WIDTHS[0] and img.width not in widths:
            widths.insert(0, img.width)
        for w in sorted(set(widths), reverse=True):
            rel = f"screens/{slug}/{i:02d}-{stem}-{w}.webp"
            got = write_webp(img, SITE_DIR / "static" / rel, w)
            files[str(got[0])] = rel
            if size is None:
                size = got
        result.append({
            "path": item["path"], "repo": item["repo"], "ref": ref,
            "files": files, "width": size[0], "height": size[1],
        })
    return result


def ingest_icon(app: dict, facts: ApkFacts) -> str | None:
    from PIL import Image

    slug = app["slug"]
    dest = SITE_DIR / "static" / "icons" / f"{slug}.webp"
    custom = APPS_DIR / slug / "icon.png"
    raw = custom.read_bytes() if custom.exists() else read_icon(facts.path, facts.icon_paths)
    if raw is None:
        if dest.exists():
            dest.unlink()
        return None
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    img = img.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "WEBP", quality=90, method=6)
    return f"icons/{slug}.webp"


def attestation_for(repo: str, sha256: str) -> dict | None:
    try:
        res = gh_api(f"repos/{repo}/attestations/sha256:{sha256}")
    except GhError:
        return None
    if res and res.get("attestations"):
        return {"kind": "github", "repo": repo, "subject_sha256": sha256}
    return None


def git_date(path: str) -> str | None:
    proc = subprocess.run(
        ["git", "log", "--diff-filter=A", "--format=%cI", "--", path], cwd=ROOT, capture_output=True, text=True
    )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if not lines:
        return None
    return dt.datetime.fromisoformat(lines[-1]).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ per app


def ingest_app(app: dict, args, perm_labels: dict, site: dict) -> bool:
    slug = app["slug"]
    out_path = RELEASES_DIR / f"{slug}.json"
    existing = load_json(out_path) if out_path.exists() else None
    data = dict(existing) if existing else {"slug": slug, "package": None, "label": None, "versions": []}
    data.setdefault("versions", [])
    rel_cfg = app.get("release") or {}
    cache = Path(args.cache)
    changed = False
    newest_facts: ApkFacts | None = None
    newest_tag = None

    jobs = []  # (kind, payload)
    legacy = rel_cfg.get("legacy_apk")
    if legacy and (ROOT / legacy).exists():
        jobs.append(("legacy", legacy))
    if rel_cfg.get("repo"):
        rel = newest_release(rel_cfg["repo"])
        if rel:
            jobs.append(("release", rel))
        else:
            eprint(f"  {rel_cfg['repo']}: no release yet")

    for kind, payload in jobs:
        if kind == "legacy":
            path = ROOT / payload
            sha = file_sha256(path)
            seen = any(a["sha256"] == sha for v in data["versions"] for a in v["artifacts"])
            if seen and not args.force:
                eprint(f"  legacy {payload}: already recorded")
                continue
            facts = extract(path, backend=args.backend)
            url = site["base_url"] + payload
            meta = {
                "tag": None, "published_at": git_date(payload), "release_url": None,
                "notes_md": "First public build, kept in the APK Lab repository.", "source": "legacy-copy",
            }
            rec = version_record([(facts, url, Path(payload).name)], meta)
            is_history = bool(rel_cfg.get("repo"))  # a newer release replaces it
        else:
            rel = payload
            tag = rel["tag_name"]
            if any(v.get("tag") == tag for v in data["versions"]) and not args.force:
                eprint(f"  {rel_cfg['repo']} {tag}: already recorded")
                newest_tag = tag
                continue
            picked = pick_assets(rel, rel_cfg.get("asset_patterns"))
            if not picked:
                raise GateError(f"{rel_cfg['repo']} {tag}: no APK asset matches asset_patterns")
            sums, manifest = published_checksums(rel, rel_cfg["repo"])
            arts = []
            for _abi, asset in picked:
                dest = cache / slug / tag / asset["name"]
                cached = dest.exists() and dest.stat().st_size == asset["size"]
                eprint(f"  {'cached' if cached else 'downloading'} {asset['name']} ({asset['size'] / 1e6:.1f} MB)")
                download_asset(asset, rel_cfg["repo"], dest)
                facts = extract(dest, backend=args.backend)
                want = sums.get(asset["name"])
                if want and want != facts.sha256:
                    raise GateError(f"{asset['name']}: sha256 {facts.sha256} does not match the published {want}")
                arts.append((facts, asset["browser_download_url"], asset["name"]))
            if manifest:
                cert = (manifest.get("cert_sha256") or "").lower().replace(":", "")
                if cert and cert not in {s.sha256 for s in arts[0][0].signers}:
                    raise GateError(f"latest.json cert_sha256 {cert} does not match the APK signer")
                vc = manifest.get("versionCode")
                if vc is not None and int(vc) != arts[0][0].version_code:
                    raise GateError(f"latest.json versionCode {vc} does not match the APK ({arts[0][0].version_code})")
            meta = {
                "tag": tag, "published_at": rel.get("published_at"), "release_url": rel.get("html_url"),
                "notes_md": rel.get("body") or "", "source": "github-release",
                "attestation": attestation_for(rel_cfg["repo"], arts[0][0].sha256),
            }
            rec = version_record(arts, meta)
            facts = arts[0][0]
            is_history = False
            newest_tag = tag
        rec["_package"] = facts.package
        others = {"versions": [v for v in data["versions"] if v["versionCode"] != rec["versionCode"] or v.get("tag") != rec["tag"]],
                  "package": data.get("package")}
        run_gates(app, rec, others if others["versions"] else None, perm_labels, is_history=is_history, allow_internet=args.allow_new_internet)
        rec.pop("_package")
        data["versions"] = [v for v in others["versions"]] + [rec]
        data["package"] = facts.package
        changed = True
        if not is_history:
            newest_facts = facts
        eprint(f"  ok {facts.package} {rec['version']} ({rec['versionCode']}) signer {rec['signers'][0]['sha256'][:16]}…")

    data["versions"].sort(key=lambda v: v["versionCode"], reverse=True)
    if data["versions"]:
        data["label"] = data["versions"][0]["label"]

    if args.screens and (changed or args.force or "screens" not in data):
        data["screens"] = ingest_screens(app, newest_tag)
        changed = True
    if newest_facts is not None or (args.force and data["versions"]):
        facts = newest_facts
        if facts is None:
            # Re-read the newest file for its icon.
            v = data["versions"][0]
            if v["source"] == "legacy-copy":
                facts = extract(ROOT / rel_cfg["legacy_apk"], backend=args.backend)
        if facts is not None:
            data["icon"] = ingest_icon(app, facts)
            changed = True
    data.setdefault("icon", None)

    if changed:
        ordered = {k: data.get(k) for k in ("slug", "package", "label", "icon", "screens", "versions")}
        dump_json(ordered, out_path)
        eprint(f"  wrote {out_path.relative_to(ROOT)}")
    return changed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true")
    g.add_argument("--slug", action="append")
    ap.add_argument("--force", action="store_true", help="re-read versions that are already recorded")
    ap.add_argument("--no-screens", dest="screens", action="store_false")
    ap.add_argument("--backend", choices=["build-tools", "androguard"], default=None)
    ap.add_argument("--cache", default=str(ROOT / ".cache" / "apks"), help="where downloaded APKs are kept")
    ap.add_argument("--allow-new-internet", action="store_true")
    ap.add_argument("--summary", help="write a Markdown change summary here (for the ingest PR)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    site = load_site_config()
    perm_labels = load_yaml(DATA_DIR / "permissions.yaml")
    apps = [load_yaml(p) for p in sorted(APPS_DIR.glob("*/app.yaml"))]
    if args.slug:
        apps = [a for a in apps if a["slug"] in args.slug]
        missing = set(args.slug) - {a["slug"] for a in apps}
        if missing:
            eprint(f"unknown slug(s): {', '.join(sorted(missing))}")
            return 2

    before = {a["slug"]: load_json(RELEASES_DIR / f"{a['slug']}.json") for a in apps if (RELEASES_DIR / f"{a['slug']}.json").exists()}
    failures = []
    for app in apps:
        eprint(f"{app['slug']}:")
        try:
            ingest_app(app, args, perm_labels, site)
        except (GateError, ApkError, GhError) as exc:
            failures.append((app["slug"], str(exc)))
            eprint(f"  GATE FAILED: {exc}")

    if args.summary:
        from ingest_summary import summarize

        after = {a["slug"]: load_json(RELEASES_DIR / f"{a['slug']}.json") for a in apps if (RELEASES_DIR / f"{a['slug']}.json").exists()}
        Path(args.summary).write_text(summarize(before, after, failures), encoding="utf-8")

    if failures:
        eprint("")
        eprint(f"{len(failures)} app(s) failed a gate:")
        for slug, msg in failures:
            eprint(f"- {slug}: {msg}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

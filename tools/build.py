#!/usr/bin/env python3
"""Render apps/*/app.yaml + data/ into _site/. No network access.

    python tools/build.py              # writes _site/
    python tools/build.py --out DIR

Spec: handoff/04-pages.md and handoff/05-data-and-pipeline.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

import jsonschema
import markdown as md
import segno
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model as M  # noqa: E402
from common import APPS_DIR, DATA_DIR, OUT_DIR, RELEASES_DIR, ROOT, SCHEMA_DIR, SITE_DIR, load_json, load_yaml  # noqa: E402

STATUS_LABEL = {"stable": "Stable", "beta": "Beta", "experimental": "Experimental", "legacy": "Legacy"}
CATEGORY = {
    "money": "FinanceApplication", "people": "BusinessApplication", "safety": "UtilitiesApplication",
    "home-lab": "UtilitiesApplication", "devices": "UtilitiesApplication", "memory": "LifestyleApplication",
    "documents": "BusinessApplication", "voice": "UtilitiesApplication", "server": "DeveloperApplication",
    "community": "SocialNetworkingApplication", "care": "HealthApplication", "health": "HealthApplication",
}
JS_FILES = ["site.js", "catalog.js", "verify.js", "device.js", "abi.js", "install.js"]
CSS_BUNDLES = ["base", "home", "app", "install", "pages"]   # base.css also carries tokens.css
PAGE_CSS = {"home": ["home"], "app": ["app"], "install": ["install"], "kitchen": ["home", "app", "install", "pages"]}


class BuildError(Exception):
    pass


# --------------------------------------------------------------------------- load


def load_all() -> dict:
    site = load_yaml(ROOT / "site.yaml")
    app_schema = load_json(SCHEMA_DIR / "app.schema.json")
    rel_schema = load_json(SCHEMA_DIR / "release.schema.json")
    labels = load_yaml(DATA_DIR / "permissions.yaml")
    rules = load_yaml(DATA_DIR / "rules.yaml")
    routes = load_yaml(DATA_DIR / "routes.yaml")
    apps, releases, raw_yaml = [], {}, {}
    for path in sorted(APPS_DIR.glob("*/app.yaml")):
        app = load_yaml(path)
        try:
            jsonschema.validate(app, app_schema)
        except jsonschema.ValidationError as exc:
            raise BuildError(f"{path.relative_to(ROOT)}: {exc.message} at {'/'.join(map(str, exc.absolute_path))}") from exc
        if app["slug"] != path.parent.name:
            raise BuildError(f"{path.relative_to(ROOT)}: slug {app['slug']} must match its folder")
        rel_path = RELEASES_DIR / f"{app['slug']}.json"
        if not rel_path.exists():
            raise BuildError(f"{rel_path.relative_to(ROOT)} is missing; run tools/ingest.py --slug {app['slug']}")
        rel = load_json(rel_path)
        try:
            jsonschema.validate(rel, rel_schema)
        except jsonschema.ValidationError as exc:
            raise BuildError(f"{rel_path.relative_to(ROOT)}: {exc.message}") from exc
        apps.append(app)
        releases[app["slug"]] = rel
        raw_yaml[app["slug"]] = path.read_text(encoding="utf-8")
    return {"site": site, "labels": labels, "rules": rules, "routes": routes, "apps": apps, "releases": releases, "raw_yaml": raw_yaml}


# --------------------------------------------------------------------------- context


def rules_ctx(rules: list[dict]) -> dict:
    by = M.rule_by_id(rules)
    dv = by["dev-verification"]
    gs = M.parse_ym(dv["regions"]["global_start"])
    last = max(M.parse_ym(r["last_checked"]) for r in rules)
    return {
        "by": by,
        "global_start_year": gs.year,
        "global_start": gs.strftime("%B %Y"),
        "last_checked": last,
        "last_checked_short": f"{last.day} {last.strftime('%b %Y')}",
        "last_checked_long": f"{last.day} {last.strftime('%B %Y')}",
        "register_by": M.parse_ym(dv["register_by"]),
    }


def subject_display(signer: dict) -> str:
    f = signer.get("subject_fields") or {}
    parts = []
    if f.get("CN"):
        parts.append(f"CN={f['CN']}")
    if f.get("O"):
        parts.append(f"O={f['O']}")
    place = ", ".join(x for x in (f.get("L"), f.get("C")) if x)
    if place:
        parts.append(place)
    return " · ".join(parts) or signer["subject"]


def changes_line(notes: str) -> str:
    text = re.sub(r"[#*_`>\[\]]", "", notes or "").strip()
    for line in text.splitlines():
        line = line.strip(" -•").strip()
        if not line or line.lower().startswith(("what's new", "what is new", "english", "pocket server 2", "memoryos v2", "rosid 2")):
            continue
        line = re.sub(r"\(https?://\S+\)", "", line)
        return line if len(line) <= 90 else line[:87].rsplit(" ", 1)[0] + "…"
    return "–"


def app_context(app: dict, rel: dict, data: dict, rc: dict) -> dict:
    site, labels = data["site"], data["labels"]
    rules = rc["by"]
    default_abi = site["default_abi"]
    v = rel["versions"][0]
    exp = M.exposure(app, v, data["rules"])
    job_label = site["jobs"][app["job"]]
    arts = []
    for a in v["artifacts"]:
        arts.append({**a, "abi_label": M.ABI_LABEL.get(a["abi"], a["abi"]), "size": M.short_mb(a["bytes"]), "size_exact": M.mb(a["bytes"])})
    raw_default = M.default_artifact(v, default_abi)
    default = next(x for x in arts if x["abi"] == raw_default["abi"])
    by_abi = M.artifacts_by_abi(v)
    universal = by_abi.get("universal")
    was = universal if universal and default["abi"] != "universal" else None
    signer = v["signers"][0]
    base = site["base_url"]
    page_url = f"{base}{app['slug']}/"
    obt = M.obtainium_links({**app, "_owner": site["owner"]}, rel["package"], default["url"])
    routes = M.routes_for(app, v, exp, data["routes"], site["features"])
    previous = (app["signer"].get("previous") or [])
    reinstall = None
    if previous:
        old = previous[-1]
        reinstall = {"new_version": v["version"], "old_version": old["until_version"]}
    screens = []
    for i, s in enumerate(rel.get("screens") or []):
        cap = (app.get("screens") or [])[i]["caption"] if i < len(app.get("screens") or []) else ""
        files = sorted(((int(w), f) for w, f in s["files"].items()), reverse=True)
        screens.append({"src": files[0][1], "srcset": [(f, w) for w, f in files], "w": s["width"], "h": s["height"], "caption": cap})
    perms = M.permission_rows(app, v, labels, rules, exp)
    ctx = {"global_start_year": rc["global_start_year"]}
    efp_perms = exp["efp"]["perms"]
    efp_kind = "read SMS" if any(p in M.SMS_PERMS for p in efp_perms) else "read notifications"
    headsup = None
    rs = exp["restricted-settings"]
    rs_sentence = None
    if rs["applies"]:
        rs_sentence = f"After installing, Android {M.restricted_min_android(rs['perms'])} and later also ask you to allow restricted settings."
    if exp["efp"]["applies"]:
        headsup = {"title": "Why Obtainium comes first",
                   "text": f"Play Protect can block browser installs of apps that {efp_kind}." + (f" {rs_sentence}" if rs_sentence else "")}
    elif rs["applies"]:
        headsup = {"title": "Expect an extra step",
                   "text": f"Android {M.restricted_min_android(rs['perms'])} and later lock {M.restricted_what(rs['perms'])} for apps from outside a store until you allow restricted settings in App info."}
    native = v.get("native_abis") or []
    issues = (app.get("links") or {}).get("issues") or site["issues_url"]
    source_repo = (app.get("source") or {}).get("repo")
    hist = []
    for ver in rel["versions"]:
        vb = M.artifacts_by_abi(ver)
        d = M.default_artifact(ver, default_abi)
        hist.append({
            **ver,
            "changes": changes_line(ver.get("notes_md", "")),
            "default_size": M.short_mb(d["bytes"]) if d["abi"] != "universal" else "–",
            "universal_size": M.mb(vb["universal"]["bytes"]) if "universal" in vb else "–",
            "signer_short": M.short_fp(ver["signers"][0]["sha256"]),
            "provenance": "Attested" if ver.get("attestation") else ("Built before CI" if ver["source"] == "legacy-copy" else "Not attested"),
        })
    reach = M.reach_chips(v, labels)
    install_steps = install_plan(app, exp)
    return {
        "slug": app["slug"], "name": app["name"], "job": app["job"], "job_label": job_label,
        "status": app["status"], "status_label": STATUS_LABEL[app["status"]], "legacy": app["status"] == "legacy",
        "summary": app["summary"], "short": app.get("short") or app["summary"], "description": app["description"],
        "features": app["features"], "caveat": app.get("caveat"),
        "package": rel["package"], "label": rel["label"], "icon": rel.get("icon"), "initials": M.initials(app["name"]),
        "screens": screens, "v": v, "versions": hist, "artifacts": arts, "default": default, "was": was,
        "multi_abi": len(arts) > 1, "has_armv7": "armeabi-v7a" in by_abi,
        "size_default": M.short_mb(default["bytes"]), "size_was": M.mb(was["bytes"]) if was else None,
        "split_estimate": M.split_estimate(v, default_abi),
        "signer": signer, "signer_subject": subject_display(signer), "signer_fp": M.colon_hex(signer["sha256"]),
        "signer_until": signer["not_after"][:4], "debug": signer["debug"],
        "internet": v["internet"], "perms": perms, "uses": M.uses_of(v["permissions"], labels),
        "chips": M.catalog_chips(app, v, job_label),
        "exposure": exp, "routes": routes, "primary": routes[0] if not app["status"] == "legacy" else None,
        "obtainium": obt, "app_rules": M.app_rules(app, v, exp, rules, ctx),
        "readiness": M.readiness(app, v, rel["package"]), "sideload_checks": M.sideload_checks(exp, v),
        "registration": app["google_registration"], "headsup": headsup, "reinstall": reinstall,
        "registration_chip": dict(rules["dev-verification"]["app_chip"][app["google_registration"]["status"]], dot=True),
        "min_android": M.android_name(v["minSdk"]), "target_android": M.android_name(v["targetSdk"]),
        "native_abis": native, "schemes": v.get("schemes") or signer.get("schemes", []),
        "source_repo": source_repo, "source_public": (app.get("source") or {}).get("public", False),
        "license": (app.get("source") or {}).get("license"),
        "release_repo": (app.get("release") or {}).get("repo"),
        "landing": (app.get("links") or {}).get("landing"), "issues": issues,
        "page_url": page_url, "updated": v.get("published_at") or "",
        "efp_kind": efp_kind, "reach": reach, "install_steps": install_steps,
        "restricted": rs, "restricted_min": M.restricted_min_android(rs["perms"]) if rs["perms"] else None,
        "restricted_what": M.restricted_what(rs["perms"]),
        "featured": app.get("featured", False),
        "sms_perm_words": sms_words(v["permissions"]),
    }


def sms_words(perms: list[str]) -> str:
    parts = []
    if {"android.permission.READ_SMS", "android.permission.RECEIVE_SMS", "android.permission.SEND_SMS"} & set(perms):
        parts.append("SMS")
    if "android.permission.READ_CALL_LOG" in perms:
        parts.append("call log")
    if "android.permission.READ_CONTACTS" in perms:
        parts.append("contacts")
    if "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE" in perms:
        parts.append("notification access")
    if len(parts) > 1:
        return ", ".join(parts[:-1]) + " and " + parts[-1]
    return parts[0] if parts else "the permissions it needs"


def install_plan(app: dict, exp: dict) -> list[dict]:
    """Steps of /<slug>/install/: id, numbered flag and when it shows."""
    steps = [{"id": "route", "numbered": True, "when": "always"}]
    steps.append({"id": "blocked", "numbered": True, "when": "efp" if exp["efp"]["applies"] else "samsung"})
    if exp["restricted-settings"]["applies"] or exp["restricted-settings"]["maybe"]:
        steps.append({"id": "restricted", "numbered": True, "when": "always"})
    if exp["dev-verification"]["applies"]:
        steps.append({"id": "verification", "numbered": False, "when": "always"})
    steps.append({"id": "check", "numbered": True, "when": "always"})
    return steps


def home_routes(data: dict, rc: dict) -> list[dict]:
    """Route cards on the home page: rows evaluated from rules.yaml per route."""
    by = rc["by"]
    dv, efp = by["dev-verification"], by["efp"]
    out = []
    feats = data["site"]["features"]
    for r in data["routes"]:
        if r["id"] == "fdroid" and not feats.get("fdroid"):
            continue
        if r["id"] == "usb" and not feats.get("usb"):
            continue
        if r["id"] in dv.get("exempt_routes", []):
            gdc = {"text": "Not applied (ADB)", "tone": "ok"}
        else:
            gdc = {"text": dv["chip_label"].format(global_start_year=rc["global_start_year"]), "tone": "warn"}
        if r["id"] in efp["affected_routes"]:
            blk = efp["route_chip"]["affected"]
        elif r["id"] == "usb":
            blk = efp["route_chip"]["usb"]
        else:
            blk = efp["route_chip"]["other"]
        chip = r.get("chip")
        if r["id"] == "obtainium":
            chip = {"text": "Recommended", "tone": "accent"}
        out.append({**r, "letter": "ABCD"[len(out)],
                    "description": r["description"].format(abi_label=M.ABI_LABEL[data["site"]["default_abi"]]),
                    "chip": chip, "rows": [("Updates", r["updates"]), ("Setup", r["setup"]), (dv["short"], gdc), (efp["short"], blk)]})
    return out


def timeline(rc: dict, today: dt.date) -> list[dict]:
    out = []
    for item in rc["by"]["dev-verification"].get("timeline", []):
        raw = item["date"]
        d = M.parse_ym(raw)
        month_only = item.get("month_only") or bool(re.fullmatch(r"\d{4}-\d{2}", str(raw)))
        label = d.strftime("%b %Y") if month_only else f"{d.day} {d.strftime('%b %Y')}"
        if d > today:
            chip = {"text": "Next", "tone": "warn"}
        elif item.get("ongoing"):
            chip = {"text": "Live", "tone": "ok"}
        else:
            chip = {"text": "Done", "tone": "neutral"}
        out.append({"label": label, "iso": d.isoformat(), "text": item["text"], "chip": chip})
    return out


def builders_ctx(apps: list[dict], rc: dict, data: dict) -> dict:
    n = len(apps)
    release_keys = sum(1 for a in apps if a["readiness"]["release_key"])
    registered = sum(1 for a in apps if a["readiness"]["registered"])
    example = [a for a in apps if a["package"].startswith("com.example.")]
    no_split = [a for a in apps if not a["readiness"]["splits"] and a["split_estimate"]]
    tiles = []
    tiles.append({
        "chip": {"text": "Fix first", "tone": "risk"} if release_keys < n else {"text": "Done", "tone": "ok"},
        "big": f"{release_keys} of {n}", "label": "on a release key",
        "text": (f"{M.number_word(n - release_keys)} {'is' if n - release_keys == 1 else 'are'} signed with an Android debug key. "
                 "That key can't be registered safely or recovered if the build machine is lost.") if release_keys < n
        else "Every app is signed with its own release key.",
    })
    rb = rc["register_by"]
    tiles.append({
        "chip": {"text": f"Before {rb.strftime('%b %Y')}", "tone": "warn"} if registered < n else {"text": "Done", "tone": "ok"},
        "big": f"{registered} of {n}", "label": "registered with Google",
        "text": f"Global checks start {rc['global_start']}. Google suggests registering by {rb.strftime('%B %Y')}.",
    })
    if no_split:
        uni = sum(a["was"]["bytes"] if a["was"] else a["default"]["bytes"] for a in no_split)
        est = sum(a["split_estimate"] for a in no_split)
        pct = round((1 - est / uni) * 100)
        ex = no_split[0]
        tiles.append({
            "chip": {"text": "Easy win", "tone": "warn"}, "big": f"~{pct}%", "label": "smaller downloads",
            "text": f"{M.number_word(len(no_split))} of {n} ship one APK with every CPU type. Split per ABI: "
                    f"{M.short_mb(ex['default']['bytes'])} becomes about {M.short_mb(ex['split_estimate'])}.",
        })
    tiles.append({
        "chip": {"text": "Before registering", "tone": "warn"} if example else {"text": "Done", "tone": "ok"},
        "big": str(len(example)), "label": "package name to change" if len(example) == 1 else "package names to change",
        "text": (", ".join(a["package"] for a in example) + (" is" if len(example) == 1 else " are")
                 + " the Flutter template default and likely to collide.") if example else "Every package name is unique to its app.",
    })
    failing_checks = sorted({k for a in apps for k in a["readiness"]["failing"]})
    return {"tiles": tiles, "k": len(failing_checks), "n": n}


KIND = {
    "install_gate": ("Install gate", "warn"), "install_block": ("Can block installs", "risk"),
    "post_install_step": ("Extra step", "warn"), "runtime_behaviour": ("Changes behaviour", "neutral"),
}


def short_perm(p: str) -> str:
    return p.rsplit(".", 1)[-1]


def rules_page(data: dict, apps: list[dict]) -> list[dict]:
    out = []
    for r in data["rules"]:
        cond = r.get("applies_when") or {}
        device = "device_brand" in cond or "user_setting" in cond
        if cond.get("always"):
            who = "Every app on certified Android phones"
            if cond.get("unless_registered"):
                who += ", unless its package name and signing key are registered with Google"
            if r.get("exempt_routes"):
                who += ". Installs over USB (adb) are exempt"
        elif "device_brand" in cond:
            who = f"{cond['device_brand'].capitalize()} phones, where it is on by default on newer models"
        elif "user_setting" in cond:
            who = "Phones where the owner turned Advanced Protection on"
        else:
            parts = []
            if "target_sdk_at_least" in cond:
                parts.append(f"target API {cond['target_sdk_at_least']} or later")
            if "any_permission" in cond:
                names = [short_perm(x) for x in cond["any_permission"]]
                parts.append("declare " + (", ".join(names[:-1]) + " or " + names[-1] if len(names) > 1 else names[0]))
            who = "Apps that " + " and ".join(parts)
            if cond.get("maybe_permission"):
                who += f"; possibly also {', '.join(short_perm(x) for x in cond['maybe_permission'])} (unconfirmed)"
        touches = []
        if not device:
            for a in sorted(apps, key=lambda x: x["name"]):
                e = a["exposure"].get(r["id"], {})
                if e.get("applies") or e.get("maybe"):
                    touches.append({"slug": a["slug"], "name": a["name"], "maybe": bool(e.get("maybe"))})
        label, tone = KIND.get(r.get("kind"), ("Rule", "neutral"))
        out.append({
            "id": r["id"], "title": r["title"], "kind_label": label, "kind_tone": tone,
            "summary": r.get("summary") or r.get("detail") or r.get("note") or "",
            "who": who + ".", "user_fix": (r.get("user_fix") or "").strip(), "unconfirmed": r.get("unconfirmed"),
            "device": device, "touches": touches, "sources": r.get("sources", []), "last_checked": r["last_checked"],
        })
    return out


def filter_css(job_filters: list[dict], uses_filters: list[dict], status_filters: list[dict]) -> Markup:
    """No-JS catalog filtering: each filter link targets an empty anchor before the list."""
    pre = ".catalog:not(.is-js)>"
    targets = [("no-internet", '[data-internet="no"]')]
    targets += [(f"job-{f['key']}", f'[data-job="{f["key"]}"]') for f in job_filters]
    targets += [(f"uses-{f['key']}", f'[data-uses~="{f["key"]}"]') for f in uses_filters if f["count"]]
    targets += [(f"status-{f['key']}", f'[data-status="{f["key"]}"]') for f in status_filters if f["count"]]
    hide = ",".join(f"{pre}#{t}:target~.catalog__list .app-item:not({keep})" for t, keep in targets)
    rail = ",".join(f'{pre}#{t}:target~.rail a[href="#{t}"]' for t, _ in targets)
    chips = ",".join(f'{pre}#{t}:target~.catalog__list .chip-scroller a[href="#{t}"]' for t, _ in targets)
    css = (f"{hide}{{display:none}}"
           f"{rail}{{background:var(--sunken);color:var(--ink);font-weight:500}}"
           f"{chips}{{background:var(--night);border-color:var(--night);color:var(--on-night)}}"
           f"{pre}#no-internet:target~.rail .switch{{background:var(--ok)}}"
           f"{pre}#no-internet:target~.rail .switch::after{{transform:translateX(14px)}}")
    return Markup(css)


def decisions(path: Path) -> list[dict]:
    text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S)
    out = []
    for chunk in re.split(r"^## ", text, flags=re.M)[1:]:
        title, _, body = chunk.partition("\n")
        out.append({"title": title.strip(), "html": Markup(md.markdown(body.strip()))})
    return out


def yaml_hl(text: str) -> Markup:
    """Escape YAML and dim comments for the code sample."""
    lines = []
    for line in text.rstrip("\n").splitlines():
        m = re.search(r"(^|\s)(#.*)$", line)
        if m and line[:m.start(2)].count("'") % 2 == 0 and line[:m.start(2)].count('"') % 2 == 0:
            lines.append(html.escape(line[:m.start(2)]) + f'<span class="c">{html.escape(m.group(2))}</span>')
        else:
            lines.append(html.escape(line))
    return Markup("\n".join(lines))


# --------------------------------------------------------------------------- outputs


def apps_json(apps: list[dict], site: dict) -> list[dict]:
    out = []
    for a in apps:
        v = a["v"]
        out.append({
            "slug": a["slug"], "name": a["name"], "package": a["package"], "status": a["status"], "job": a["job"],
            "summary": a["summary"], "page_url": a["page_url"],
            "routes": [r["id"] for r in a["routes"]],
            "recommended_route": next((r["id"] for r in a["routes"] if r["recommended"]), None),
            "obtainium": a["obtainium"]["add"],
            "version": {
                "version": v["version"], "versionCode": v["versionCode"], "tag": v.get("tag"),
                "published_at": v.get("published_at"), "release_url": v.get("release_url"),
                "artifacts": [{"abi": x["abi"], "url": x["url"], "bytes": x["bytes"], "sha256": x["sha256"]} for x in v["artifacts"]],
                "minSdk": v["minSdk"], "targetSdk": v["targetSdk"],
            },
            "history": [
                {"version": h["version"], "versionCode": h["versionCode"],
                 "artifacts": [{"abi": x["abi"], "url": x["url"], "bytes": x["bytes"], "sha256": x["sha256"]} for x in h["artifacts"]],
                 "signers": [s["sha256"] for s in h["signers"]]}
                for h in a["versions"][1:]
            ],
            "signers": [{"sha256": s["sha256"], "subject": s["subject"], "debug": s["debug"], "not_after": s["not_after"]} for s in v["signers"]],
            "permissions": v["permissions"], "internet": v["internet"], "minSdk": v["minSdk"],
            "exposure": {k: e["applies"] for k, e in a["exposure"].items()},
            "google_registration": a["registration"]["status"],
        })
    return out


def feed_json(apps: list[dict], site: dict) -> dict:
    items = []
    for a in apps:
        for ver in a["versions"]:
            items.append({
                "id": f"{site['base_url']}{a['slug']}/#v{ver['version']}-{ver['versionCode']}",
                "url": ver.get("release_url") or a["page_url"],
                "external_url": a["page_url"],
                "title": f"{a['name']} {ver['version']}",
                "content_text": (ver.get("notes_md") or "").strip() or f"{a['name']} {ver['version']}",
                "date_published": ver.get("published_at") or "2026-01-01T00:00:00Z",
                "tags": [a["job"], a["status"]],
                "attachments": [
                    {"url": x["url"], "mime_type": "application/vnd.android.package-archive", "size_in_bytes": x["bytes"],
                     "title": f"{a['name']} {ver['version']} {M.ABI_LABEL.get(x['abi'], x['abi'])}"}
                    for x in ver["artifacts"]
                ],
                "_apk_lab": {
                    "package": a["package"], "versionCode": ver["versionCode"],
                    "signer_sha256": [s["sha256"] for s in ver["signers"]],
                    "artifacts": [{"abi": x["abi"], "sha256": x["sha256"]} for x in ver["artifacts"]],
                },
            })
    items.sort(key=lambda i: i["date_published"], reverse=True)
    return {
        "version": "https://jsonfeed.org/version/1.1",
        "title": "APK Lab releases",
        "home_page_url": site["base_url"],
        "feed_url": f"{site['base_url']}feed.json",
        "description": "Every release of the apps in APK Lab, with signer and checksums.",
        "authors": [{"name": site["author"]["name"], "url": site["author"]["url"]}],
        "language": "en",
        "items": items,
    }


def llms_txt(apps: list[dict], site: dict) -> str:
    lines = [
        "# APK Lab",
        "",
        "> Small Android utilities by Tanzir Rahman, distributed outside Google Play. Every release lists its signer, "
        "permissions and checksums, read from the APK itself.",
        "",
        f"Base URL: {site['base_url']}",
        f"Machine-readable catalog: {site['base_url']}apps.json",
        f"Release feed (JSON Feed 1.1): {site['base_url']}feed.json",
        f"Author: {site['author']['name']}, {site['author']['url']}",
        "",
        "## Apps",
        "",
    ]
    for a in apps:
        d = a["default"]
        lines.append(
            f"- [{a['name']}]({a['page_url']}): {a['summary']} Package {a['package']}, version {a['v']['version']} "
            f"(build {a['v']['versionCode']}). Signer SHA-256 {a['signer']['sha256']}. "
            f"Download ({M.ABI_LABEL[d['abi']]}): {d['url']} SHA-256 {d['sha256']}. Details: {a['page_url']}llms.md"
        )
    lines += ["", "## Notes", "",
              "- Verify the signing certificate, not only the file hash. Every future version of an app carries the same certificate.",
              f"- Install help per app: {site['base_url']}<slug>/install/", ""]
    return "\n".join(lines)


def llms_md(a: dict, site: dict) -> str:
    v = a["v"]
    out = [f"# {a['name']}", "", f"> {a['summary']}", "", a["description"], "",
           f"- Page: {a['page_url']}", f"- Package: `{a['package']}`", f"- Version: {v['version']} (build {v['versionCode']})",
           f"- Status: {a['status_label']}", f"- Runs on: Android {a['min_android']} (API {v['minSdk']}) or newer",
           f"- Internet permission: {'yes' if v['internet'] else 'no'}",
           f"- Signer: {a['signer']['subject']}", f"- Signer SHA-256: `{a['signer']['sha256']}`"]
    if a["debug"]:
        out.append("- Signed with an Android debug key.")
    out += ["", "## Downloads", ""]
    for x in v["artifacts"]:
        out.append(f"- {M.ABI_LABEL[x['abi']]}, {M.mb(x['bytes'])}: {x['url']}  ")
        out.append(f"  SHA-256 `{x['sha256']}`")
    out += ["", "## Permissions", ""]
    for level in ("runtime", "special", "install"):
        for p in a["perms"][level]:
            out.append(f"- {p['label']} (`{p['short']}`)" + (f": {p['why']}" if p["why"] else ""))
    if a["legacy"]:
        out += ["", "## Install", "", "Legacy build kept for existing users. No install guide.", ""]
    else:
        out += ["", "## Install", "", f"Recommended: {a['routes'][0]['name']}. Step by step: {a['page_url']}install/", ""]
    return "\n".join(out)


def sitemap(urls: list[tuple[str, str]]) -> str:
    rows = "\n".join(f"  <url><loc>{html.escape(u)}</loc><lastmod>{d}</lastmod></url>" for u, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}\n</urlset>\n'


def app_jsonld(a: dict, site: dict) -> dict:
    v = a["v"]
    return {
        "@context": "https://schema.org", "@type": "SoftwareApplication",
        "name": a["name"], "description": a["description"], "url": a["page_url"],
        "operatingSystem": f"Android {a['min_android']} or newer", "applicationCategory": CATEGORY.get(a["job"], "UtilitiesApplication"),
        "softwareVersion": v["version"], "downloadUrl": a["default"]["url"], "fileSize": M.mb(a["default"]["bytes"]),
        "permissions": ", ".join(p.rsplit(".", 1)[-1] for p in v["permissions"]),
        "processorRequirements": ", ".join(a["native_abis"]) or "any",
        "datePublished": (v.get("published_at") or "")[:10] or None,
        "author": {"@type": "Person", "name": site["author"]["name"], "url": site["author"]["url"]},
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "identifier": a["package"],
    }


def home_jsonld(apps: list[dict], site: dict) -> dict:
    return {
        "@context": "https://schema.org", "@type": "CollectionPage", "name": "APK Lab", "url": site["base_url"],
        "description": "Small Android tools you can check before you install.",
        "mainEntity": {"@type": "ItemList", "numberOfItems": len(apps), "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": a["page_url"], "name": a["name"]} for i, a in enumerate(apps)
        ]},
    }


def qr_svg(url: str) -> Markup:
    qr = segno.make(url, error="m")
    svg = qr.svg_inline(scale=1, border=0, dark="#111214", light="#FCFCFA", omitsize=True)
    svg = svg.replace("<svg ", '<svg role="img" aria-label="QR code for this page" ', 1)
    return Markup(svg)


# --------------------------------------------------------------------------- render


def minify_css(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s+", " ", css)
    css = re.sub(r"\s*([{}:;,>])\s*", r"\1", css)
    css = css.replace(";}", "}")
    return css.strip() + "\n"


def make_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(SITE_DIR / "templates")), autoescape=True, undefined=StrictUndefined,
        trim_blocks=True, lstrip_blocks=True,
    )
    env.filters["mb"] = M.mb
    env.filters["short_mb"] = M.short_mb
    env.filters["colon"] = M.colon_hex
    env.filters["short_fp"] = M.short_fp
    env.filters["words"] = M.number_word
    env.filters["tojson_safe"] = lambda o: Markup(json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    env.filters["md"] = lambda s: Markup(md.markdown(s or "", extensions=["extra"]))
    env.filters["yaml_hl"] = yaml_hl
    env.filters["date_dmy"] = lambda s: (lambda d: f"{d.day} {d.strftime('%b %Y')}")(dt.date.fromisoformat(str(s)[:10])) if s else "–"
    return env


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def build(out: Path) -> dict:
    data = load_all()
    site = data["site"]
    rc = rules_ctx(data["rules"])
    today = rc["last_checked"]
    apps = [app_context(a, data["releases"][a["slug"]], data, rc) for a in data["apps"]]
    by_slug = {a["slug"]: a for a in apps}
    # Catalog order: smallest default download first (the default sort).
    apps.sort(key=lambda a: a["default"]["bytes"])
    featured = by_slug.get(site.get("featured_app")) or apps[0]

    base_path = urlparse(site["base_url"]).path or "/"
    region = site["region"]
    dv = rc["by"]["dev-verification"]
    state = dv["regions"].get("status", {}).get(region, "enforced" if region in dv["regions"]["enforced"] else "not_enforced")
    fmt = {"country": site["countries"].get(region, region), "global_start": rc["global_start"]}
    strip = dv["strip"][state].format(**fmt)
    strip_short = dv.get("strip_short", dv["strip"])[state].format(**fmt)

    # Filters with live counts.
    jobs = {}
    for a in apps:
        jobs.setdefault(a["job"], 0)
        jobs[a["job"]] += 1
    job_filters = [{"key": k, "label": site["jobs"][k], "count": c} for k, c in sorted(jobs.items(), key=lambda kv: (-kv[1], site["jobs"][kv[0]]))]
    uses_filters = [{"key": key, "label": label, "count": sum(1 for a in apps if key in a["uses"])} for key, label, _ in M.USES]
    status_filters = [{"key": k, "label": v, "count": sum(1 for a in apps if a["status"] == k)} for k, v in STATUS_LABEL.items()]
    no_internet = sum(1 for a in apps if not a["internet"])

    env = make_env()
    css_dir = SITE_DIR / "static/css"
    css = {b: minify_css(((css_dir / "tokens.css").read_text(encoding="utf-8") if b == "base" else "")
                         + (css_dir / f"{b}.css").read_text(encoding="utf-8")) for b in CSS_BUNDLES}
    routes_home = home_routes(data, rc)
    common = {
        "site": site, "rc": rc, "strip": strip, "strip_short": strip_short, "apps": apps, "n": len(apps), "featured": featured,
        "routes_home": routes_home, "build_date": today.isoformat(), "M": M, "base_path": base_path,
        "fdroid": site["features"].get("fdroid"), "usb": site["features"].get("usb"),
    }

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pages: list[tuple[str, str]] = []

    def render(tpl: str, rel: str, depth: int, **ctx) -> None:
        root = "./" if depth == 0 else "../" * depth
        if ctx.pop("absolute_root", False):
            root = base_path
        canonical = site["base_url"] + rel
        styles = ["base"] + PAGE_CSS.get(ctx["page"], ["pages"])
        text = env.get_template(tpl).render(**common, **ctx, root=root, canonical=canonical, styles=styles)
        write(out / rel / "index.html" if not rel.endswith(".html") else out / rel, text)
        if ctx.get("in_sitemap", True):
            pages.append((canonical, ctx.get("lastmod", today.isoformat())))

    render("home.j2", "", 0, page="home", title="APK Lab: small Android tools you can check before you install",
           description=f"{len(apps)} single-purpose Android apps distributed outside Google Play, each with its signer, permissions and install routes read from the APK.",
           job_filters=job_filters, uses_filters=uses_filters, status_filters=status_filters, no_internet=no_internet,
           filter_css=filter_css(job_filters, uses_filters, status_filters),
           timeline=timeline(rc, today), yaml_sample=data["raw_yaml"][featured["slug"]], jsonld=home_jsonld(apps, site),
           scripts=["site.js", "verify.js", "catalog.js"])
    for a in apps:
        lastmod = (a["updated"] or today.isoformat())[:10]
        render("app.j2", f"{a['slug']}/", 1, page="app", a=a, title=f"{a['name']}: {a['summary']}",
               description=a["description"][:300], jsonld=app_jsonld(a, site), qr=qr_svg(a["page_url"]),
               scripts=["site.js", "device.js", "abi.js"], lastmod=lastmod)
        if not a["legacy"]:  # legacy builds get no install guide (no primary CTA either)
            render("install.j2", f"{a['slug']}/install/", 2, page="install", a=a, title=f"Install {a['name']} · APK Lab",
                   description=f"Step-by-step install guide for {a['name']}, computed from its permissions and Android's current rules.",
                   scripts=["site.js", "device.js", "install.js"], lastmod=lastmod, jsonld=None)
        write(out / a["slug"] / "llms.md", llms_md(a, site))
        write(out / a["slug"] / "llms.txt", llms_md(a, site))  # old crawler URL
    render("verify.j2", "verify/", 1, page="verify", title="Verify a download · APK Lab",
           description="Check an APK's SHA-256 and signing certificate in your browser against every build listed in APK Lab.",
           scripts=["site.js", "verify.js"], jsonld=None)
    render("rules.j2", "rules/", 1, page="rules", title="Android rules for apps from outside Play · APK Lab",
           description="Developer verification, Play Protect fraud protection, restricted settings and other Android rules, and which apps they touch.",
           timeline=timeline(rc, today), rules_page=rules_page(data, apps), scripts=["site.js"], jsonld=None)
    bctx = builders_ctx(apps, rc, data)
    render("builders.j2", "builders/", 1, page="builders", title="Builders · release readiness · APK Lab",
           description="Release readiness for every app in APK Lab, the pipeline that builds the catalog and the app.yaml data model.",
           b=bctx, decisions=decisions(SITE_DIR / "content" / "builders.md"),
           scripts=["site.js"], jsonld=None)
    if site["features"].get("usb"):
        render("usb.j2", "usb/", 1, page="usb", title="Install over USB · APK Lab",
               description="Install any APK Lab app from a computer with adb, which skips the checks that block browser installs.",
               scripts=["site.js"], jsonld=None)
    if site["features"].get("kitchen"):
        render("kitchen.j2", "_kitchen/", 1, page="kitchen", title="Components · APK Lab", description="Component kitchen.",
               timeline=timeline(rc, today), scripts=["site.js", "verify.js"], jsonld=None, in_sitemap=False)
    render("404.j2", "404.html", 0, page="404", title="Not found · APK Lab", description="This page isn't here.",
           scripts=["site.js"], jsonld=None, in_sitemap=False, absolute_root=True)

    # Static files.
    for name, text in css.items():
        write(out / f"static/css/{name}.css", text)
    (out / "static/js").mkdir(parents=True, exist_ok=True)
    for name in JS_FILES:
        shutil.copy2(SITE_DIR / "static/js" / name, out / "static/js" / name)
    for sub in ("fonts", "screens", "icons"):
        src = SITE_DIR / "static" / sub
        if src.exists():
            shutil.copytree(src, out / "static" / sub)
    # Legacy asset URLs (/<slug>/assets/<file>) keep resolving (decision D6).
    for a in data["apps"]:
        legacy = (a.get("release") or {}).get("legacy_apk")
        if legacy:
            src_dir = (ROOT / legacy).parent
            for f in src_dir.iterdir():
                if f.is_file():
                    dest = out / f.relative_to(ROOT)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)

    # Machine outputs.
    write(out / "apps.json", json.dumps(apps_json(apps, site), indent=1, ensure_ascii=False) + "\n")
    write(out / "feed.json", json.dumps(feed_json(apps, site), indent=1, ensure_ascii=False) + "\n")
    write(out / "llms.txt", llms_txt(apps, site))
    write(out / "sitemap.xml", sitemap(pages))
    write(out / "robots.txt", f"User-agent: *\nAllow: /\nDisallow: {base_path}_kitchen/\n\nSitemap: {site['base_url']}sitemap.xml\n")
    write(out / ".nojekyll", "")
    return {"pages": len(pages), "apps": len(apps)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(OUT_DIR))
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        res = build(Path(args.out))
    except BuildError as exc:
        print(f"build failed: {exc}", file=sys.stderr)
        return 1
    print(f"built {res['pages']} pages for {res['apps']} apps into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

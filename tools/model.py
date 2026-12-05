"""Computed fields for the site (handoff/05-data-and-pipeline.md, "Computed fields").

Everything here is derived from app.yaml + data/releases + data/*.yaml, so the
pages never carry a hand-typed fact. Unit-tested in tests/test_model.py.
"""
from __future__ import annotations

import datetime as dt
import re
from urllib.parse import quote

ABI_LABEL = {"arm64-v8a": "arm64", "armeabi-v7a": "armv7", "x86_64": "x86_64", "x86": "x86", "universal": "Universal"}
ABI_ORDER = ["arm64-v8a", "armeabi-v7a", "x86_64", "x86", "universal"]
ANDROID_NAMES = {
    21: "5.0", 22: "5.1", 23: "6.0", 24: "7.0", 25: "7.1", 26: "8.0", 27: "8.1", 28: "9", 29: "10",
    30: "11", 31: "12", 32: "12L", 33: "13", 34: "14", 35: "15", 36: "16", 37: "17",
}
SMS_PERMS = {"android.permission.READ_SMS", "android.permission.RECEIVE_SMS", "android.permission.SEND_SMS"}
NUMBER_WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven",
                "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen", "Twenty"]

# Catalog "Uses" filter: label and test on the permission set.
USES = [
    ("sms", "SMS", lambda p, g: "sms" in g),
    ("location", "Location", lambda p, g: "location" in g),
    ("bluetooth", "Bluetooth", lambda p, g: any(x.startswith("android.permission.BLUETOOTH") for x in p)),
    ("contacts-calls", "Contacts or calls", lambda p, g: bool({"contacts", "calls"} & g)),
    ("microphone", "Microphone", lambda p, g: "microphone" in g),
    ("camera", "Camera", lambda p, g: "camera" in g),
    ("notifications", "Notification access", lambda p, g: "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE" in p),
]

# Sensitivity order for the catalog chips; first match wins (tone, text).
SENSITIVE = [
    (lambda p: "android.permission.BIND_ACCESSIBILITY_SERVICE" in p, "warn", "Accessibility access"),
    (lambda p: "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE" in p, "warn", "Notification access"),
    (lambda p: {"android.permission.READ_SMS", "android.permission.READ_CALL_LOG"} <= p, "warn", "Reads SMS and call log"),
    (lambda p: "android.permission.READ_SMS" in p, "warn", "Reads SMS"),
    (lambda p: "android.permission.RECEIVE_SMS" in p, "warn", "Reads incoming SMS"),
    (lambda p: "android.permission.READ_CALL_LOG" in p, "warn", "Reads call log"),
    (lambda p: "android.permission.ACCESS_BACKGROUND_LOCATION" in p, "warn", "Background location"),
    (lambda p: "android.permission.SEND_SMS" in p, "warn", "Sends SMS"),
    (lambda p: "android.permission.RECORD_AUDIO" in p, "warn", "Microphone"),
    (lambda p: "android.permission.READ_CONTACTS" in p, "warn", "Reads contacts"),
    (lambda p: "android.permission.ACCESS_FINE_LOCATION" in p, "warn", "Precise location"),
    (lambda p: "android.permission.READ_CALENDAR" in p, "warn", "Calendar"),
    (lambda p: "android.permission.ACCESS_COARSE_LOCATION" in p, "warn", "Approximate location"),
    (lambda p: "android.permission.CAMERA" in p, "neutral", "Camera"),
    (lambda p: any(x.startswith("android.permission.BLUETOOTH") for x in p), "neutral", "Bluetooth"),
    (lambda p: "android.permission.ACCESS_LOCAL_NETWORK" in p, "neutral", "Local network"),
    (lambda p: "android.permission.INTERNET" in p, "neutral", "Internet"),
]

# "Not requested" strip: sensitive groups an app doesn't touch.
NOT_REQUESTED = [
    ("Internet", lambda p, g: "android.permission.INTERNET" not in p),
    ("SMS", lambda p, g: "sms" not in g),
    ("Contacts", lambda p, g: "contacts" not in g),
    ("Location", lambda p, g: "location" not in g),
    ("Camera", lambda p, g: "camera" not in g),
    ("Microphone", lambda p, g: "microphone" not in g),
    ("Phone and call log", lambda p, g: not ({"calls", "phone"} & g)),
    ("Calendar", lambda p, g: "calendar" not in g),
    ("Notification access", lambda p, g: "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE" not in p),
]

# What an app "can reach" in plain words (install step 5), by permission group.
REACH = [
    ("sms", "SMS"), ("calls", "Call log"), ("contacts", "Contacts"), ("phone", "Phone number"),
    ("location", "Location"), ("microphone", "Microphone"), ("camera", "Camera"), ("calendar", "Calendar"),
    ("media", "Photos and files"), ("nearby", "Nearby devices"), ("notifications", "Notifications"),
]


def android_name(sdk: int) -> str:
    return ANDROID_NAMES.get(sdk, f"API {sdk}")


def mb(n: int | float | None, digits: int | None = None) -> str:
    """'18 MB' for whole-ish sizes over 10 MB, else one decimal ('2.9 MB', '51.8 MB')."""
    if n is None:
        return "–"
    v = n / 1e6
    if digits is None:
        digits = 1
    return f"{v:.{digits}f} MB"


def short_mb(n: int | float) -> str:
    v = n / 1e6
    return f"{v:.0f} MB" if v >= 10 else f"{v:.1f} MB"


def colon_hex(h: str) -> str:
    return ":".join(h[i:i + 2] for i in range(0, len(h), 2)).upper()


def short_fp(h: str) -> str:
    c = colon_hex(h)
    return f"{c[:5]} … {c[-5:]}"


def number_word(n: int) -> str:
    return NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else str(n)


def parse_ym(value) -> dt.date:
    if isinstance(value, dt.date):
        return value
    s = str(value)
    if re.fullmatch(r"\d{4}-\d{2}", s):
        return dt.date(int(s[:4]), int(s[5:7]), 1)
    return dt.date.fromisoformat(s)


def month_year(value) -> str:
    d = parse_ym(value)
    return d.strftime("%B %Y")


def day_month_year(value) -> str:
    d = parse_ym(value)
    return f"{d.day} {d.strftime('%b %Y')}"


def initials(name: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", name)
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    w = words[0] if words else name
    caps = re.findall(r"[A-Z]", w)
    if len(caps) >= 2:
        return (caps[0] + caps[1]).upper()
    return w[:2].upper()


# --------------------------------------------------------------------- rules


def rule_by_id(rules: list[dict]) -> dict:
    return {r["id"]: r for r in rules}


def exposure(app: dict, version: dict, rules: list[dict]) -> dict:
    """{rule_id: {"applies": bool, "maybe": bool, "perms": [...]}} for app-level rules.

    Device rules (brand, user setting) are evaluated in the browser.
    """
    perms = set(version["permissions"])
    reg = (app.get("google_registration") or {}).get("status", "not_registered")
    out = {}
    for r in rules:
        cond = r.get("applies_when") or {}
        if "device_brand" in cond or "user_setting" in cond:
            continue
        applies, maybe, hits = True, False, []
        if cond.get("always"):
            applies = True
        if cond.get("unless_registered") and reg == "registered":
            applies = False
        if "any_permission" in cond:
            hits = sorted(perms & set(cond["any_permission"]))
            if not hits:
                applies = False
                mhits = sorted(perms & set(cond.get("maybe_permission", [])))
                if mhits:
                    maybe, hits = True, mhits
        if "target_sdk_at_least" in cond and version["targetSdk"] < cond["target_sdk_at_least"]:
            applies = False
        out[r["id"]] = {"applies": applies, "maybe": maybe and not applies, "perms": hits}
    return out


def restricted_min_android(perms: list[str]) -> int:
    return 15 if any(p in SMS_PERMS for p in perms) else 13


# --------------------------------------------------------------------- routes


def routes_for(app: dict, version: dict, exp: dict, route_defs: list[dict], features: dict) -> list[dict]:
    """Ordered install routes per decision D8."""
    defs = {r["id"]: r for r in route_defs}
    efp = exp.get("efp", {}).get("applies", False)
    order = ["obtainium", "fdroid", "direct", "usb"] if efp else ["direct", "obtainium", "fdroid", "usb"]
    out = []
    for rid in order:
        if rid == "fdroid" and not features.get("fdroid"):
            continue
        if rid == "usb" and not features.get("usb"):
            continue
        d = dict(defs[rid])
        d["recommended"] = (rid == "obtainium") if efp else (rid == "direct")
        d["may_block"] = efp and rid == "direct"
        out.append(d)
    return out


def obtainium_links(app: dict, package: str, default_url: str) -> dict:
    repo = (app.get("release") or {}).get("repo")
    source = f"https://github.com/{repo}" if repo else default_url
    cfg = {"id": package, "url": source, "author": app.get("_owner", "tanzir71"), "name": app["name"]}
    import json

    return {
        "add": f"obtainium://add/{source}",
        "app": "obtainium://app/" + quote(json.dumps(cfg, separators=(",", ":")), safe=""),
        "source": source,
        "github": bool(repo),
    }


# --------------------------------------------------------------------- chips


def groups_of(perms: list[str], labels: dict) -> set[str]:
    return {labels[p]["group"] for p in perms if p in labels}


def catalog_chips(app: dict, version: dict, job_label: str) -> list[dict]:
    perms = set(version["permissions"])
    chips = []
    if not version["internet"]:
        chips.append({"text": "No internet", "tone": "ok", "dot": True})
    for test, tone, text in SENSITIVE:
        if len(chips) >= 2:
            break
        if text == "Internet" and chips:
            continue
        if test(perms):
            chips.append({"text": text, "tone": tone, "dot": tone != "neutral"})
            perms = perms - _consumed(text)
    chips.append({"text": job_label, "tone": "neutral", "dot": False})
    return chips[:3]


def _consumed(text: str) -> set[str]:
    # Avoid two chips about the same thing ("Reads SMS" then "Sends SMS" is fine).
    return {
        "Reads SMS and call log": {"android.permission.READ_SMS", "android.permission.READ_CALL_LOG"},
        "Background location": {"android.permission.ACCESS_FINE_LOCATION", "android.permission.ACCESS_COARSE_LOCATION"},
        "Precise location": {"android.permission.ACCESS_COARSE_LOCATION"},
    }.get(text, set())


def uses_of(perms: list[str], labels: dict) -> list[str]:
    p, g = set(perms), groups_of(perms, labels)
    return [key for key, _, test in USES if test(p, g)]


# --------------------------------------------------------------------- permissions table


def permission_rows(app: dict, version: dict, labels: dict, rules: dict, exp: dict) -> dict:
    notes = app.get("permission_notes") or {}
    efp_perms = set(rules["efp"]["applies_when"]["any_permission"])
    rs = rules["restricted-settings"]["applies_when"]
    rs_perms, rs_maybe = set(rs["any_permission"]), set(rs.get("maybe_permission", []))
    rows = {"runtime": [], "special": [], "install": []}
    for p in version["permissions"]:
        meta = labels.get(p, {"label": p.rsplit(".", 1)[-1], "group": "other", "level": "install"})
        chips = []
        if p in rs_perms:
            chips.append({"text": rules["restricted-settings"]["perm_chip"]["text"].format(min=restricted_min_android([p])), "tone": "warn", "dot": True})
        elif p in rs_maybe:
            chips.append({"text": rules["restricted-settings"]["perm_chip_maybe"]["text"], "tone": "neutral", "dot": False})
        if p in efp_perms:
            chips.append({"text": rules["efp"]["perm_chip"]["text"], "tone": "warn", "dot": True})
        if p == "android.permission.SCHEDULE_EXACT_ALARM":
            chips.append({"text": rules["exact-alarms"]["perm_chip"]["text"], "tone": "neutral", "dot": False})
        if meta.get("note") and p != "android.permission.INTERNET":
            chips.append({"text": meta["note"], "tone": "neutral", "dot": False})
        level = meta.get("level", "install")
        level = "install" if level == "app_private" else level
        rows[level].append({
            "constant": p, "short": p.rsplit(".", 1)[-1], "label": meta["label"], "group": meta.get("group"),
            "why": notes.get(p), "chips": chips,
        })
    for k in rows:
        rows[k].sort(key=lambda r: (not r["chips"], r["label"]))
    p, g = set(version["permissions"]), groups_of(version["permissions"], labels)
    not_req = [label for label, test in NOT_REQUESTED if test(p, g)]
    return {**rows, "private": version.get("app_private_permissions", []), "not_requested": not_req}


def reach_chips(version: dict, labels: dict) -> list[dict]:
    g = groups_of(version["permissions"], labels)
    out = [{"text": text, "tone": "warn", "dot": True} for key, text in REACH if key in g]
    if not version["internet"]:
        out.append({"text": "No internet", "tone": "ok", "dot": True})
    return out


# --------------------------------------------------------------------- per-app rules table


def app_rules(app: dict, version: dict, exp: dict, rules: dict, ctx: dict) -> list[dict]:
    out = []
    reg = (app.get("google_registration") or {}).get("status", "not_registered")
    dv = rules["dev-verification"]
    out.append({
        "id": "dev-verification", "name": dv["title"],
        "text": dv["app_text"][reg].format(**ctx),
        "chip": dict(dv["app_chip"][reg], dot=dv["app_chip"][reg]["tone"] != "neutral"),
    })
    if exp["efp"]["applies"]:
        r = rules["efp"]
        perms = ", ".join(p.rsplit(".", 1)[-1] for p in exp["efp"]["perms"])
        out.append({"id": "efp", "name": "Play Protect fraud protection", "text": r["app_text"].format(perms=perms),
                    "chip": dict(r["app_chip"], dot=True)})
    rs = exp["restricted-settings"]
    if rs["applies"] or rs["maybe"]:
        r = rules["restricted-settings"]
        what = restricted_what(rs["perms"])
        text = (r["app_text"] if rs["applies"] else r["app_text_maybe"]).format(what=what)
        chip = {"text": f"Android {restricted_min_android(rs['perms'])}+", "tone": "warn", "dot": True} if rs["applies"] \
            else {"text": "May apply", "tone": "neutral", "dot": False}
        out.append({"id": "restricted-settings", "name": r["short"], "text": text, "chip": chip})
    for rid in ("otp-sms-hold", "local-network-permission", "exact-alarms"):
        if exp.get(rid, {}).get("applies"):
            r = rules[rid]
            out.append({"id": rid, "name": r["short"], "text": r["app_text"], "chip": dict(r["app_chip"], dot=False)})
    return out


def restricted_what(perms: list[str]) -> str:
    parts = []
    if any(p in SMS_PERMS for p in perms):
        parts.append("SMS access")
    if "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE" in perms:
        parts.append("notification access")
    if "android.permission.BIND_ACCESSIBILITY_SERVICE" in perms:
        parts.append("accessibility access")
    return " and ".join(parts) or "the permission"


def sideload_checks(exp: dict, version: dict) -> list[str]:
    """Rule names an app hits, for the Builders readiness table."""
    out = []
    if exp["efp"]["applies"]:
        perms = exp["efp"]["perms"]
        kind = "SMS" if any(p in SMS_PERMS for p in perms) else "Notification-access"
        out.append(f"{kind} install block")
    if exp["restricted-settings"]["applies"]:
        out.append("restricted settings")
    elif exp["restricted-settings"]["maybe"]:
        out.append("restricted settings (may)")
    if exp["otp-sms-hold"]["applies"]:
        out.append("Android 17 code hold")
    if exp["local-network-permission"]["applies"]:
        out.append("Android 17 local-network permission")
    if exp["exact-alarms"]["applies"]:
        out.append("exact alarms off by default")
    return out


# --------------------------------------------------------------------- sizes and readiness


def artifacts_by_abi(version: dict) -> dict:
    return {a["abi"]: a for a in version["artifacts"]}


def default_artifact(version: dict, default_abi: str) -> dict:
    arts = artifacts_by_abi(version)
    return arts.get(default_abi) or arts.get("universal") or version["artifacts"][0]


def split_estimate(version: dict, default_abi: str) -> int | None:
    """Estimated size of a default-ABI split when only a universal APK exists."""
    arts = artifacts_by_abi(version)
    if default_abi in arts or "universal" not in arts:
        return None
    libs = version.get("abis_in_universal") or {}
    if default_abi not in libs or len(libs) < 2:
        return None
    other = sum(v for k, v in libs.items() if k != default_abi)
    return int(arts["universal"]["bytes"] - other * 1e6)


def readiness(app: dict, version: dict, package: str) -> dict:
    debug = any(s["debug"] for s in version["signers"])
    reg = (app.get("google_registration") or {}).get("status")
    checks = {
        "release_key": not debug,
        "registered": reg == "registered",
        "splits": any(a["abi"] != "universal" for a in version["artifacts"]),
        "package_ok": not package.startswith("com.example."),
        "label_ok": norm_label(version.get("label", "")) == norm_label(app["name"]),
    }
    if not checks["release_key"] and not checks["package_ok"]:
        nxt = "Rename the package, then re-sign"
    elif not checks["release_key"]:
        nxt = "Re-sign with a release key"
    elif not checks["registered"] and reg != "not_planned":
        nxt = "Register package and key"
    elif not checks["splits"]:
        nxt = "Ship split APKs"
    elif not checks["package_ok"]:
        nxt = "Rename the package"
    elif not checks["label_ok"]:
        nxt = f"Fix the app label “{version.get('label')}”"
    else:
        nxt = "Nothing to fix"
    if nxt.startswith("Re-sign") and not checks["label_ok"]:
        nxt = f"Re-sign; fix the app label “{version.get('label')}”"
    return {**checks, "next_step": nxt, "failing": [k for k, v in checks.items() if not v]}


def norm_label(s: str) -> str:
    return re.sub(r"[\s_-]+", "", s or "").lower()

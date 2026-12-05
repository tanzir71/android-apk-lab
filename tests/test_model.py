"""Computed fields (tools/model.py) and page contexts (tools/build.py), on the real data."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build  # noqa: E402
import model as M  # noqa: E402


@pytest.fixture(scope="module")
def data():
    return build.load_all()


@pytest.fixture(scope="module")
def rc(data):
    return build.rules_ctx(data["rules"])


def ctx_for(data, rc, slug, **app_changes):
    app = copy.deepcopy(next(a for a in data["apps"] if a["slug"] == slug))
    app.update(app_changes)
    return build.app_context(app, data["releases"][slug], data, rc)


def all_ctx(data, rc, override=None):
    out = []
    for a in data["apps"]:
        a = copy.deepcopy(a)
        if override and a["slug"] in override:
            a.update(override[a["slug"]])
        out.append(build.app_context(a, data["releases"][a["slug"]], data, rc))
    return out


# --------------------------------------------------------------------- formatting


def test_sizes_and_fingerprints():
    assert M.short_mb(17_500_000) == "18 MB"
    assert M.short_mb(2_900_000) == "2.9 MB"
    assert M.mb(51_800_000) == "51.8 MB"
    fp = "46f3a33898fe91ef1b86972bb961ce0cab671e6e1d9c93e2ae377a867e69e9ad"
    assert M.colon_hex(fp).startswith("46:F3:A3:38")
    assert M.short_fp(fp) == "46:F3 … E9:AD"
    assert M.initials("Bengal Ledger") == "BL"
    assert M.initials("PocketCRM") == "PC"
    assert M.android_name(24) == "7.0"


# --------------------------------------------------------------------- rules and routes


def test_sms_reader_gets_obtainium_first_and_restricted_settings(data, rc):
    a = ctx_for(data, rc, "pocket-crm")
    assert a["exposure"]["efp"]["applies"]
    assert a["exposure"]["restricted-settings"]["applies"]
    assert [r["id"] for r in a["routes"]][0] == "obtainium"
    assert a["routes"][0]["recommended"]
    direct = next(r for r in a["routes"] if r["id"] == "direct")
    assert direct["may_block"]
    assert a["headsup"]["title"] == "Why Obtainium comes first"
    assert a["restricted_min"] == 15


def test_app_without_sms_gets_direct_first(data, rc):
    a = ctx_for(data, rc, "dayline")
    assert not a["exposure"]["efp"]["applies"]
    assert a["routes"][0]["id"] == "direct" and a["routes"][0]["recommended"]
    assert a["headsup"] is None


def test_install_steps_match_the_acceptance_list(data, rc):
    # PocketCRM: 1 route, 2 blocked, 3 restricted, 4 verification (if shown), 5 check.
    steps = [s["id"] for s in ctx_for(data, rc, "pocket-crm")["install_steps"]]
    assert steps == ["route", "blocked", "restricted", "verification", "check"]
    # Dayline: the blocked step only shows on Samsung, so visitors see 1, 4 and 5.
    day = ctx_for(data, rc, "dayline")["install_steps"]
    assert [s["id"] for s in day] == ["route", "blocked", "verification", "check"]
    assert next(s for s in day if s["id"] == "blocked")["when"] == "samsung"
    assert [s["id"] for s in day if s["when"] != "samsung"] == ["route", "verification", "check"]


def test_registered_app_skips_the_verification_step(data, rc):
    reg = {"status": "registered", "account": "x", "date": "2026-12-01"}
    a = ctx_for(data, rc, "pocket-crm", google_registration=reg)
    assert "verification" not in [s["id"] for s in a["install_steps"]]
    assert a["app_rules"][0]["chip"]["text"] == "Registered"


def test_send_sms_only_is_a_maybe_for_restricted_settings(data, rc):
    a = ctx_for(data, rc, "promiseqr")
    rs = a["exposure"]["restricted-settings"]
    assert not rs["applies"] and rs["maybe"]


# --------------------------------------------------------------------- chips and permissions


def test_catalog_chip_priority(data, rc):
    chips = ctx_for(data, rc, "bengal-ledger")["chips"]
    assert [c["text"] for c in chips] == ["No internet", "Reads SMS", "Money"]
    assert [c["tone"] for c in chips] == ["ok", "warn", "neutral"]
    assert len(ctx_for(data, rc, "harkara")["chips"]) <= 3


def test_permission_rows_carry_rule_chips(data, rc):
    perms = ctx_for(data, rc, "bengal-ledger")["perms"]
    read_sms = next(p for p in perms["runtime"] if p["short"] == "READ_SMS")
    texts = [c["text"] for c in read_sms["chips"]]
    assert "Restricted on Android 15+" in texts and "Play Protect checks this" in texts
    assert read_sms["why"]
    assert "Internet" in perms["not_requested"]


def test_every_permission_has_a_label(data):
    for rel in data["releases"].values():
        for v in rel["versions"]:
            for p in v["permissions"]:
                assert p in data["labels"], p


# --------------------------------------------------------------------- builders


def test_builders_tiles_follow_registration(data, rc):
    before = build.builders_ctx(all_ctx(data, rc), rc, data)
    reg_tile = next(t for t in before["tiles"] if t["label"] == "registered with Google")
    n = before["n"]
    assert reg_tile["big"] == f"0 of {n}"

    reg = {"status": "registered", "account": "x", "date": "2026-12-01"}
    apps = all_ctx(data, rc, {"dayline": {"google_registration": reg}})
    after = build.builders_ctx(apps, rc, data)
    reg_tile = next(t for t in after["tiles"] if t["label"] == "registered with Google")
    assert reg_tile["big"] == f"1 of {n}"
    day = next(a for a in apps if a["slug"] == "dayline")
    assert day["registration_chip"]["text"] == "Registered"
    assert day["readiness"]["registered"]


def test_readiness_next_step(data, rc):
    geo = ctx_for(data, rc, "sms-geolocate")["readiness"]
    assert geo["next_step"] == "Rename the package, then re-sign"
    crm = ctx_for(data, rc, "pocket-crm")["readiness"]
    assert crm["release_key"]


# --------------------------------------------------------------------- outputs


def test_feed_and_apps_json_shapes(data, rc):
    apps = all_ctx(data, rc)
    site = data["site"]
    feed = build.feed_json(apps, site)
    assert feed["version"] == "https://jsonfeed.org/version/1.1"
    assert all(i["id"].startswith(site["base_url"]) for i in feed["items"])
    aj = build.apps_json(apps, site)
    assert {a["slug"] for a in aj} == {a["slug"] for a in data["apps"]}
    crm = next(a for a in aj if a["slug"] == "pocket-crm")
    assert crm["recommended_route"] == "obtainium"
    assert crm["history"] and crm["history"][0]["signers"][0] != crm["signers"][0]["sha256"]


def test_build_writes_every_old_app_url(tmp_path):
    res = build.build(tmp_path / "site")
    assert res["apps"] >= 10
    for app_dir in (build.APPS_DIR).iterdir():
        if (app_dir / "app.yaml").exists():
            assert (tmp_path / "site" / app_dir.name / "index.html").exists()
    legacy = tmp_path / "site/bengal-ledger/assets/bengal-ledger.apk"
    assert legacy.exists()  # decision D6: /<slug>/assets/<file> keeps resolving

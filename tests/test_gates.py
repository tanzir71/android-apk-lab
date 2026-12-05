"""Ingest gates, exercised with a fake APK and a fake signer."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import ingest  # noqa: E402
from apk import ApkFacts, parse_cert, read_signing_block  # noqa: E402
from fakeapk import V2_ID, V3_ID, fake_apk, fake_cert  # noqa: E402

LABELS = {
    "android.permission.READ_SMS": {"label": "Read your SMS", "group": "sms", "level": "runtime"},
    "android.permission.INTERNET": {"label": "Internet", "group": "network", "level": "install"},
    "android.permission.WAKE_LOCK": {"label": "Keep awake", "group": "background", "level": "install"},
}


@pytest.fixture()
def signed(tmp_path):
    def make(cert: bytes, name: str = "fake.apk", schemes=(V2_ID,)) -> Path:
        p = tmp_path / name
        p.write_bytes(fake_apk(cert, schemes))
        return p
    return make


def facts_for(path: Path, *, package="org.example.fake", code=10, perms=("android.permission.WAKE_LOCK",)) -> ApkFacts:
    schemes, certs = read_signing_block(path)
    return ApkFacts(
        path=path, package=package, version="1.0", version_code=code, min_sdk=24, target_sdk=36, label="Fake",
        permissions=sorted(perms), app_private_permissions=[], native_abis=["arm64-v8a"],
        native_lib_mb_by_abi={"arm64-v8a": 0.0}, signers=[parse_cert(c, schemes) for c in certs], schemes=schemes,
        bytes=path.stat().st_size, sha256="0" * 64, icon_paths=[], backend="test",
    )


def record(facts: ApkFacts) -> dict:
    rec = ingest.version_record([(facts, "https://example.invalid/fake.apk", facts.path.name)], {"source": "github-release", "tag": "v1"})
    rec["_package"] = facts.package
    return rec


def app_yaml(pins, *, debug_ok=False, notes=None, previous=()):
    return {
        "slug": "fake", "signer": {"sha256": list(pins), "debug_ok": debug_ok, "previous": list(previous)},
        "permission_notes": notes or {},
    }


def test_signing_block_parser_reads_fake_signer(signed):
    cert = fake_cert()
    path = signed(cert, schemes=(V2_ID, V3_ID))
    schemes, certs = read_signing_block(path)
    assert schemes == ["v2", "v3"]
    assert certs == [cert]
    s = parse_cert(certs[0], schemes)
    assert s.subject == "CN=Fake Signer, O=APK Lab Tests, C=BD"
    assert not s.debug


def test_pinned_signer_passes(signed):
    path = signed(fake_cert())
    f = facts_for(path)
    ingest.run_gates(app_yaml([f.signers[0].sha256]), record(f), None, LABELS, is_history=False, allow_internet=False)


def test_unpinned_signer_fails(signed):
    f = facts_for(signed(fake_cert()))
    with pytest.raises(ingest.GateError, match="not pinned"):
        ingest.run_gates(app_yaml(["a" * 64]), record(f), None, LABELS, is_history=False, allow_internet=False)


def test_debug_signer_needs_debug_ok(signed):
    f = facts_for(signed(fake_cert(debug=True)))
    pin = f.signers[0].sha256
    with pytest.raises(ingest.GateError, match="debug key"):
        ingest.run_gates(app_yaml([pin]), record(f), None, LABELS, is_history=False, allow_internet=False)
    ingest.run_gates(app_yaml([pin], debug_ok=True), record(f), None, LABELS, is_history=False, allow_internet=False)


def test_previous_key_allowed_only_for_history(signed):
    f = facts_for(signed(fake_cert(debug=True)))
    old = f.signers[0].sha256
    app = app_yaml(["b" * 64], previous=[{"sha256": old, "until_version": "1.0"}])
    ingest.run_gates(app, record(f), None, LABELS, is_history=True, allow_internet=False)
    with pytest.raises(ingest.GateError, match="not pinned"):
        ingest.run_gates(app, record(f), None, LABELS, is_history=False, allow_internet=False)


def test_package_change_fails(signed):
    f = facts_for(signed(fake_cert()), package="org.example.other", code=20)
    existing = {"package": "org.example.fake", "versions": [{"versionCode": 10, "internet": False}]}
    with pytest.raises(ingest.GateError, match="package changed"):
        ingest.run_gates(app_yaml([f.signers[0].sha256]), record(f), existing, LABELS, is_history=False, allow_internet=False)


def test_version_code_must_increase(signed):
    f = facts_for(signed(fake_cert()), code=10)
    existing = {"package": "org.example.fake", "versions": [{"versionCode": 10, "internet": False}]}
    with pytest.raises(ingest.GateError, match="not higher"):
        ingest.run_gates(app_yaml([f.signers[0].sha256]), record(f), existing, LABELS, is_history=False, allow_internet=False)


def test_unknown_permission_fails(signed):
    f = facts_for(signed(fake_cert()), perms=("android.permission.WAKE_LOCK", "android.permission.MADE_UP"))
    with pytest.raises(ingest.GateError, match="missing from data/permissions.yaml: android.permission.MADE_UP"):
        ingest.run_gates(app_yaml([f.signers[0].sha256]), record(f), None, LABELS, is_history=False, allow_internet=False)


def test_runtime_permission_needs_a_note(signed):
    f = facts_for(signed(fake_cert()), perms=("android.permission.READ_SMS",))
    pin = [f.signers[0].sha256]
    with pytest.raises(ingest.GateError, match="without a note"):
        ingest.run_gates(app_yaml(pin), record(f), None, LABELS, is_history=False, allow_internet=False)
    notes = {"android.permission.READ_SMS": "Reads transaction texts."}
    ingest.run_gates(app_yaml(pin, notes=notes), record(f), None, LABELS, is_history=False, allow_internet=False)


def test_new_internet_fails(signed):
    f = facts_for(signed(fake_cert()), code=20, perms=("android.permission.INTERNET",))
    existing = {"package": "org.example.fake", "versions": [{"versionCode": 10, "internet": False}]}
    pin = [f.signers[0].sha256]
    with pytest.raises(ingest.GateError, match="INTERNET is newly requested"):
        ingest.run_gates(app_yaml(pin), record(f), existing, LABELS, is_history=False, allow_internet=False)
    ingest.run_gates(app_yaml(pin), record(f), existing, LABELS, is_history=False, allow_internet=True)


def test_split_files_must_share_a_signer(signed, tmp_path):
    a = facts_for(signed(fake_cert(), "a.apk"))
    b = facts_for(signed(fake_cert(cn="Someone Else"), "b.apk"))
    with pytest.raises(ingest.GateError, match="different key"):
        ingest.version_record([(a, "u1", "a.apk"), (b, "u2", "b.apk")], {"source": "github-release"})


# --------------------------------------------------------------------- ingest PR summary (T2.3)


def test_summary_without_changes_says_so():
    from ingest_summary import summarize

    rel = json.loads((ROOT / "data/releases/dayline.json").read_text(encoding="utf-8"))
    text = summarize({"dayline": rel}, {"dayline": rel}, [])
    assert text.splitlines()[0] == "Ingest: no new versions"


def test_summary_for_a_bumped_release_names_the_app_and_changes():
    import copy

    from ingest_summary import summarize

    old = json.loads((ROOT / "data/releases/dayline.json").read_text(encoding="utf-8"))
    new = copy.deepcopy(old)
    bumped = copy.deepcopy(new["versions"][0])
    bumped.update(version="1.1.0", versionCode=bumped["versionCode"] + 1, tag="v1.1.0")
    bumped["permissions"] = bumped["permissions"] + ["android.permission.CAMERA"]
    bumped["artifacts"] = [dict(a, sha256="0" * 64) for a in bumped["artifacts"]]
    new["versions"].insert(0, bumped)
    text = summarize({"dayline": old}, {"dayline": new}, [])
    assert text.splitlines()[0] == "Ingest: dayline 1.1.0"
    assert "New permissions:** `CAMERA`" in text

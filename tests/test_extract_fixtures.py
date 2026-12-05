"""The extractor must reproduce the 5 Dec 2026 APK inspection exactly.

Committed legacy APKs are read by path. Release APKs are read from the ingest
cache (.cache/apks) or downloaded once to .cache/fixtures; the test is skipped
when a file can't be fetched. Set APK_LAB_SKIP_DOWNLOADS=1 to skip downloads.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from apk import extract, find_build_tools  # noqa: E402

FACTS = json.loads((ROOT / "tests" / "fixtures" / "apk-facts-2026-12-05.json").read_text(encoding="utf-8"))["apks"]

# "latest" URLs in the snapshot are pinned to the tag that was latest on 5 Dec.
PINNED = {
    "github.com/tanzir71/dayline-android/releases/latest/download/dayline-1.0.0.apk":
        "https://github.com/tanzir71/dayline-android/releases/download/v1.0.0/dayline-1.0.0.apk",
    "github.com/tanzir71/memoryOS/releases/latest/download/app-release.apk":
        "https://github.com/tanzir71/memoryOS/releases/download/v2.0.0/app-release.apk",
}

BACKENDS = ["androguard"] + (["build-tools"] if find_build_tools() else [])


def locate(entry: dict) -> Path:
    loc = entry["location"]
    if not loc.startswith("github.com/"):
        path = ROOT / loc
        if not path.exists():
            pytest.skip(f"{loc} is not in the working tree")
        return path
    url = PINNED.get(loc, "https://" + loc)
    parts = url.split("/")
    tag, name = parts[-2], parts[-1]
    for hit in (ROOT / ".cache" / "apks").glob(f"*/{tag}/{name}"):
        return hit
    dest = ROOT / ".cache" / "fixtures" / tag / name
    if dest.exists():
        return dest
    if os.environ.get("APK_LAB_SKIP_DOWNLOADS"):
        pytest.skip("downloads disabled")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "apk-lab-tests"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(dest.with_suffix(".part"), "wb") as fh:
            while chunk := resp.read(1 << 20):
                fh.write(chunk)
        dest.with_suffix(".part").replace(dest)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"could not download {url}: {exc}")
    return dest


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("entry", FACTS, ids=[f["location"].rsplit("/", 1)[-1] for f in FACTS])
def test_matches_snapshot(entry: dict, backend: str) -> None:
    facts = extract(locate(entry), backend=backend)
    assert facts.package == entry["package"]
    assert facts.version_code == entry["versionCode"]
    assert facts.version == entry["version"]
    assert [s.sha256 for s in facts.signers] == [s["sha256"] for s in entry["signers"]]
    assert set(facts.permissions) == set(entry["permissions"])
    assert facts.min_sdk == entry["minSdk"]
    assert facts.target_sdk == entry["targetSdk"]
    assert facts.schemes == entry["signature_schemes"]
    assert facts.internet == entry["internet"]
    assert [s.debug for s in facts.signers] == [s["debug"] for s in entry["signers"]]
    assert abs(facts.bytes / 1e6 - entry["size_mb"]) < 0.06

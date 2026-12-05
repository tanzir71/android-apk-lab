#!/usr/bin/env python3
"""Dev script: cut the APK Signing Block out of each APK in the facts snapshot.

    python tools/make_sig_fixtures.py

Writes tests/fixtures/sigblocks/<name>.bin, each a tiny file shaped like the tail of
an APK: [APK Signing Block][ZIP end-of-central-directory pointing just after it].
That is all verify.js reads to find the signer, so the Node tests can check real
signatures without committing APKs (CLAUDE.md: binaries don't go in git).

APKs come from the repo's committed copies, then .cache/apks and .cache/fixtures
(filled by tools/ingest.py and tests/test_extract_fixtures.py).
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FACTS = ROOT / "tests/fixtures/apk-facts-2026-12-05.json"
OUT = ROOT / "tests/fixtures/sigblocks"
MAGIC = b"APK Sig Block 42"


def find_apk(location: str) -> Path | None:
    local = ROOT / location
    if local.exists():
        return local
    name = location.rsplit("/", 1)[-1]
    for base in (ROOT / ".cache/apks", ROOT / ".cache/fixtures"):
        if base.exists():
            hits = sorted(base.rglob(name))
            if hits:
                return hits[0]
    return None


def signing_block_tail(data: bytes) -> bytes:
    eocd = data.rfind(b"PK\x05\x06", max(0, len(data) - 65557))
    if eocd < 0:
        raise ValueError("no end-of-central-directory record")
    cd_offset = struct.unpack_from("<I", data, eocd + 16)[0]
    if data[cd_offset - 16:cd_offset] != MAGIC:
        raise ValueError("no APK Signing Block")
    size = struct.unpack_from("<Q", data, cd_offset - 24)[0]
    block = data[cd_offset - size - 8:cd_offset]
    # Minimal EOCD: no entries, empty central directory starting right after the block.
    eocd_rec = b"PK\x05\x06" + struct.pack("<HHHHIIH", 0, 0, 0, 0, 0, len(block), 0)
    return block + eocd_rec


def main() -> int:
    facts = json.loads(FACTS.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for entry in facts["apks"]:
        apk = find_apk(entry["location"])
        if not apk:
            print(f"skip (not downloaded): {entry['location']}", file=sys.stderr)
            continue
        stem = entry["location"].replace("github.com/", "").replace("/releases/download/", "-").replace("/releases/latest/download/", "-")
        stem = stem.replace("/assets/", "-").replace("/", "-").removesuffix(".apk")
        out = OUT / f"{stem}.bin"
        out.write_bytes(signing_block_tail(apk.read_bytes()))
        index.append({"bin": out.name, "location": entry["location"]})
        print(f"{out.relative_to(ROOT)}  {out.stat().st_size} bytes")
    (OUT / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

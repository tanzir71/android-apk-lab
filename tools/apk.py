"""Read facts from an APK: manifest, native libraries and signing certificates.

Backends:
- `aapt2` + `apksigner` from Android build-tools (preferred, and what CI uses);
- androguard when build-tools are absent.

The APK Signing Block is always parsed here as well (pure Python), so the
certificate subject and validity come from the same bytes on every backend.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import struct
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.x509.oid import NameOID

# APK Signing Block IDs (see https://source.android.com/docs/security/features/apksigning)
SCHEME_IDS = {
    0x7109871A: "v2",
    0xF05368C0: "v3",
    0x1B93AD61: "v3.1",
}
APK_SIG_MAGIC = b"APK Sig Block 42"
EOCD_SIG = 0x06054B50
DEBUG_SUBJECT = re.compile(r"CN=Android Debug", re.I)
SERVICE_PERMISSIONS = (
    "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE",
    "android.permission.BIND_ACCESSIBILITY_SERVICE",
)
KNOWN_ABIS = ("arm64-v8a", "armeabi-v7a", "x86_64", "x86", "armeabi")


class ApkError(RuntimeError):
    pass


@dataclass
class Signer:
    sha256: str
    subject: str
    fields: dict
    not_before: str
    not_after: str
    debug: bool
    schemes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "sha256": self.sha256,
            "subject": self.subject,
            "subject_fields": self.fields,
            "not_before": self.not_before,
            "not_after": self.not_after,
            "debug": self.debug,
            "schemes": self.schemes,
        }


@dataclass
class ApkFacts:
    path: Path
    package: str
    version: str
    version_code: int
    min_sdk: int
    target_sdk: int
    label: str
    permissions: list[str]
    app_private_permissions: list[str]
    native_abis: list[str]
    native_lib_mb_by_abi: dict
    signers: list[Signer]
    schemes: list[str]
    bytes: int
    sha256: str
    icon_paths: list[str]
    backend: str
    verified: bool | None = None

    @property
    def abi(self) -> str:
        """The ABI this file targets: a single ABI for a split, else universal."""
        if len(self.native_abis) == 1:
            return self.native_abis[0]
        return "universal"

    @property
    def internet(self) -> bool:
        return "android.permission.INTERNET" in self.permissions


# --------------------------------------------------------------------------- tools


def find_build_tools() -> Path | None:
    """Newest Android build-tools folder with aapt2, or None."""
    if os.environ.get("APK_LAB_NO_BUILD_TOOLS"):
        return None
    roots = []
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(key):
            roots.append(Path(os.environ[key]))
    if os.environ.get("LOCALAPPDATA"):
        roots.append(Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk")
    roots.append(Path.home() / "Android" / "Sdk")
    roots.append(Path.home() / "Library" / "Android" / "sdk")
    for root in roots:
        bt = root / "build-tools"
        if not bt.is_dir():
            continue
        versions = sorted(
            (p for p in bt.iterdir() if p.is_dir()),
            key=lambda p: [int(x) if x.isdigit() else 0 for x in re.split(r"[.-]", p.name)],
            reverse=True,
        )
        for v in versions:
            if (v / "aapt2").exists() or (v / "aapt2.exe").exists():
                return v
    found = shutil.which("aapt2")
    return Path(found).parent if found else None


def _tool(bt: Path, name: str) -> list[str]:
    if os.name == "nt":
        for ext in (".exe", ".bat"):
            p = bt / f"{name}{ext}"
            if p.exists():
                return ["cmd", "/c", str(p)] if ext == ".bat" else [str(p)]
    return [str(bt / name)]


def _run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise ApkError(f"{' '.join(cmd[:3])} failed: {proc.stderr.decode('utf-8', 'replace')[:500]}")
    return proc.stdout.decode("utf-8", "replace")


# ----------------------------------------------------------------- signing block


def _find_eocd(data: bytes) -> int:
    # EOCD is at least 22 bytes; the comment can be up to 65535 bytes.
    start = max(0, len(data) - 22 - 0xFFFF)
    idx = data.rfind(struct.pack("<I", EOCD_SIG), start)
    if idx < 0:
        raise ApkError("Not a ZIP file: end of central directory not found")
    return idx


def read_signing_block(path: Path) -> tuple[list[str], list[bytes]]:
    """Return (schemes, first-signer certificate DERs per scheme, de-duplicated).

    Schemes are read from the APK Signing Block IDs; v1 is reported when the
    JAR signature files exist in META-INF.
    """
    size = path.stat().st_size
    with open(path, "rb") as fh:
        tail_len = min(size, 22 + 0xFFFF)
        fh.seek(size - tail_len)
        tail = fh.read(tail_len)
        eocd = _find_eocd(tail)
        cd_offset = struct.unpack_from("<I", tail, eocd + 16)[0]
        schemes: list[str] = []
        certs: list[bytes] = []
        if cd_offset >= 32:
            fh.seek(cd_offset - 24)
            footer = fh.read(24)
            block_size = struct.unpack_from("<Q", footer, 0)[0]
            if footer[8:] == APK_SIG_MAGIC:
                fh.seek(cd_offset - block_size - 8)
                block = fh.read(block_size + 8)
                if struct.unpack_from("<Q", block, 0)[0] != block_size:
                    raise ApkError("APK Signing Block sizes disagree")
                pos, end = 8, len(block) - 24
                while pos < end:
                    pair_len = struct.unpack_from("<Q", block, pos)[0]
                    pair_id = struct.unpack_from("<I", block, pos + 8)[0]
                    value = block[pos + 12 : pos + 8 + pair_len]
                    if pair_id in SCHEME_IDS:
                        schemes.append(SCHEME_IDS[pair_id])
                        der = _first_cert_from_scheme_value(value)
                        if der and der not in certs:
                            certs.append(der)
                    pos += 8 + pair_len
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
        if any(re.match(r"META-INF/[^/]+\.(RSA|DSA|EC)$", n, re.I) for n in names):
            schemes.insert(0, "v1")
            if not certs:
                certs.extend(_v1_certs(path, names))
    except zipfile.BadZipFile as exc:
        raise ApkError(f"Bad ZIP: {exc}") from exc
    order = ["v1", "v2", "v3", "v3.1"]
    schemes = sorted(set(schemes), key=order.index)
    return schemes, certs


def _lp(buf: bytes, pos: int) -> tuple[bytes, int]:
    """Read a uint32 length-prefixed slice."""
    n = struct.unpack_from("<I", buf, pos)[0]
    return buf[pos + 4 : pos + 4 + n], pos + 4 + n


def _first_cert_from_scheme_value(value: bytes) -> bytes | None:
    # value: length-prefixed sequence of length-prefixed signers
    signers, _ = _lp(value, 0)
    signer, _ = _lp(signers, 0)
    signed_data, _ = _lp(signer, 0)
    _digests, pos = _lp(signed_data, 0)
    certificates, _ = _lp(signed_data, pos)
    if not certificates:
        return None
    cert, _ = _lp(certificates, 0)
    return cert


def _v1_certs(path: Path, names: list[str]) -> list[bytes]:
    from cryptography.hazmat.primitives.serialization import pkcs7

    out = []
    with zipfile.ZipFile(path) as zf:
        for n in names:
            if re.match(r"META-INF/[^/]+\.(RSA|DSA|EC)$", n, re.I):
                for cert in pkcs7.load_der_pkcs7_certificates(zf.read(n)):
                    out.append(cert.public_bytes(_der_encoding()))
                break
    return out


def _der_encoding():
    from cryptography.hazmat.primitives.serialization import Encoding

    return Encoding.DER


NAME_KEYS = [
    (NameOID.COMMON_NAME, "CN"),
    (NameOID.ORGANIZATIONAL_UNIT_NAME, "OU"),
    (NameOID.ORGANIZATION_NAME, "O"),
    (NameOID.LOCALITY_NAME, "L"),
    (NameOID.STATE_OR_PROVINCE_NAME, "ST"),
    (NameOID.COUNTRY_NAME, "C"),
]


def parse_cert(der: bytes, schemes: list[str]) -> Signer:
    cert = x509.load_der_x509_certificate(der)
    fields = {}
    for oid, key in NAME_KEYS:
        attrs = cert.subject.get_attributes_for_oid(oid)
        if attrs:
            fields[key] = str(attrs[0].value)
    subject = ", ".join(f"{k}={v}" for k, v in fields.items()) or cert.subject.rfc4514_string()
    return Signer(
        sha256=hashlib.sha256(der).hexdigest(),
        subject=subject,
        fields=fields,
        not_before=cert.not_valid_before_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        not_after=cert.not_valid_after_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        debug=bool(DEBUG_SUBJECT.search(subject)),
        schemes=list(schemes),
    )


# ------------------------------------------------------------------- zip facts


def native_libs(path: Path) -> dict:
    sizes: dict[str, int] = {}
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            m = re.match(r"lib/([^/]+)/[^/]+\.so$", info.filename)
            if m:
                sizes[m.group(1)] = sizes.get(m.group(1), 0) + info.compress_size
    return {abi: round(n / 1e6, 1) for abi, n in sorted(sizes.items())}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- manifest


def _badging(bt: Path, path: Path) -> dict:
    out = _run(_tool(bt, "aapt2") + ["dump", "badging", str(path)])
    m = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']*)'", out)
    if not m:
        raise ApkError("aapt2: no package line")
    perms = re.findall(r"^uses-permission(?:-sdk-23)?: name='([^']+)'", out, re.M)
    min_sdk = re.search(r"^(?:minSdkVersion|sdkVersion):'(\d+)'", out, re.M)
    target = re.search(r"^targetSdkVersion:'(\d+)'", out, re.M)
    label = re.search(r"^application-label:'([^']*)'", out, re.M)
    icons = re.findall(r"^application-icon-(\d+):'([^']+)'", out, re.M)
    icons = [p for _, p in sorted(icons, key=lambda t: int(t[0]), reverse=True)]
    xml = _run(_tool(bt, "aapt2") + ["dump", "xmltree", "--file", "AndroidManifest.xml", str(path)])
    service_perms = [p for p in SERVICE_PERMISSIONS if f'"{p}"' in xml]
    return {
        "package": m.group(1),
        "version_code": int(m.group(2)),
        "version": m.group(3),
        "min_sdk": int(min_sdk.group(1)) if min_sdk else 1,
        "target_sdk": int(target.group(1)) if target else 0,
        "label": label.group(1) if label else "",
        "permissions": perms + service_perms,
        "icons": icons,
    }


def _androguard_manifest(path: Path) -> dict:
    import logging

    try:
        from loguru import logger

        logger.remove()
    except Exception:  # noqa: BLE001
        pass
    logging.getLogger("androguard").setLevel(logging.ERROR)
    from androguard.core.apk import APK

    apk = APK(str(path))
    perms = list(apk.get_permissions())
    xml = apk.get_android_manifest_xml()
    ns = "{http://schemas.android.com/apk/res/android}"
    for svc in xml.iter("service"):
        p = svc.get(ns + "permission")
        if p in SERVICE_PERMISSIONS:
            perms.append(p)
    icon = apk.get_app_icon()
    return {
        "package": apk.get_package(),
        "version_code": int(apk.get_androidversion_code()),
        "version": apk.get_androidversion_name(),
        "min_sdk": int(apk.get_min_sdk_version() or 1),
        "target_sdk": int(apk.get_target_sdk_version() or 0),
        "label": apk.get_app_name() or "",
        "permissions": perms,
        "icons": [icon] if icon else [],
    }


def _apksigner_verify(bt: Path, path: Path) -> tuple[bool, list[str]]:
    proc = subprocess.run(_tool(bt, "apksigner") + ["verify", "--print-certs", "--verbose", str(path)], capture_output=True)
    out = proc.stdout.decode("utf-8", "replace")
    ok = proc.returncode == 0 and out.startswith("Verifies")
    digests = re.findall(r"Signer #\d+ certificate SHA-256 digest: ([0-9a-f]{64})", out)
    return ok, digests


def extract(path: Path, backend: str | None = None) -> ApkFacts:
    """Read every fact the site needs from one APK file."""
    path = Path(path)
    bt = find_build_tools() if backend in (None, "build-tools") else None
    if backend == "build-tools" and bt is None:
        raise ApkError("Android build-tools not found")
    if bt is not None:
        man = _badging(bt, path)
        used = "aapt2+apksigner"
    else:
        man = _androguard_manifest(path)
        used = "androguard"

    schemes, certs = read_signing_block(path)
    if not certs:
        raise ApkError(f"{path.name}: no signing certificate found")
    signers = [parse_cert(der, schemes) for der in certs]
    # Several scheme blocks usually carry the same cert; keep one entry per cert.
    seen, uniq = set(), []
    for s in signers:
        if s.sha256 not in seen:
            seen.add(s.sha256)
            uniq.append(s)

    verified = None
    if bt is not None:
        verified, digests = _apksigner_verify(bt, path)
        if not verified:
            raise ApkError(f"{path.name}: apksigner could not verify the signature")
        if digests and digests[0] != uniq[0].sha256:
            raise ApkError(f"{path.name}: apksigner signer {digests[0]} differs from the signing block {uniq[0].sha256}")

    pkg = man["package"]
    perms, private = [], []
    for p in dict.fromkeys(man["permissions"]):
        if p.endswith(".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"):
            private.append(p)
        else:
            perms.append(p)
    libs = native_libs(path)
    return ApkFacts(
        path=path,
        package=pkg,
        version=man["version"],
        version_code=man["version_code"],
        min_sdk=man["min_sdk"],
        target_sdk=man["target_sdk"],
        label=man["label"],
        permissions=sorted(perms),
        app_private_permissions=sorted(private),
        native_abis=[a for a in libs if a in KNOWN_ABIS],
        native_lib_mb_by_abi=libs,
        signers=uniq,
        schemes=schemes,
        bytes=path.stat().st_size,
        sha256=file_sha256(path),
        icon_paths=man["icons"],
        backend=used,
        verified=verified,
    )


def read_icon(path: Path, icon_paths: list[str]) -> bytes | None:
    """PNG bytes of the launcher icon, or None when it can't be rasterised.

    Raster icons are used as they are. Adaptive icons are composed from their
    background (colour or raster) and raster foreground; vector foregrounds
    are not rendered, and the site falls back to the monogram tile.
    """
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        for p in icon_paths:
            if p in names and p.lower().endswith((".png", ".webp")):
                return zf.read(p)
    try:
        return _adaptive_icon(path)
    except Exception:  # noqa: BLE001 - an icon is optional
        return None


def _adaptive_icon(path: Path) -> bytes | None:
    import io
    import logging

    from PIL import Image

    try:
        from loguru import logger

        logger.remove()
    except Exception:  # noqa: BLE001
        pass
    logging.getLogger("androguard").setLevel(logging.ERROR)
    from androguard.core.apk import APK
    from androguard.core.axml import AXMLPrinter

    apk = APK(str(path))
    icon = apk.get_app_icon()
    if not icon or not icon.endswith(".xml"):
        return None
    xml = AXMLPrinter(apk.get_file(icon)).get_xml().decode("utf-8", "replace")
    if "<adaptive-icon" not in xml:
        return None
    res = apk.get_android_resources()

    def resolve(rid: str):
        best = None
        order = ["", "mdpi", "hdpi", "xhdpi", "xxhdpi", "xxxhdpi"]
        for cfg, val in res.get_resolved_res_configs(int(rid, 16)):
            q = str(cfg.get_qualifier()) if hasattr(cfg, "get_qualifier") else ""
            rank = order.index(q) if q in order else 0
            if best is None or rank >= best[0]:
                best = (rank, val)
        return best[1] if best else None

    def layer(tag: str):
        m = re.search(rf"<{tag}[^>]*?(?:android:drawable=\"@([0-9A-F]{{8}})\")?[^>]*>(.*?)</{tag}>|<{tag}[^>]*android:drawable=\"@([0-9A-F]{{8}})\"", xml, re.S)
        if not m:
            return None, 0.0
        rid = m.group(1) or m.group(3)
        inset = 0.0
        if not rid and m.group(2):
            inner = re.search(r'android:drawable="@([0-9A-F]{8})"', m.group(2))
            rid = inner.group(1) if inner else None
            ins = re.search(r'android:inset="([0-9.]+)%"', m.group(2))
            inset = float(ins.group(1)) / 100 if ins else 0.0
        return (resolve(rid) if rid else None), inset

    size = 432  # 108 dp at xxxhdpi
    bg, _ = layer("background")
    fg, inset = layer("foreground")
    if not fg or not str(fg).lower().endswith((".png", ".webp")):
        return None
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if isinstance(bg, str) and bg.startswith("#"):
        hexv = bg.lstrip("#")
        a, rgb = (int(hexv[:2], 16), hexv[2:]) if len(hexv) == 8 else (255, hexv)
        canvas.paste(Image.new("RGBA", (size, size), (int(rgb[0:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16), a)))
    elif isinstance(bg, str) and bg.lower().endswith((".png", ".webp")):
        canvas.alpha_composite(Image.open(io.BytesIO(apk.get_file(bg))).convert("RGBA").resize((size, size)))
    else:
        return None
    fg_img = Image.open(io.BytesIO(apk.get_file(fg))).convert("RGBA")
    inner = round(size * (1 - 2 * inset))
    off = (size - inner) // 2
    canvas.alpha_composite(fg_img.resize((inner, inner), Image.LANCZOS), (off, off))
    # Launchers show the middle 72 of the 108 dp canvas.
    crop = size // 6
    canvas = canvas.crop((crop, crop, size - crop, size - crop))
    out = io.BytesIO()
    canvas.save(out, "PNG")
    return out.getvalue()

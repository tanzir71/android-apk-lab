"""Build tiny fake APKs with a real-looking APK Signing Block and a throwaway signer.

The signatures inside are not valid (apksigner would reject them); the block
layout is, so the pure-Python and JS parsers can be tested without real APKs.
"""
from __future__ import annotations

import datetime as dt
import io
import struct
import zipfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

V2_ID = 0x7109871A
V3_ID = 0xF05368C0


def fake_cert(cn: str = "Fake Signer", org: str = "APK Lab Tests", debug: bool = False) -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "Android Debug" if debug else cn),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Android" if debug else org),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "US" if debug else "BD"),
    ])
    now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now)
        .not_valid_after(now + dt.timedelta(days=365 * 30))
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.DER)


def _lp(b: bytes) -> bytes:
    return struct.pack("<I", len(b)) + b


def _scheme_value(cert_der: bytes) -> bytes:
    digests = _lp(_lp(struct.pack("<I", 0x0103) + _lp(b"\0" * 32)))
    certificates = _lp(_lp(cert_der))
    signed_data = _lp(digests + certificates + _lp(b""))
    signer = _lp(signed_data + _lp(b"") + _lp(b"fake-public-key"))
    return _lp(signer)


def signing_block(cert_der: bytes, schemes=(V2_ID,)) -> bytes:
    pairs = b""
    for sid in schemes:
        value = _scheme_value(cert_der)
        pairs += struct.pack("<Q", 4 + len(value)) + struct.pack("<I", sid) + value
    size = len(pairs) + 8 + 16  # pairs + trailing size + magic
    return struct.pack("<Q", size) + pairs + struct.pack("<Q", size) + b"APK Sig Block 42"


def fake_apk(cert_der: bytes, schemes=(V2_ID,), files: dict[str, bytes] | None = None) -> bytes:
    """A ZIP whose central directory is preceded by an APK Signing Block."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in (files or {"AndroidManifest.xml": b"fake", "lib/arm64-v8a/libx.so": b"\0" * 4096}).items():
            zf.writestr(name, data)
    data = buf.getvalue()
    eocd = data.rfind(b"PK\x05\x06")
    cd_size, cd_offset = struct.unpack_from("<II", data, eocd + 12)
    block = signing_block(cert_der, schemes)
    out = bytearray(data[:cd_offset] + block + data[cd_offset:])
    new_eocd = eocd + len(block)
    struct.pack_into("<I", out, new_eocd + 16, cd_offset + len(block))
    return bytes(out)

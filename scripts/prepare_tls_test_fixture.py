"""Acquire the public PSF localhost TLS test fixture, without changing host trust.

This public private key is intentionally known to everyone. It belongs only in
owned loopback tests, never in application configuration or deployed services.
"""

import hashlib
import ssl
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "backend/tests/fixtures/tls"
BASE = "https://raw.githubusercontent.com/python/cpython/v3.14.0/"
FILES = (
    ("Lib/test/certdata/keycert.pem", "public-localhost.pem", 8192,
     "7b5b8ea34c11ccb76e0b10e8ab01252d7f835a4f3e7c8bfe93d1c43b0b133fda"),
    ("LICENSE", "CPYTHON-LICENSE.txt", 65536,
     "b0e25a78cffb43f4d92de8b61ccfa1f1f98ecbc22330b54b5251e7b6ba010231"),
)


def main() -> None:
    prepared = []
    for source, name, limit, digest in FILES:
        with urllib.request.urlopen(BASE + source, context=ssl.create_default_context(), timeout=10) as response:
            if response.status != 200:
                raise RuntimeError("The fixed public fixture source was unavailable.")
            body = response.read(limit + 1)
        if not body or len(body) > limit:
            raise RuntimeError("The public fixture exceeded its fixed acquisition bound.")
        if hashlib.sha256(body).hexdigest() != digest:
            raise RuntimeError("The fixed public fixture source changed; review it before replacement.")
        if name.endswith(".pem") and (
            body.count(b"-----BEGIN PRIVATE KEY-----") != 1
            or body.count(b"-----BEGIN CERTIFICATE-----") != 1
        ):
            raise RuntimeError("The public fixture did not contain the expected single key/certificate.")
        prepared.append((name, body))
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for name, body in prepared:
        target = DESTINATION / name
        if target.exists() and target.read_bytes() != body:
            raise RuntimeError("Existing fixture differs; review it before replacement.")
        target.write_bytes(body)
        print(f"Public test fixture {name}: {len(body)} bytes; SHA256 {hashlib.sha256(body).hexdigest()}")


if __name__ == "__main__":
    main()

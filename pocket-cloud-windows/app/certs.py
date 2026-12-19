"""Cross-platform self-signed HTTPS certificate generator for Wi-Fi mode."""

from __future__ import annotations

import ipaddress
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _safe_chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _generate_with_cryptography(lan_ip: str, cert_file: Path, key_file: Path) -> bool:
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        return False

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PocketVault-WiFi")])

    san_entries: list[x509.GeneralName] = [
        x509.IPAddress(ipaddress.ip_address(lan_ip)),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
        x509.DNSName("localhost"),
    ]
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .sign(key, hashes.SHA256())
    )

    key_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)

    key_file.write_bytes(key_pem)
    cert_file.write_bytes(cert_pem)
    _safe_chmod(key_file, 0o600)
    _safe_chmod(cert_file, 0o600)
    return True


def _generate_with_openssl(lan_ip: str, cert_file: Path, key_file: Path) -> bool:
    openssl = shutil.which("openssl")
    if not openssl:
        return False
    cmd = [
        openssl,
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-sha256",
        "-days",
        "365",
        "-keyout",
        str(key_file),
        "-out",
        str(cert_file),
        "-subj",
        "/CN=PocketVault-WiFi",
        "-addext",
        f"subjectAltName=IP:{lan_ip},IP:127.0.0.1,DNS:localhost",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
    if res.returncode != 0:
        return False
    _safe_chmod(key_file, 0o600)
    _safe_chmod(cert_file, 0o600)
    return True


def ensure_wifi_cert(config_dir: Path, lan_ip: str) -> tuple[Path, Path]:
    """Ensure a valid self-signed Wi-Fi TLS cert/key exists for lan_ip."""
    ipaddress.ip_address(lan_ip)
    config_dir.mkdir(parents=True, exist_ok=True)
    _safe_chmod(config_dir, 0o700)

    cert_file = config_dir / "wifi-cert.pem"
    key_file = config_dir / "wifi-key.pem"
    ip_stamp = config_dir / "wifi-cert.ip"

    prev_ip = ip_stamp.read_text(encoding="utf-8").strip() if ip_stamp.is_file() else ""
    if cert_file.is_file() and key_file.is_file() and prev_ip == lan_ip:
        return cert_file, key_file

    if not _generate_with_cryptography(lan_ip, cert_file, key_file):
        if not _generate_with_openssl(lan_ip, cert_file, key_file):
            raise RuntimeError(
                "Could not generate Wi-Fi HTTPS certificate. Install 'cryptography' in .venv or OpenSSL."
            )

    ip_stamp.write_text(f"{lan_ip}\n", encoding="utf-8")
    _safe_chmod(ip_stamp, 0o600)
    return cert_file, key_file

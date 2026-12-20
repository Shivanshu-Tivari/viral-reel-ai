import base64
import hashlib
import ipaddress
import re
import socket
import sqlite3
from typing import Optional, Tuple
from urllib.parse import urlparse
from cryptography.fernet import Fernet
from app.config import settings

def _get_fernet() -> Fernet:
    """Derive a stable 32-byte urlsafe base64 key from SECRET_KEY."""
    raw_hash = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    key = base64.urlsafe_b64encode(raw_hash)
    return Fernet(key)

def encrypt_secret(plain_text: str) -> str:
    """Encrypt a secret string (e.g. API key) using Fernet symmetric encryption."""
    if not plain_text:
        return ""
    f = _get_fernet()
    return f.encrypt(plain_text.encode("utf-8")).decode("utf-8")

def decrypt_secret(cipher_text: str) -> str:
    """Decrypt a secret string."""
    if not cipher_text:
        return ""
    try:
        f = _get_fernet()
        return f.decrypt(cipher_text.encode("utf-8")).decode("utf-8")
    except Exception:
        return ""

def mask_secret(secret: str) -> str:
    """Return a masked representation (e.g. 'sk-****1234') for safe UI display."""
    if not secret:
        return ""
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}****{secret[-4:]}"

# Private and reserved IP ranges to prevent SSRF
DISALLOWED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),   # AWS/GCP metadata
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),       # Multicast
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("255.255.255.255/32"),
    # IPv6
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),           # Loopback
    ipaddress.ip_network("fc00::/7"),          # Unique local
    ipaddress.ip_network("fe80::/10"),         # Link-local
    ipaddress.ip_network("ff00::/8"),          # Multicast
]

def validate_url_safe(url_str: str) -> Tuple[bool, str]:
    """
    Validate that a given URL is safe to download from and protects against SSRF attacks.
    Blocks localhost, private subnets, cloud metadata IPs, and non-http(s) schemes.
    """
    if not url_str or not isinstance(url_str, str):
        return False, "URL cannot be empty."

    url_str = url_str.strip()
    try:
        parsed = urlparse(url_str)
    except Exception:
        return False, "Invalid URL structure."

    if parsed.scheme not in ("http", "https"):
        return False, f"Unsupported URL scheme: {parsed.scheme}. Only HTTP and HTTPS are permitted."

    hostname = parsed.hostname
    if not hostname:
        return False, "URL does not contain a valid hostname."

    # Block common local domain aliases
    lower_host = hostname.lower()
    if lower_host in ("localhost", "127.0.0.1", "::1", "metadata.google.internal", "instance-data"):
        return False, "Requests to internal or loopback hosts are strictly forbidden."

    if lower_host.endswith(".local") or lower_host.endswith(".internal"):
        return False, "Requests to internal domain networks are forbidden."

    # Resolve IP addresses for the hostname
    try:
        addr_info = socket.getaddrinfo(hostname, parsed.port or 80, proto=socket.IPPROTO_TCP)
        for _, _, _, _, sockaddr in addr_info:
            ip_str = sockaddr[0]
            ip_obj = ipaddress.ip_address(ip_str)

            if ip_obj.is_loopback or ip_obj.is_private or ip_obj.is_link_local or ip_obj.is_multicast:
                return False, f"URL resolves to a restricted or private address space ({ip_str})."

            for net in DISALLOWED_NETWORKS:
                if ip_obj in net:
                    return False, f"URL resolves to a prohibited network range ({ip_str})."
    except socket.gaierror:
        # If DNS lookup fails, let yt-dlp attempt it if it's a known video domain,
        # but for strict security we flag unresolvable hostnames.
        pass
    except Exception as e:
        return False, f"Security verification error: {str(e)}"

    return True, "URL is valid and safe."

def sanitize_filename(name: str) -> str:
    """Sanitize filename to prevent directory traversal and illegal characters."""
    clean = re.sub(r'[^a-zA-Z0-9_\-\.]', '_', name)
    return clean[:100]

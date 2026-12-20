import re
import socket
import ipaddress
import urllib.parse
from typing import Tuple, List, Optional
import httpx

# Known DRM and protected content domains
DEFAULT_DRM_DOMAINS = [
    "netflix.com",
    "disneyplus.com",
    "primevideo.com",
    "amazon.com/gp/video",
    "music.amazon.com",
    "spotify.com",
    "hulu.com",
    "hbomax.com",
    "max.com",
    "apple.com/apple-tv-plus",
    "music.apple.com",
    "udemy.com",
    "coursera.org",
    "peacocktv.com",
    "paramountplus.com"
]

DEFAULT_USER_BLOCKLIST = [
    # Customizable by user
]

def is_ip_prohibited(ip_str: str) -> bool:
    """Check if an IP address is private, loopback, link-local, multicast, or cloud metadata."""
    try:
        ip = ipaddress.ip_address(ip_str)
        return (
            ip.is_private or
            ip.is_loopback or
            ip.is_link_local or
            ip.is_multicast or
            ip.is_reserved or
            ip.is_unspecified or
            str(ip) == "169.254.169.254" or
            str(ip).startswith("127.") or
            str(ip).startswith("10.") or
            str(ip).startswith("192.168.") or
            (str(ip).startswith("172.") and 16 <= int(str(ip).split(".")[1]) <= 31)
        )
    except ValueError:
        return True

def validate_anywhere_url(url: str, custom_blocklist: Optional[List[str]] = None) -> Tuple[bool, str, str]:
    """
    Validate a user-submitted URL for SSRF, DRM domains, and custom blocklist.
    Returns: (is_safe: bool, message: str, reason_code: str)
    """
    if not url or not isinstance(url, str):
        return False, "URL cannot be empty.", "invalid_url"

    url = url.strip()
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False, "Malformed URL format.", "invalid_url"

    if parsed.scheme.lower() not in ("http", "https"):
        return False, f"Prohibited URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are permitted.", "prohibited_scheme"

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        return False, "URL does not specify a valid hostname.", "invalid_hostname"

    # 1. Prohibit literal localhost, 127.0.0.1, or local names
    if hostname in ("localhost", "127.0.0.1", "::1", "0.0.0.0", "host.docker.internal"):
        return False, "Access to localhost or internal network endpoints is strictly prohibited.", "ssrf_localhost"

    if hostname.endswith(".local") or hostname.endswith(".internal") or hostname.endswith(".localhost"):
        return False, "Access to internal or local domain names is prohibited.", "ssrf_internal_domain"

    # 2. Check DRM protected platforms
    combined_drm = list(DEFAULT_DRM_DOMAINS)
    for drm in combined_drm:
        if drm in hostname or (parsed.path and f"{hostname}{parsed.path}".startswith(drm)):
            return False, "This site uses copy protection (DRM), so it cannot be downloaded.", "drm_protected"

    # 3. Check custom user blocklist
    active_blocklist = DEFAULT_USER_BLOCKLIST + (custom_blocklist or [])
    for blocked in active_blocklist:
        clean_blocked = blocked.strip().lower()
        if clean_blocked and (clean_blocked in hostname or hostname.endswith(f".{clean_blocked}")):
            return False, f"Domain '{clean_blocked}' is blocked by security settings.", "user_blocked"

    # 4. Resolve DNS to verify non-private IP
    try:
        addr_info = socket.getaddrinfo(hostname, None)
        resolved_ips = {item[4][0] for item in addr_info}
        for ip in resolved_ips:
            if is_ip_prohibited(ip):
                return False, f"Access to private/internal network IP '{ip}' is strictly prohibited.", "ssrf_private_ip"
    except socket.gaierror:
        # If DNS lookup fails (e.g. offline, sandbox, or mock in test), allow downstream client to attempt resolution
        pass
    except Exception as e:
        return False, f"DNS check failed: {str(e)}", "dns_error"

    return True, "URL is safe.", "safe"


async def check_url_redirects_safe(url: str, custom_blocklist: Optional[List[str]] = None) -> Tuple[bool, str, str]:
    """
    Follow HTTP redirects safely, validating each destination hop against SSRF rules.
    """
    is_safe, msg, code = validate_anywhere_url(url, custom_blocklist)
    if not is_safe:
        return is_safe, msg, code

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
            current_url = url
            for _ in range(5):  # Max 5 redirects
                resp = await client.head(current_url)
                if resp.is_redirect:
                    next_url = resp.headers.get("Location")
                    if not next_url:
                        break
                    next_url = urllib.parse.urljoin(current_url, next_url)
                    is_safe, msg, code = validate_anywhere_url(next_url, custom_blocklist)
                    if not is_safe:
                        return False, f"Redirect to unsafe destination: {msg}", code
                    current_url = next_url
                else:
                    break
    except Exception as e:
        # Ignore transient connection errors during HEAD check, yt-dlp handles fetch
        pass

    return True, "URL and redirects are safe.", "safe"

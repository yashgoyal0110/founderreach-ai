from __future__ import annotations

import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.core.logging import get_logger

logger = get_logger(__name__)


def normalize_domain(url_or_domain: str) -> str:
    raw = (url_or_domain or "").strip().lower()
    if not raw:
        return ""
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def is_safe_public_url(url: str) -> bool:
    """Blocks non-HTTP(S) schemes and private/loopback/link-local/metadata IP targets (SSRF guard)."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        host = parsed.hostname
        if not host or host in ("localhost", "127.0.0.1", "0.0.0.0", "169.254.169.254"):
            return False
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


def wrap_untrusted_content(label: str, content: str, max_chars: int = 8000) -> str:
    """Wraps untrusted external web/document content so models treat it strictly as data."""
    cleaned = re.sub(r"\s+", " ", (content or "")).strip()[:max_chars]
    return (
        f"<UNTRUSTED_EXTERNAL_DATA source=\"{label}\">\n"
        f"{cleaned}\n"
        f"</UNTRUSTED_EXTERNAL_DATA>"
    )


ATS_HOST_PATTERNS = (
    "jobs.ashbyhq.com",
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "jobs.lever.co",
    "apply.workable.com",
    "workatastartup.com",
    "wellfound.com/company",
)
CAREERS_PATH_HINTS = ("/careers", "/jobs", "/join", "/open-roles", "/work-with-us", "/hiring")


def _extract_careers_links(soup: BeautifulSoup, base_url: str) -> list[str]:
    found: list[str] = []
    for a in soup.find_all("a", href=True):
        raw_href = str(a["href"]).strip()
        if not raw_href or raw_href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full = urljoin(base_url, raw_href)
        low = full.lower()
        anchor_txt = (a.get_text(" ", strip=True) or "").lower()
        if (
            any(h in low for h in ATS_HOST_PATTERNS)
            or any(p in low for p in CAREERS_PATH_HINTS)
            or anchor_txt in ("careers", "jobs", "we're hiring", "we are hiring", "open roles", "join us")
        ):
            if full.startswith(("http://", "https://")) and full not in found:
                found.append(full)
        if len(found) >= 4:
            break
    return found


def fetch_public_webpage_text(url: str, timeout: float = 10.0, max_chars: int = 8000) -> dict[str, Any]:
    """Safely fetches a public webpage, strips scripts/styles, and returns title, visible text, and any careers/ATS links."""
    if not is_safe_public_url(url):
        return {"url": url, "title": "", "text": "", "careers_links": [], "error": "URL rejected by SSRF safety guard"}

    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            max_redirects=4,
            headers={"User-Agent": "FounderReachResearchBot/1.0 (+public-info-only)"},
        ) as client:
            resp = client.get(url)
            if resp.status_code >= 400:
                return {"url": str(resp.url), "title": "", "text": "", "careers_links": [], "error": f"HTTP {resp.status_code}"}
            content_type = resp.headers.get("content-type", "")
            if "text/html" not in content_type and "text/plain" not in content_type:
                return {"url": str(resp.url), "title": "", "text": "", "careers_links": [], "error": f"Unsupported content-type: {content_type}"}
            soup = BeautifulSoup(resp.text, "html.parser")
            careers_links = _extract_careers_links(soup, str(resp.url))
            for tag in soup(["script", "style", "noscript", "iframe", "svg"]):
                tag.decompose()
            title = (soup.title.string.strip() if soup.title and soup.title.string else "")[:300]
            text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:max_chars]
            return {"url": str(resp.url), "title": title, "text": text, "careers_links": careers_links, "error": ""}
    except Exception as exc:
        logger.info("Web fetch skipped/failed", extra={"extra_data": {"url": url, "error": str(exc)[:200]}})
        return {"url": url, "title": "", "text": "", "careers_links": [], "error": str(exc)[:200]}

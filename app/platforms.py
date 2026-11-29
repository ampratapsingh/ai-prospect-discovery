"""Index query scopes and accepted public account paths."""
import ipaddress
import re
from urllib.parse import urlsplit

from .models import Link

SCOPES = {
    "Google": "",
    "LinkedIn": "site:linkedin.com/in/ OR site:linkedin.com/company/",
    "X": "site:x.com",
    "YouTube": "site:youtube.com",
    "Instagram": "site:instagram.com",
    "Facebook": "site:facebook.com",
    "Threads": "site:threads.com OR site:threads.net",
}
HANDLE = r"[\w.-]{1,100}"
RULES = {
    "linkedin.com": ("LinkedIn", rf"/(?:in|company)/{HANDLE}"),
    "x.com": ("X", r"/[a-zA-Z0-9_]{1,15}"),
    "twitter.com": ("X", r"/[a-zA-Z0-9_]{1,15}"),
    "instagram.com": ("Instagram", rf"/{HANDLE}"),
    "youtube.com": ("YouTube", rf"/(?:@{HANDLE}|channel/UC[\w-]{{22}}|(?:user|c)/{HANDLE})"),
    "facebook.com": ("Facebook", rf"/{HANDLE}"),
    "threads.net": ("Threads", rf"/@{HANDLE}"),
    "threads.com": ("Threads", rf"/@{HANDLE}"),
}
RESERVED = set("home search explore i intent share sharer login accounts about help privacy terms "
               "settings notifications messages jobs business directory watch groups marketplace "
               "events gaming friends reels reel stories policies pages hashtag discover p".split())


def split_public(url: str):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().removeprefix("www.")
        if (parts.scheme != "https" or parts.username is not None or parts.password is not None
                or parts.port not in (None, 443) or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", host)
                or host.endswith((".local", ".localhost", ".internal", ".test", ".invalid"))
                or re.search(r"[\s\\\x00-\x1f]", url)):
            return None
        try:
            ipaddress.ip_address(host)
            return None
        except ValueError:
            return host, parts.path.rstrip("/"), parts.query
    except ValueError:
        return None


def profile(url: str) -> Link | None:
    parsed = split_public(url)
    if not parsed:
        return None
    host, path, query = parsed
    if re.fullmatch(r"[a-z]{2}\.linkedin\.com", host):
        host = "linkedin.com"
    if host == "facebook.com" and path == "/profile.php":
        ident = re.fullmatch(r"id=(\d+)", query)
        return Link(platform="Facebook", link=f"https://{host}{path}?{query}") if ident else None
    rule = RULES.get(host)
    if (not rule or not re.fullmatch(rule[1], path) or path.strip("/").lower() in RESERVED
            or any(part in (".", "..") for part in path.split("/"))
            or (host == "facebook.com" and path.lower().endswith(".php"))):
        return None
    canonical = {"twitter.com": "x.com", "threads.net": "threads.com"}.get(host, host)
    if rule[0] in {"Instagram", "X", "Threads", "LinkedIn", "Facebook"}:
        path = path.lower()
    return Link(platform=rule[0], link=f"https://{canonical}{path}")

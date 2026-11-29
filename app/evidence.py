import html
import re
import unicodedata

import phonenumbers
from email_validator import EmailNotValidError, validate_email

from .models import Intent, Link, Prospect
from .platforms import RULES, profile, split_public
from .providers import Hit


def words(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def contains(text, term):
    phrase = words(term)
    if not phrase:
        return False
    return bool(re.search(r"(?<!\w)" + re.escape(phrase) + r"(?:s)?(?!\w)", words(text)))


def numbers(value):
    try:
        number = phonenumbers.parse(value, None)
        if phonenumbers.is_valid_number(number) and not number.extension:
            return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.NumberParseException:
        pass
    return None


def owned_links(entity):
    links = set()
    email = entity.get("email")
    if isinstance(email, str):
        try:
            value = validate_email(email.removeprefix("mailto:"), check_deliverability=False).normalized
            links.add(Link(platform="Email", link="mailto:" + value))
        except EmailNotValidError:
            pass
    phone = entity.get("telephone")
    if isinstance(phone, str) and (number := numbers(phone)):
        links.add(Link(platform="Phone", link="tel:" + number))
    for field in ("sameas", "sameAs", "contacturl"):
        values = entity.get(field, [])
        for url in values if isinstance(values, list) else [values]:
            if not isinstance(url, str):
                continue
            if field != "contacturl":
                account = profile(url)
                if account:
                    links.add(account)
            match = re.fullmatch(r"https://wa\.me/([1-9]\d{6,14})/?", url)
            if match and numbers("+" + match[1]):
                links.add(Link(platform="WhatsApp", link=url.rstrip("/")))
    return links


def bio_contacts(snippet):
    """Only accept a literal address after an explicit first-person contact label."""
    if re.search(r"\b(?:reposted|commented|quoted|shared a post)\b", snippet, re.I):
        return set()
    fields = {}
    for key, pattern in (
        ("email", r"(?:my (?:business )?email(?: is)?|email me at)[:\s]+([\w.+-]+@[\w.-]+\.[a-z]{2,})"),
        ("telephone", r"(?:my (?:business )?phone(?: is)?|call me at)[:\s]+(\+[\d ().-]{7,22}\d)"),
        ("contacturl", r"(?:my whatsapp(?: is)?|whatsapp me at)[:\s]+(https://wa\.me/\d+)"),
    ):
        match = re.search(pattern, snippet, re.I)
        if match:
            fields[key] = match[1]
    return owned_links(fields)


def extract(hit: Hit, intent: Intent):
    if not all(isinstance(v, str) for v in (hit.url, hit.title, hit.snippet)):
        return None
    source = split_public(hit.url)
    if not source:
        return None
    primary = profile(hit.url)
    # Bind the indexed entity to the result page itself. Author cards on articles
    # and people listed in directories frequently refer to a different URL.
    bound = [e for e in hit.entities if isinstance(e.get("url"), str)
             and split_public(e["url"]) == source and e.get("name")]
    if len(bound) > 1:
        return None
    entity = bound[0] if bound else {}
    if not primary:
        host = source[0]
        if (not entity or any(host == h or host.endswith("." + h) for h in RULES)
                or host.startswith(("google.", "maps.google.", "search."))):
            return None
        primary = Link(platform="Google", link=hit.url)
    kind = entity.get("kind")
    if primary.platform == "LinkedIn":
        kind = "organization" if "/company/" in primary.link else "person"
    if ((intent.target_type == "individual" and kind == "organization")
            or (intent.target_type == "business" and kind == "person")):
        return None
    title = html.unescape(hit.title)
    name = entity.get("name") or re.split(r"\s+[|–—-]\s+|\s+\(@|\s+on (?:X|Threads|Instagram)\b", title)[0]
    if not isinstance(name, str):
        return None
    name = name.strip()
    if (not 1 < len(name) <= 100 or not any(c.isalpha() for c in name)
            or re.search(r"[/@:|<>]", name) or len(name.split()) > 10
            or name.casefold() in {"linkedin", "instagram", "youtube", "facebook", "threads", "log in"}):
        return None
    evidence = " ".join((title, html.unescape(hit.snippet),
                         str(entity.get("description", "")), str(entity.get("addresslocality", ""))))
    # Remove the account name so a surname or brand alone cannot establish relevance.
    evidence = re.sub(re.escape(name), " ", evidence, flags=re.I)
    if not all(any(contains(evidence, term) for term in group)
               for group in (intent.topic_terms, intent.role_terms)):
        return None
    location = next((place for place in intent.place_terms if contains(evidence, place) and place.casefold() != "in"), None)
    if intent.place_terms and not location:
        return None
    if intent.country and not any(contains(evidence, alias) for alias in [intent.country, *intent.country_terms]
                                  if alias.casefold() != "in"):
        return None
    if not location and isinstance(entity.get("addresslocality"), str):
        location = entity["addresslocality"].strip() or None
    links = {primary} | owned_links(entity)
    if primary.platform != "Google":
        links.update(bio_contacts(html.unescape(hit.snippet)))
    links = sorted(links, key=lambda link: (link.platform, link.link))
    return Prospect(name=name, location=location, social_link=links)


def consolidate(candidates):
    groups = []
    for item in candidates:
        identities = {link for link in item.social_link if link.platform not in {"Email", "Phone", "WhatsApp"}}
        matched = [group for group in groups if words(group.name) == words(item.name)
                   and identities.intersection(group.social_link)]
        links = set(item.social_link)
        for group in matched:
            groups.remove(group)
            links.update(group.social_link)
        groups.append(item.model_copy(update={"social_link": sorted(links, key=lambda l: (l.platform, l.link))}))
    return sorted(groups, key=lambda p: (words(p.name), p.social_link[0].link))

"""
ShopPulse v1.0 — Core Async Store Enrichment, Tech-Stack Fingerprinting, Contact & MX Engine.
Zero headless browser bloat. Zero proxy requirement.
Built by Velox Studio (veloxstudio.dev@proton.me).
"""

from __future__ import annotations

import asyncio
from collections import Counter
import csv
import dataclasses
import datetime as dt
import html
import io
import json
from pathlib import Path
import re
import statistics
from typing import Any
import urllib.parse

import dns.asyncresolver
import httpx

from .signatures import REPEAT_CONSUMABLE_KEYWORDS, detect_stack

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
}

CONTACT_PROBE_PATHS: tuple[str, ...] = (
    "/policies/contact-information",
    "/pages/contact",
    "/pages/contact-us",
    "/policies/privacy-policy",
    "/pages/about-us",
)

EMAIL_REGEX = re.compile(
    r"\b([a-zA-Z0-9._%+\-]{1,64}@[a-zA-Z0-9.\-]{2,120}\.[a-zA-Z]{2,15})\b"
)
MAILTO_REGEX = re.compile(r"""mailto:([^"'?\s<>\\]+)""", re.IGNORECASE)
CFEMAIL_REGEX = re.compile(r"""data-cfemail=["']([0-9a-fA-F]{6,200})["']""")
TEL_REGEX = re.compile(r"""tel:([+\d\-\(\)\.\s]{7,24})""", re.IGNORECASE)

BLOCKED_EMAIL_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".avif",
    ".ico",
    ".css",
    ".js",
    ".mjs",
    ".ts",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".mp4",
    ".pdf",
)

BLOCKED_EMAIL_DOMAINS = (
    "sentry.io",
    "sentry-next.wixpress.com",
    "wixpress.com",
    "wix.com",
    "shopify.com",
    "myshopify.com",
    "shopifyemail.com",
    "example.com",
    "example.org",
    "domain.com",
    "yourdomain.com",
    "email.com",
    "company.com",
    "yoursite.com",
    "test.com",
    "klaviyo.com",
    "gorgias.com",
    "zendesk.com",
    "tidio.org",
    "judge.me",
    "loox.io",
    "yotpo.com",
    "okendo.io",
    "stamped.io",
    "attentivemobile.com",
    "privy.com",
    "omnisend.com",
    "cloudflare.com",
    "schema.org",
    "w3.org",
    "googleapis.com",
    "gstatic.com",
)

BLOCKED_EMAIL_PREFIXES = (
    "noreply@",
    "no-reply@",
    "donotreply@",
    "do-not-reply@",
    "mailer-daemon@",
    "postmaster@",
    "abuse@",
    "hostmaster@",
    "webmaster@shopify",
    "privacy-officer@example",
)

PREFERRED_EMAIL_PREFIXES = (
    "hello@",
    "hi@",
    "contact@",
    "info@",
    "support@",
    "help@",
    "care@",
    "customercare@",
    "customerservice@",
    "sales@",
    "wholesale@",
    "press@",
    "partnerships@",
    "team@",
)

SOCIAL_PATTERNS: dict[str, re.Pattern[str]] = {
    "instagram": re.compile(
        r"""https?://(?:www\.)?instagram\.com/([a-zA-Z0-9._]{2,40})/?(?=["'\s<>?])""",
        re.IGNORECASE,
    ),
    "tiktok": re.compile(
        r"""https?://(?:www\.)?tiktok\.com/(@[a-zA-Z0-9._]{2,40})/?(?=["'\s<>?])""",
        re.IGNORECASE,
    ),
    "facebook": re.compile(
        r"""https?://(?:www\.)?facebook\.com/([a-zA-Z0-9.\-_]{2,60})/?(?=["'\s<>?])""",
        re.IGNORECASE,
    ),
    "youtube": re.compile(
        r"""https?://(?:www\.)?youtube\.com/((?:@[a-zA-Z0-9._\-]+|channel/[a-zA-Z0-9_\-]+|c/[a-zA-Z0-9_\-]+|user/[a-zA-Z0-9_\-]+))/?(?=["'\s<>?])""",
        re.IGNORECASE,
    ),
    "twitter_x": re.compile(
        r"""https?://(?:www\.)?(?:twitter\.com|x\.com)/([a-zA-Z0-9_]{2,30})/?(?=["'\s<>?])""",
        re.IGNORECASE,
    ),
    "linkedin": re.compile(
        r"""https?://(?:www\.)?linkedin\.com/(company/[a-zA-Z0-9.\-_]+|in/[a-zA-Z0-9.\-_]+)/?(?=["'\s<>?])""",
        re.IGNORECASE,
    ),
    "pinterest": re.compile(
        r"""https?://(?:www\.)?pinterest\.com/([a-zA-Z0-9._\-]{2,40})/?(?=["'\s<>?])""",
        re.IGNORECASE,
    ),
}

SOCIAL_NOISE_HANDLES = {
    "sharer",
    "sharer.php",
    "share",
    "intent",
    "home",
    "login",
    "signup",
    "shopify",
    "p",
    "reel",
    "reels",
    "explore",
    "watch",
    "pin",
    "hashtag",
    "privacy",
    "terms",
    "tr",
}

DISCOVERY_EXCLUDED_DOMAINS = (
    "shopify.com",
    "myshopify.com",
    "shopifycdn.com",
    "klaviyo.com",
    "judge.me",
    "google.com",
    "youtube.com",
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "pinterest.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "linktr.ee",
    "cmail19.com",
    "cmail20.com",
    "list-manage.com",
    "mailchi.mp",
    "amazonaws.com",
    "cloudfront.net",
    "github.com",
    "reddit.com",
    "wikipedia.org",
)

_MX_CACHE: dict[str, tuple[bool, str, list[str]]] = {}


@dataclasses.dataclass
class StoreRecord:
    domain: str
    url: str = ""
    http_status: int = 0
    is_live: bool = False
    is_shopify: bool = False
    platform: str = "unknown"
    myshopify_domain: str = ""
    brand_name: str = ""
    currency: str = ""
    country_hint: str = ""
    theme_name: str = ""
    product_count_sampled: int = 0
    min_price: float | None = None
    median_price: float | None = None
    max_price: float | None = None
    latest_product_updated_at: str = ""
    is_active_2026: bool = False
    top_categories: list[str] = dataclasses.field(default_factory=list)
    sample_products: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    installed_apps: list[str] = dataclasses.field(default_factory=list)
    ad_pixels: list[str] = dataclasses.field(default_factory=list)
    emails: list[str] = dataclasses.field(default_factory=list)
    primary_email: str = ""
    email_mx_valid: bool = False
    email_provider: str = ""
    phones: list[str] = dataclasses.field(default_factory=list)
    social_links: dict[str, str] = dataclasses.field(default_factory=dict)
    opportunity_score: int = 0
    pitch_angles: list[str] = dataclasses.field(default_factory=list)
    enriched_at: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    def to_csv_row(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "brand_name": self.brand_name,
            "is_live": self.is_live,
            "is_shopify": self.is_shopify,
            "platform": self.platform,
            "myshopify_domain": self.myshopify_domain,
            "currency": self.currency,
            "country_hint": self.country_hint,
            "theme_name": self.theme_name,
            "product_count_sampled": self.product_count_sampled,
            "min_price": self.min_price if self.min_price is not None else "",
            "median_price": self.median_price if self.median_price is not None else "",
            "max_price": self.max_price if self.max_price is not None else "",
            "latest_product_updated_at": self.latest_product_updated_at,
            "is_active_2026": self.is_active_2026,
            "top_categories": " | ".join(self.top_categories),
            "installed_apps": " | ".join(self.installed_apps),
            "ad_pixels": " | ".join(self.ad_pixels),
            "primary_email": self.primary_email,
            "all_emails": " | ".join(self.emails),
            "email_mx_valid": self.email_mx_valid,
            "email_provider": self.email_provider,
            "phones": " | ".join(self.phones),
            "instagram": self.social_links.get("instagram", ""),
            "tiktok": self.social_links.get("tiktok", ""),
            "facebook": self.social_links.get("facebook", ""),
            "youtube": self.social_links.get("youtube", ""),
            "twitter_x": self.social_links.get("twitter_x", ""),
            "linkedin": self.social_links.get("linkedin", ""),
            "opportunity_score": self.opportunity_score,
            "pitch_angles": " | ".join(self.pitch_angles),
            "enriched_at": self.enriched_at,
            "error": self.error,
        }


def normalize_domain(raw: str) -> str:
    """Normalize any URL or hostname into a clean root/subdomain string without www."""
    val = raw.strip().lower()
    if not val:
        return ""
    if "://" not in val:
        val = "https://" + val
    parsed = urllib.parse.urlparse(val)
    host = (parsed.netloc or parsed.path).split("/")[0].split(":")[0].strip(".")
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host or " " in host:
        return ""
    return host


def decode_cfemail(encoded_hex: str) -> str:
    """Decode standard Cloudflare data-cfemail hex string rendered in public HTML."""
    try:
        r = int(encoded_hex[:2], 16)
        chars = [chr(int(encoded_hex[i : i + 2], 16) ^ r) for i in range(2, len(encoded_hex), 2)]
        return "".join(chars).strip().lower()
    except Exception:
        return ""


def _is_clean_merchant_email(email: str) -> bool:
    e = email.strip().lower().strip(".,;:/'\"()[]<>\\")
    if not e or "@" not in e or len(e) > 120:
        return False
    if not re.fullmatch(r"[a-z0-9._%+\-]{1,64}@[a-z0-9.\-]{2,120}\.[a-z]{2,15}", e):
        return False
    local, _, dom = e.partition("@")
    if not local or not dom or "." not in dom:
        return False
    if any(e.endswith(ext) for ext in BLOCKED_EMAIL_EXTENSIONS):
        return False
    if any(x in local for x in ("@2x", "@3x", "u003e", "u002f", "%20")):
        return False
    if re.fullmatch(r"[0-9a-f]{24,}", local):
        return False
    if any(e.startswith(pref) for pref in BLOCKED_EMAIL_PREFIXES):
        return False
    if any(dom == b or dom.endswith("." + b) for b in BLOCKED_EMAIL_DOMAINS):
        return False
    return True


def extract_emails_from_html(raw_html: str, brand_domain: str = "") -> list[str]:
    """Extract, decode, filter, and rank merchant contact emails from HTML."""
    unescaped = html.unescape(raw_html)
    candidates: list[str] = []

    for cf_hex in CFEMAIL_REGEX.findall(unescaped):
        dec = decode_cfemail(cf_hex)
        if dec:
            candidates.append(dec)

    for m_raw in MAILTO_REGEX.findall(unescaped):
        decoded = urllib.parse.unquote(m_raw).strip()
        candidates.append(decoded)

    for match in EMAIL_REGEX.findall(unescaped):
        candidates.append(match)

    seen: set[str] = set()
    clean: list[str] = []
    for cand in candidates:
        e = cand.strip().lower().strip(".,;:/'\"()[]<>\\")
        if e not in seen and _is_clean_merchant_email(e):
            seen.add(e)
            clean.append(e)

    root_token = brand_domain.split(".")[0].lower() if brand_domain else ""

    def rank_key(addr: str) -> tuple[int, int, str]:
        on_domain = 0 if (brand_domain and addr.endswith("@" + brand_domain)) else (
            1 if (root_token and len(root_token) >= 4 and root_token in addr.split("@")[-1]) else 2
        )
        pref_score = 0 if any(addr.startswith(p) for p in PREFERRED_EMAIL_PREFIXES) else 1
        return (on_domain, pref_score, addr)

    clean.sort(key=rank_key)
    return clean[:8]


def extract_phones_from_html(raw_html: str) -> list[str]:
    phones: list[str] = []
    seen_digits: set[str] = set()
    for raw_tel in TEL_REGEX.findall(html.unescape(raw_html)):
        cleaned = re.sub(r"\s+", " ", urllib.parse.unquote(raw_tel)).strip()
        digits = re.sub(r"\D", "", cleaned)
        if 8 <= len(digits) <= 15 and digits not in seen_digits:
            seen_digits.add(digits)
            phones.append(cleaned)
    return phones[:4]


def extract_socials_from_html(raw_html: str) -> dict[str, str]:
    socials: dict[str, str] = {}
    for network, pattern in SOCIAL_PATTERNS.items():
        for match in pattern.findall(raw_html):
            handle = match.strip("/").lower()
            base_seg = handle.split("/")[0]
            if base_seg in SOCIAL_NOISE_HANDLES or len(handle) < 2:
                continue
            prefix = {
                "instagram": "https://www.instagram.com/",
                "tiktok": "https://www.tiktok.com/",
                "facebook": "https://www.facebook.com/",
                "youtube": "https://www.youtube.com/",
                "twitter_x": "https://x.com/",
                "linkedin": "https://www.linkedin.com/",
                "pinterest": "https://www.pinterest.com/",
            }[network]
            socials[network] = prefix + match.strip("/")
            break
    return socials


def classify_mx_provider(mx_hosts: list[str]) -> str:
    joined = " ".join(mx_hosts).lower()
    if not joined:
        return ""
    if any(k in joined for k in ("google.com", "googlemail.com", "aspmx.l.google")):
        return "Google Workspace"
    if any(k in joined for k in ("protection.outlook.com", "outlook.com", "microsoft")):
        return "Microsoft 365"
    if "zoho." in joined:
        return "Zoho Mail"
    if any(k in joined for k in ("protonmail.ch", "proton.me")):
        return "Proton Mail"
    if "cloudflare.net" in joined:
        return "Cloudflare Email Routing"
    if "messagingengine.com" in joined:
        return "Fastmail"
    if "mimecast.com" in joined:
        return "Mimecast"
    if "pphosted.com" in joined:
        return "Proofpoint"
    if "secureserver.net" in joined:
        return "GoDaddy"
    if "privateemail.com" in joined:
        return "Namecheap PrivateEmail"
    if "emailsrvr.com" in joined:
        return "Rackspace"
    return "Custom MX"


async def verify_email_mx(email: str) -> tuple[bool, str, list[str]]:
    """Perform live async DNS MX lookup for an email's domain (cached per domain)."""
    if not email or "@" not in email:
        return False, "", []
    domain = email.split("@")[-1].strip().lower()
    if not domain:
        return False, "", []

    if domain in _MX_CACHE:
        return _MX_CACHE[domain]

    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = 4.0
    resolver.timeout = 2.0

    try:
        answers = await resolver.resolve(domain, "MX")
        hosts = sorted(
            [(int(r.preference), str(r.exchange).rstrip(".").lower()) for r in answers],
            key=lambda x: x[0],
        )
        mx_list = [h for _, h in hosts if h]
        valid = len(mx_list) > 0
        provider = classify_mx_provider(mx_list) if valid else ""
        res = (valid, provider, mx_list)
    except Exception:
        res = (False, "", [])

    _MX_CACHE[domain] = res
    return res


def _is_bot_challenge_page(status_code: int, text: str) -> bool:
    """
    Detect anti-bot challenge gates so we strictly abort/skip rather than attempting
    any bypass.
    """
    if status_code not in (202, 403, 429, 503):
        return False
    low = text[:4000].lower()
    markers = (
        "verify you are human",
        "cf-chl-bypass",
        "/cdn-cgi/challenge-platform/",
        "g-recaptcha",
        "hcaptcha",
        "turnstile",
    )
    return any(m in low for m in markers)


async def _safe_get(
    client: httpx.AsyncClient,
    url: str,
    timeout: float = 9.0,
) -> httpx.Response | None:
    for attempt in range(2):
        try:
            resp = await client.get(url, timeout=timeout)
            if _is_bot_challenge_page(resp.status_code, resp.text):
                return resp
            if resp.status_code >= 500 and attempt == 0:
                await asyncio.sleep(0.35)
                continue
            return resp
        except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError):
            if attempt == 0:
                await asyncio.sleep(0.3)
                continue
            return None
        except Exception:
            return None
    return None


def _extract_shopify_metadata_from_html(raw_html: str) -> dict[str, str]:
    info: dict[str, str] = {}

    m_shop = re.search(r"""Shopify\.shop\s*=\s*["']([a-zA-Z0-9\-]+\.myshopify\.com)["']""", raw_html)
    if not m_shop:
        m_shop = re.search(r"""([a-zA-Z0-9\-]{2,80}\.myshopify\.com)""", raw_html)
    if m_shop:
        info["myshopify_domain"] = m_shop.group(1).lower()

    m_theme = re.search(
        r"""Shopify\.theme\s*=\s*\{[^}]*?["']name["']\s*:\s*["']([^"']{1,80})["']""",
        raw_html,
    )
    if m_theme:
        info["theme_name"] = html.unescape(m_theme.group(1)).strip()

    m_curr = re.search(
        r"""Shopify\.currency\s*=\s*\{[^}]*?["']active["']\s*:\s*["']([A-Z]{3})["']""",
        raw_html,
    )
    if not m_curr:
        m_curr = re.search(
            r"""property=["']og:price:currency["']\s+content=["']([A-Z]{3})["']""",
            raw_html,
            re.IGNORECASE,
        )
    if m_curr:
        info["currency"] = m_curr.group(1).upper()

    m_country = re.search(r"""Shopify\.country\s*=\s*["']([A-Z]{2})["']""", raw_html)
    if not m_country:
        m_lang = re.search(r"""<html[^>]+lang=["'][a-z]{2}-([A-Z]{2})["']""", raw_html)
        if m_lang:
            info["country_hint"] = m_lang.group(1).upper()
    else:
        info["country_hint"] = m_country.group(1).upper()

    m_site = re.search(
        r"""property=["']og:site_name["']\s+content=["']([^"']{1,90})["']""",
        raw_html,
        re.IGNORECASE,
    )
    if not m_site:
        m_site = re.search(
            r"""content=["']([^"']{1,90})["']\s+property=["']og:site_name["']""",
            raw_html,
            re.IGNORECASE,
        )
    if m_site:
        info["brand_name"] = html.unescape(m_site.group(1)).strip()
    else:
        m_title = re.search(r"""<title[^>]*>(.*?)</title>""", raw_html, re.IGNORECASE | re.DOTALL)
        if m_title:
            raw_t = re.sub(r"\s+", " ", html.unescape(m_title.group(1))).strip()
            info["brand_name"] = re.split(r"\s+[\|\-–—:]\s+", raw_t)[0].strip()[:80]

    return info


def _parse_jsonld_products(raw_html: str) -> tuple[list[float], list[dict[str, Any]], str]:
    """Fallback catalog/price parser using public JSON-LD Product blocks if /products.json is disabled."""
    prices: list[float] = []
    samples: list[dict[str, Any]] = []
    currency = ""

    blocks = re.findall(
        r"""<script[^>]+type=["']application/ld\+json["'][^>]*>(.*?)</script>""",
        raw_html,
        re.IGNORECASE | re.DOTALL,
    )
    for block in blocks:
        try:
            payload = json.loads(block.strip())
        except Exception:
            continue
        items = payload if isinstance(payload, list) else [payload]
        expanded: list[dict[str, Any]] = []
        for it in items:
            if isinstance(it, dict):
                if isinstance(it.get("@graph"), list):
                    expanded.extend(g for g in it["@graph"] if isinstance(g, dict))
                else:
                    expanded.append(it)
        for obj in expanded:
            t = str(obj.get("@type", "")).lower()
            if "product" not in t:
                continue
            name = str(obj.get("name", "")).strip()
            offers = obj.get("offers")
            offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
            for off in offer_list:
                if not isinstance(off, dict):
                    continue
                if not currency and off.get("priceCurrency"):
                    currency = str(off["priceCurrency"]).upper()[:3]
                raw_p = off.get("price") or off.get("lowPrice")
                if raw_p is not None:
                    try:
                        p_val = float(str(raw_p).replace(",", "").strip())
                        if p_val > 0:
                            prices.append(p_val)
                            if name and len(samples) < 3:
                                samples.append({"title": name, "price": round(p_val, 2), "product_type": ""})
                    except ValueError:
                        pass
    return prices, samples, currency


def compute_opportunity_and_pitches(
    record: StoreRecord,
    apps_by_category: dict[str, list[str]],
) -> tuple[int, list[str]]:
    """
    Compute deterministic Agency Opportunity Score (0–100) and concrete outreach pitch angles.
    Higher score = live, reachable decision-maker email + clear monetizable tech/CRO gaps.
    """
    if not record.is_live:
        return 0, []

    score = 18 if record.is_shopify else 10
    pitches: list[str] = []

    if record.primary_email and record.email_mx_valid:
        score += 17
    elif record.primary_email:
        score += 8

    if record.social_links:
        score += 7

    if record.is_active_2026:
        score += 8

    has_paid_ads = bool(
        set(record.ad_pixels) & {"Meta Pixel", "TikTok Pixel", "Google Ads", "Pinterest Tag", "Snapchat Pixel"}
    )
    has_esp = bool(apps_by_category.get("email_sms"))
    has_reviews = bool(apps_by_category.get("reviews"))
    has_subs = bool(apps_by_category.get("subscriptions"))
    has_helpdesk = bool(apps_by_category.get("helpdesk"))
    has_bnpl = bool(set(record.installed_apps) & {"Klarna", "Afterpay", "Affirm"})
    has_cro = bool(apps_by_category.get("analytics_cro"))

    if has_paid_ads and not has_esp:
        score += 20
        pitches.append(
            f"Running paid ad pixels ({', '.join(record.ad_pixels[:3])}) with no Klaviyo/Omnisend/Attentive lifecycle stack detected — strong abandoned-cart & email/SMS retention pitch."
        )

    if record.product_count_sampled >= 8 and not has_reviews:
        score += 14
        pitches.append(
            f"Active {record.product_count_sampled}-SKU catalog with no on-site review/UGC widget (Judge.me/Loox/Yotpo/Okendo) detected on storefront — high-impact social proof CRO pitch."
        )

    haystack = " ".join(
        [record.brand_name, " ".join(record.top_categories)]
        + [str(p.get("title", "")) for p in record.sample_products]
    ).lower()
    is_consumable = any(kw in haystack for kw in REPEAT_CONSUMABLE_KEYWORDS)
    if is_consumable and not has_subs and record.is_shopify:
        score += 12
        pitches.append(
            "Repeat-purchase / consumable catalog without a subscription engine (ReCharge/Skio/Loop) detected — recurring LTV & subscribe-and-save pitch."
        )

    if record.median_price is not None and record.median_price >= 75.0 and not has_bnpl:
        score += 10
        pitches.append(
            f"Higher-ticket catalog (median price {record.currency or '$'}{record.median_price:.2f}) with no Klarna/Afterpay/Affirm BNPL messaging detected."
        )

    if has_paid_ads and record.product_count_sampled >= 15 and not has_helpdesk:
        score += 9
        pitches.append(
            "Scaling ad-driven storefront with no dedicated CX helpdesk / live-chat widget (Gorgias/Zendesk/Tidio) detected."
        )

    if not has_cro and record.is_shopify:
        score += 6
        pitches.append(
            "No heatmap or first-party attribution pixel (Microsoft Clarity / Hotjar / Triple Whale / Elevar) detected."
        )

    if not pitches and record.is_shopify:
        pitches.append(
            f"Mature tech stack ({len(record.installed_apps)} apps detected) — pitch creative ad testing, landing-page speed/CRO sprints, or AOV bundle optimization."
        )

    return min(100, score), pitches[:4]


async def enrich_domain(
    raw_domain: str,
    client: httpx.AsyncClient | None = None,
) -> StoreRecord:
    """Enrich a single domain asynchronously with zero headless browsers."""
    domain = normalize_domain(raw_domain)
    now_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not domain:
        return StoreRecord(domain=raw_domain.strip(), enriched_at=now_str, error="invalid_domain")

    record = StoreRecord(domain=domain, url=f"https://{domain}", enriched_at=now_str)
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

    assert client is not None
    try:
        home_resp = await _safe_get(client, f"https://{domain}/", timeout=10.0)
        if home_resp is None:
            home_resp = await _safe_get(client, f"http://{domain}/", timeout=8.0)

        if home_resp is None:
            record.error = "connection_failed"
            return record

        record.http_status = home_resp.status_code
        record.url = str(home_resp.url)
        home_html = home_resp.text or ""

        if _is_bot_challenge_page(home_resp.status_code, home_html):
            record.error = f"anti_bot_gate_http_{home_resp.status_code}_skipped"
            return record

        if home_resp.status_code >= 400:
            record.error = f"http_{home_resp.status_code}"
            return record

        record.is_live = True

        # Platform detection
        hdr_keys = {k.lower(): v for k, v in home_resp.headers.items()}
        low_html = home_html.lower()
        shopify_header = any(
            k in hdr_keys for k in ("x-shopid", "x-sorting-hat-shopid", "x-shopify-stage")
        ) or ("shopify" in hdr_keys.get("powered-by", "").lower())
        shopify_dom = any(
            m in low_html
            for m in ("cdn.shopify.com", "shopify.shop", "/cdn/shop/", "shopify-payment-button", "myshopify.com")
        )

        if shopify_header or shopify_dom:
            record.is_shopify = True
            record.platform = "shopify"
        elif any(w in low_html for w in ("wp-content/plugins/woocommerce", "woocommerce_params", "wc-blocks")):
            record.platform = "woocommerce"
        else:
            record.platform = "other"

        meta_info = _extract_shopify_metadata_from_html(home_html)
        record.myshopify_domain = meta_info.get("myshopify_domain", "")
        record.brand_name = meta_info.get("brand_name", "") or domain
        record.currency = meta_info.get("currency", "")
        record.country_hint = meta_info.get("country_hint", "")
        record.theme_name = meta_info.get("theme_name", "")

        base_origin = f"{home_resp.url.scheme}://{home_resp.url.host}"

        # Launch catalog JSON + contact page probes concurrently!
        probe_urls = [
            f"{base_origin}/products.json?limit=250",
            f"{base_origin}/meta.json",
        ] + [f"{base_origin}{p}" for p in CONTACT_PROBE_PATHS]

        probe_responses = await asyncio.gather(
            *[_safe_get(client, u, timeout=8.5) for u in probe_urls],
            return_exceptions=False,
        )
        prod_resp = probe_responses[0]
        meta_resp = probe_responses[1]
        contact_resps = probe_responses[2:]

        # Parse /meta.json if available
        if meta_resp is not None and meta_resp.status_code == 200:
            try:
                mjson = meta_resp.json()
                if isinstance(mjson, dict):
                    if mjson.get("myshopify_domain"):
                        record.is_shopify = True
                        record.platform = "shopify"
                        record.myshopify_domain = record.myshopify_domain or str(mjson["myshopify_domain"]).lower()
                    if mjson.get("name") and (not record.brand_name or record.brand_name == domain):
                        record.brand_name = str(mjson["name"]).strip()
                    if mjson.get("currency") and not record.currency:
                        record.currency = str(mjson["currency"]).upper()
                    if mjson.get("country") and not record.country_hint:
                        record.country_hint = str(mjson["country"]).upper()
            except Exception:
                pass

        # Parse /products.json?limit=250
        prices: list[float] = []
        updated_dates: list[str] = []
        cat_counter: Counter[str] = Counter()

        if prod_resp is not None and prod_resp.status_code == 200:
            try:
                pdata = prod_resp.json()
                products = pdata.get("products") if isinstance(pdata, dict) else None
                if isinstance(products, list):
                    record.is_shopify = True
                    record.platform = "shopify"
                    record.product_count_sampled = len(products)
                    for prod in products:
                        if not isinstance(prod, dict):
                            continue
                        title = str(prod.get("title", "")).strip()
                        ptype = str(prod.get("product_type", "")).strip()
                        if ptype:
                            cat_counter[ptype] += 1
                        upd = str(prod.get("updated_at") or prod.get("published_at") or "")[:10]
                        if len(upd) == 10 and upd[4] == "-":
                            updated_dates.append(upd)

                        first_prod_price: float | None = None
                        for var in prod.get("variants") or []:
                            if not isinstance(var, dict):
                                continue
                            raw_price = var.get("price")
                            if raw_price is not None:
                                try:
                                    pv = float(str(raw_price).replace(",", "").strip())
                                    if pv > 0:
                                        prices.append(pv)
                                        if first_prod_price is None:
                                            first_prod_price = pv
                                except ValueError:
                                    pass
                        if title and len(record.sample_products) < 3:
                            record.sample_products.append(
                                {
                                    "title": title,
                                    "price": round(first_prod_price, 2) if first_prod_price is not None else None,
                                    "product_type": ptype,
                                }
                            )
            except Exception:
                pass

        # Fallback to JSON-LD Product extraction if /products.json was disabled or empty
        if not prices:
            ld_prices, ld_samples, ld_curr = _parse_jsonld_products(home_html)
            if ld_prices:
                prices.extend(ld_prices)
                if not record.sample_products:
                    record.sample_products = ld_samples
                if not record.product_count_sampled:
                    record.product_count_sampled = len(ld_samples) or len(ld_prices)
                if ld_curr and not record.currency:
                    record.currency = ld_curr

        if prices:
            record.min_price = round(min(prices), 2)
            record.median_price = round(float(statistics.median(prices)), 2)
            record.max_price = round(max(prices), 2)

        if updated_dates:
            record.latest_product_updated_at = max(updated_dates)
            record.is_active_2026 = record.latest_product_updated_at >= "2025-01-01"
        else:
            record.is_active_2026 = record.is_live and (record.product_count_sampled > 0 or record.is_shopify)

        record.top_categories = [cat for cat, _ in cat_counter.most_common(5)]

        # Combine homepage + valid contact subpages for tech-stack, email, phone & social extraction
        html_chunks = [home_html]
        for c_resp in contact_resps:
            if c_resp is not None and c_resp.status_code == 200 and c_resp.text:
                if not _is_bot_challenge_page(c_resp.status_code, c_resp.text):
                    html_chunks.append(c_resp.text)

        combined_html = "\n".join(html_chunks)

        installed_apps, ad_pixels, apps_by_cat = detect_stack(combined_html)
        record.installed_apps = installed_apps
        record.ad_pixels = ad_pixels

        record.emails = extract_emails_from_html(combined_html, brand_domain=domain)
        record.phones = extract_phones_from_html(combined_html)
        record.social_links = extract_socials_from_html(combined_html)

        # Live DNS MX verification on top candidate email(s)
        for candidate_email in record.emails:
            mx_ok, mx_provider, _ = await verify_email_mx(candidate_email)
            if mx_ok:
                record.primary_email = candidate_email
                record.email_mx_valid = True
                record.email_provider = mx_provider
                break
        if not record.primary_email and record.emails:
            record.primary_email = record.emails[0]

        if not record.country_hint:
            tld = domain.split(".")[-1].upper()
            if len(tld) == 2 and tld not in ("CO", "IO", "AI", "ME", "TV"):
                record.country_hint = tld

        record.opportunity_score, record.pitch_angles = compute_opportunity_and_pitches(
            record, apps_by_cat
        )
        return record
    finally:
        if owns_client:
            await client.aclose()


async def enrich_domains(
    domains: list[str],
    concurrency: int = 10,
) -> list[StoreRecord]:
    """Enrich a batch of domains concurrently with bounded semaphore and connection pooling."""
    seen: set[str] = set()
    unique_domains: list[str] = []
    for d in domains:
        norm = normalize_domain(d)
        if norm and norm not in seen:
            seen.add(norm)
            unique_domains.append(norm)

    if not unique_domains:
        return []

    sem = asyncio.Semaphore(max(1, min(concurrency, 50)))
    limits = httpx.Limits(
        max_connections=max(20, concurrency * 3),
        max_keepalive_connections=max(10, concurrency * 2),
    )

    async with httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
        limits=limits,
    ) as client:

        async def _worker(dom: str) -> StoreRecord:
            async with sem:
                return await enrich_domain(dom, client=client)

        results = await asyncio.gather(*[_worker(d) for d in unique_domains])
        return list(results)


async def discover_shopify_domains(
    keyword: str,
    limit: int = 25,
) -> list[str]:
    """
    Discover live custom-domain Shopify stores matching a niche keyword via
    urlscan.io's public JSON Search API (filtering for pages loading cdn.shopify.com).
    Zero headless browsers and zero anti-bot/CAPTCHA scraping.
    """
    kw = keyword.strip()
    if not kw or limit <= 0:
        return []

    safe_kw = re.sub(r'["\\]', "", kw)
    queries = [
        f'domain:cdn.shopify.com AND page.title:"{safe_kw}"',
        f'domain:cdn.shopify.com AND task.url:"{safe_kw.split()[0]}"',
    ]

    discovered: list[str] = []
    seen: set[str] = set()

    async with httpx.AsyncClient(
        headers={"User-Agent": "ShopPulse-Discovery/1.0", "Accept": "application/json"},
        timeout=10.0,
    ) as client:
        for q in queries:
            if len(discovered) >= limit:
                break
            search_after: str | None = None
            for _page in range(3):
                if len(discovered) >= limit:
                    break
                batch_size = min(100, max(30, limit * 2))
                params: dict[str, Any] = {"q": q, "size": batch_size}
                if search_after:
                    params["search_after"] = search_after
                try:
                    resp = await client.get("https://urlscan.io/api/v1/search/", params=params)
                except Exception:
                    break
                if resp.status_code != 200:
                    break
                try:
                    payload = resp.json()
                except Exception:
                    break
                items = payload.get("results") or []
                if not items:
                    break

                for item in items:
                    page = item.get("page") or {}
                    dom = normalize_domain(str(page.get("domain") or ""))
                    if not dom or dom in seen:
                        continue
                    if any(dom == ex or dom.endswith("." + ex) for ex in DISCOVERY_EXCLUDED_DOMAINS):
                        continue
                    seen.add(dom)
                    discovered.append(dom)
                    if len(discovered) >= limit:
                        break

                last_sort = items[-1].get("sort")
                if isinstance(last_sort, list) and last_sort:
                    search_after = ",".join(str(s) for s in last_sort)
                else:
                    break

    return discovered[:limit]


def filter_records(
    records: list[StoreRecord],
    only_shopify: bool = False,
    only_with_emails: bool = False,
    required_apps: list[str] | None = None,
    excluded_apps: list[str] | None = None,
) -> list[StoreRecord]:
    req_low = {a.strip().lower() for a in (required_apps or []) if a.strip()}
    exc_low = {a.strip().lower() for a in (excluded_apps or []) if a.strip()}

    filtered: list[StoreRecord] = []
    for rec in records:
        if only_shopify and not rec.is_shopify:
            continue
        if only_with_emails and not rec.primary_email:
            continue
        installed_low = {a.lower() for a in rec.installed_apps} | {p.lower() for p in rec.ad_pixels}
        if req_low and not req_low.issubset(installed_low):
            continue
        if exc_low and (exc_low & installed_low):
            continue
        filtered.append(rec)
    return filtered


def export_records_json(records: list[StoreRecord], path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [r.to_dict() for r in records]
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def export_records_csv(records: list[StoreRecord], path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [r.to_csv_row() for r in records]
    fieldnames = list(rows[0].keys()) if rows else list(StoreRecord(domain="example.com").to_csv_row().keys())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    out_path.write_text(buf.getvalue(), encoding="utf-8")
    return out_path

"""
Automated Test Suite for ShopPulse v1.0 (Engine, Tech Signatures, Contact/CFEmail, MX, License, Apify PPE).
Built by Velox Studio.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
from pathlib import Path
from typing import Any

from click.testing import CliRunner
import pytest

from shoppulse.cli import main as cli_main
from shoppulse.engine import (
    StoreRecord,
    classify_mx_provider,
    compute_opportunity_and_pitches,
    decode_cfemail,
    export_records_csv,
    export_records_json,
    extract_emails_from_html,
    extract_phones_from_html,
    extract_socials_from_html,
    filter_records,
    normalize_domain,
    _extract_shopify_metadata_from_html,
    _parse_jsonld_products,
)
from shoppulse.license import (
    deactivate_license,
    generate_offline_test_key,
    get_current_license,
    validate_and_activate_key,
)
from shoppulse.signatures import APP_SIGNATURES, AD_PIXEL_SIGNATURES, detect_stack
from src.apify_main import execute_actor_pipeline


def test_signature_registry_breadth() -> None:
    total_sigs = len(APP_SIGNATURES) + len(AD_PIXEL_SIGNATURES)
    assert total_sigs >= 38, f"Expected >=38 signatures, found {total_sigs}"


def test_normalize_domain() -> None:
    assert normalize_domain("https://www.Beardbrand.com/collections/all?ref=1") == "beardbrand.com"
    assert normalize_domain("http://graza.co:443/") == "graza.co"
    assert normalize_domain("  deathwishcoffee.com ") == "deathwishcoffee.com"
    assert normalize_domain("not a domain") == ""
    assert normalize_domain("") == ""


def test_decode_cfemail_and_extract_clean_emails() -> None:
    # Encode "hello@veloxbrand.com" with XOR key 0x2a
    target = "hello@veloxbrand.com"
    key = 0x2A
    cf_hex = f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in target)
    assert decode_cfemail(cf_hex) == target

    noisy_html = f"""
    <html>
      <body>
        <img src="hero-banner@2x.png" alt="logo@3x.webp">
        <script>var dsn = "https://abc12345@o999.ingest.sentry.io/123";</script>
        <a href="mailto:noreply@shopify.com">Ignore</a>
        <a href="mailto:support@klaviyo.com">Vendor</a>
        <a class="__cf_email__" data-cfemail="{cf_hex}">[email&#160;protected]</a>
        <p>Press inquiries: press@veloxbrand.com or fallback team@agency.org</p>
      </body>
    </html>
    """
    emails = extract_emails_from_html(noisy_html, brand_domain="veloxbrand.com")
    assert emails[0] == "hello@veloxbrand.com"
    assert "press@veloxbrand.com" in emails
    assert "team@agency.org" in emails
    assert not any("sentry" in e or "shopify" in e or "klaviyo" in e or ".png" in e for e in emails)


def test_extract_socials_and_phones() -> None:
    sample_html = """
    <a href="https://www.instagram.com/sharer">Share</a>
    <a href="https://www.instagram.com/graza/">IG</a>
    <a href="https://www.tiktok.com/@getgraza">TT</a>
    <a href="https://x.com/intent">Intent</a>
    <a href="https://x.com/beardbrand">X</a>
    <a href="https://www.linkedin.com/company/allbirds/">LI</a>
    <a href="tel:+1 (800) 555-0199">Call</a>
    """
    socials = extract_socials_from_html(sample_html)
    assert socials["instagram"] == "https://www.instagram.com/graza"
    assert socials["tiktok"] == "https://www.tiktok.com/@getgraza"
    assert socials["twitter_x"] == "https://x.com/beardbrand"
    assert socials["linkedin"] == "https://www.linkedin.com/company/allbirds"

    phones = extract_phones_from_html(sample_html)
    assert phones == ["+1 (800) 555-0199"]


def test_detect_stack_and_opportunity_scoring() -> None:
    store_html = """
    <script src="https://connect.facebook.net/en_US/fbevents.js"></script>
    <script src="https://analytics.tiktok.com/i18n/pixel/events.js"></script>
    <script src="https://config.gorgias.chat/gorgias-chat-bundle.js"></script>
    <div class="shopify-payment-button">Shop Pay</div>
    """
    apps, pixels, by_cat = detect_stack(store_html)
    assert "Gorgias" in apps
    assert "Shop Pay" in apps
    assert "Meta Pixel" in pixels
    assert "TikTok Pixel" in pixels
    assert "email_sms" not in by_cat

    rec = StoreRecord(
        domain="roastcraft.com",
        is_live=True,
        is_shopify=True,
        brand_name="RoastCraft Specialty Coffee",
        currency="USD",
        product_count_sampled=42,
        min_price=18.0,
        median_price=82.0,
        max_price=160.0,
        is_active_2026=True,
        top_categories=["Whole Bean Coffee"],
        installed_apps=apps,
        ad_pixels=pixels,
        emails=["hello@roastcraft.com"],
        primary_email="hello@roastcraft.com",
        email_mx_valid=True,
        email_provider="Google Workspace",
        social_links={"instagram": "https://www.instagram.com/roastcraft"},
    )
    score, pitches = compute_opportunity_and_pitches(rec, by_cat)
    assert score >= 75
    joined_pitches = " ".join(pitches)
    assert "Klaviyo/Omnisend/Attentive" in joined_pitches
    assert "review/UGC widget" in joined_pitches
    assert "subscription engine" in joined_pitches


def test_shopify_metadata_and_jsonld_fallback() -> None:
    html_text = """
    <html lang="en-US">
    <head>
      <meta property="og:site_name" content="Velox Coffee Co.">
      <script>
        Shopify.shop = "velox-coffee.myshopify.com";
        Shopify.theme = {"name":"Dawn Custom v14","id":12345};
        Shopify.currency = {"active":"USD","rate":"1.0"};
        Shopify.country = "US";
      </script>
      <script type="application/ld+json">
        {"@context":"https://schema.org","@type":"Product","name":"Single Origin Espresso","offers":{"@type":"Offer","price":"24.50","priceCurrency":"USD"}}
      </script>
    </head>
    </html>
    """
    meta = _extract_shopify_metadata_from_html(html_text)
    assert meta["myshopify_domain"] == "velox-coffee.myshopify.com"
    assert meta["theme_name"] == "Dawn Custom v14"
    assert meta["currency"] == "USD"
    assert meta["country_hint"] == "US"
    assert meta["brand_name"] == "Velox Coffee Co."

    prices, samples, curr = _parse_jsonld_products(html_text)
    assert prices == [24.5]
    assert samples[0]["title"] == "Single Origin Espresso"
    assert curr == "USD"


def test_mx_provider_classifier() -> None:
    assert classify_mx_provider(["aspmx.l.google.com", "alt1.aspmx.l.google.com"]) == "Google Workspace"
    assert classify_mx_provider(["brand-com.mail.protection.outlook.com"]) == "Microsoft 365"
    assert classify_mx_provider(["mx.zoho.com"]) == "Zoho Mail"
    assert classify_mx_provider(["mail.protonmail.ch"]) == "Proton Mail"
    assert classify_mx_provider(["route1.mx.cloudflare.net"]) == "Cloudflare Email Routing"


def test_license_free_vs_pro_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHOPPULSE_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("SHOPPULSE_LICENSE_KEY", raising=False)

    free_lic = get_current_license()
    assert not free_lic.is_pro
    assert free_lic.max_domains_per_run == 250

    monkeypatch.setenv("SHOPPULSE_ALLOW_TEST_KEYS", "1")
    valid_key = generate_offline_test_key("UNITTEST")

    runner = CliRunner()
    res = runner.invoke(cli_main, ["activate", valid_key])
    assert res.exit_code == 0
    assert "PRO" in res.output

    pro_lic = get_current_license()
    assert pro_lic.is_pro
    assert pro_lic.max_domains_per_run == 100_000
    assert pro_lic.max_concurrency == 50

    deactivate_license()
    assert not get_current_license().is_pro


def test_export_and_filter_records(tmp_path: Path) -> None:
    r1 = StoreRecord(
        domain="a.com",
        is_live=True,
        is_shopify=True,
        installed_apps=["Judge.me"],
        ad_pixels=["Meta Pixel"],
        primary_email="hi@a.com",
    )
    r2 = StoreRecord(
        domain="b.com",
        is_live=True,
        is_shopify=True,
        installed_apps=["Klaviyo", "Judge.me"],
        ad_pixels=["Meta Pixel"],
        primary_email="hi@b.com",
    )
    gap = filter_records([r1, r2], only_shopify=True, only_with_emails=True, required_apps=["Meta Pixel"], excluded_apps=["Klaviyo"])
    assert [r.domain for r in gap] == ["a.com"]

    jpath = export_records_json(gap, tmp_path / "out.json")
    cpath = export_records_csv(gap, tmp_path / "out.csv")
    assert json.loads(jpath.read_text())[0]["domain"] == "a.com"
    assert "a.com" in cpath.read_text()


def test_apify_pay_per_event_pipeline() -> None:
    @dataclasses.dataclass
    class FakeChargeResult:
        charged_count: int
        event_charge_limit_reached: bool

    class FakeLog:
        def info(self, msg: str) -> None:
            pass

        def warning(self, msg: str) -> None:
            pass

    class FakeActor:
        def __init__(self, max_charges: int = 2) -> None:
            self.log = FakeLog()
            self.pushed: list[dict[str, Any]] = []
            self.charges = 0
            self.max_charges = max_charges

        async def get_input(self) -> dict[str, Any]:
            return {
                "domains": ["live1.com", "dead.com", "live2.com", "live3.com"],
                "onlyShopify": True,
            }

        async def charge(self, event_name: str, count: int = 1) -> FakeChargeResult:
            assert event_name == "store-enriched"
            self.charges += count
            reached = self.charges >= self.max_charges
            return FakeChargeResult(charged_count=count, event_charge_limit_reached=reached)

        async def push_data(self, row: dict[str, Any]) -> None:
            self.pushed.append(row)

    async def fake_enrich(domains: list[str], concurrency: int = 10) -> list[StoreRecord]:
        out: list[StoreRecord] = []
        for d in domains:
            if d == "dead.com":
                out.append(StoreRecord(domain=d, is_live=False, is_shopify=False, error="connection_failed"))
            else:
                out.append(StoreRecord(domain=d, is_live=True, is_shopify=True, primary_email=f"hi@{d}"))
        return out

    fake_actor = FakeActor(max_charges=2)
    stats = asyncio.run(execute_actor_pipeline(fake_actor, enrich_batch_fn=fake_enrich))
    # dead.com is skipped ($0 charge); budget stops gracefully after 2 live stores charged
    assert fake_actor.charges == 2
    assert len(fake_actor.pushed) == 2
    assert [row["domain"] for row in fake_actor.pushed] == ["live1.com", "live2.com"]
    assert stats["charged_and_pushed"] == 2

    class UnmonetizedFakeActor(FakeActor):
        async def charge(self, event_name: str, count: int = 1) -> FakeChargeResult:
            return FakeChargeResult(charged_count=0, event_charge_limit_reached=False)

    draft_actor = UnmonetizedFakeActor()
    draft_stats = asyncio.run(execute_actor_pipeline(draft_actor, enrich_batch_fn=fake_enrich))
    assert len(draft_actor.pushed) == 3
    assert draft_stats["charged_and_pushed"] == 3

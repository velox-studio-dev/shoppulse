"""
ShopPulse v1.0 — Tech-Stack, App, BNPL & Ad Pixel Fingerprint Registry.
Built by Velox Studio (veloxstudio.dev@proton.me).
"""

from __future__ import annotations

# 36+ curated e-commerce app & infrastructure signatures mapped to category and substring/regex patterns
APP_SIGNATURES: dict[str, dict[str, object]] = {
    # Email & SMS Lifecycle Marketing (ESPs)
    "Klaviyo": {
        "category": "email_sms",
        "markers": ("static.klaviyo.com", "klaviyo.js", "a.klaviyo.com", "_learnq", "klaviyo-form"),
    },
    "Omnisend": {
        "category": "email_sms",
        "markers": ("omnisrc.com", "omnisend.com", "omnisend-"),
    },
    "Attentive": {
        "category": "email_sms",
        "markers": ("cdn.attn.tv", "attn.tv", "attentivemobile.com"),
    },
    "Postscript": {
        "category": "email_sms",
        "markers": ("sdk.postscript.io", "postscript.io"),
    },
    "Mailchimp": {
        "category": "email_sms",
        "markers": ("chimpstatic.com", "list-manage.com", "mc.us"),
    },
    "Privy": {
        "category": "email_sms",
        "markers": ("widget.privy.com", "privy.com/assets", "privy-popup"),
    },
    "PushOwl": {
        "category": "email_sms",
        "markers": ("cdn.pushowl.com", "pushowl.com"),
    },
    # Customer Support & Helpdesk
    "Gorgias": {
        "category": "helpdesk",
        "markers": ("config.gorgias.chat", "gorgias.chat", "gorgias-chat", "gorgias.io"),
    },
    "Zendesk": {
        "category": "helpdesk",
        "markers": ("static.zdassets.com", "zdassets.com", "zendesk.com/embeddable"),
    },
    "Tidio": {
        "category": "helpdesk",
        "markers": ("code.tidio.co", "tidiochatapi"),
    },
    "Intercom": {
        "category": "helpdesk",
        "markers": ("widget.intercom.io", "intercomsettings"),
    },
    "Re:amaze": {
        "category": "helpdesk",
        "markers": ("cdn.reamaze.com", "reamaze.js"),
    },
    # Subscriptions & Recurring Revenue
    "ReCharge": {
        "category": "subscriptions",
        "markers": ("rechargeassets", "rechargecdn.com", "rechargepayments.com", "rc_container"),
    },
    "Skio": {
        "category": "subscriptions",
        "markers": ("skio.com", "skio-plan-picker", "cdn.skio.com"),
    },
    "Loop Subscriptions": {
        "category": "subscriptions",
        "markers": ("loopwork.co", "loop-subscriptions", "cdn.loopwork.co"),
    },
    "Stay AI": {
        "category": "subscriptions",
        "markers": ("stay.ai", "sdk.stay.ai"),
    },
    # Product Reviews & Social Proof (UGC)
    "Judge.me": {
        "category": "reviews",
        "markers": ("cdn.judge.me", "jdgm-widget", "jdgm-preloader", "judge.me"),
    },
    "Loox": {
        "category": "reviews",
        "markers": ("loox.io", "loox-rating", "loox.js"),
    },
    "Yotpo": {
        "category": "reviews",
        "markers": ("staticw2.yotpo.com", "cdn-widgetsrepository.yotpo.com", "yotpo-widget", "yotpo.com"),
    },
    "Okendo": {
        "category": "reviews",
        "markers": ("cdn-static.okendo.io", "okendo.io", "data-oke-reviews", "okereviews"),
    },
    "Stamped.io": {
        "category": "reviews",
        "markers": ("cdn1.stamped.io", "stamped.io", "stamped-main-widget"),
    },
    "Trustpilot": {
        "category": "reviews",
        "markers": ("widget.trustpilot.com", "trustpilot-widget"),
    },
    "Junip": {
        "category": "reviews",
        "markers": ("juniphq.com", "junip-product-review"),
    },
    # Loyalty, Upsells & Merchandising
    "Smile.io": {
        "category": "loyalty_upsell",
        "markers": ("js.smile.io", "smile-ui", "cdn.sweettooth.io"),
    },
    "LoyaltyLion": {
        "category": "loyalty_upsell",
        "markers": ("sdk.loyaltylion.net", "loyaltylion"),
    },
    "Rebuy": {
        "category": "loyalty_upsell",
        "markers": ("cdn.rebuyengine.com", "rebuy-widget", "rebuyengine.com"),
    },
    # Attribution, Analytics & CRO Heatmaps
    "Triple Whale": {
        "category": "analytics_cro",
        "markers": ("triplewhale.com", "triplepixel", "api.config-security.com"),
    },
    "Elevar": {
        "category": "analytics_cro",
        "markers": ("getelevar.com", "elevar-data-layer", "shopify-gtm-suite"),
    },
    "Northbeam": {
        "category": "analytics_cro",
        "markers": ("j.northbeam.io", "northbeam.io"),
    },
    "Hotjar": {
        "category": "analytics_cro",
        "markers": ("static.hotjar.com", "_hjsettings"),
    },
    "Microsoft Clarity": {
        "category": "analytics_cro",
        "markers": ("clarity.ms/tag/", "www.clarity.ms"),
    },
    # Accelerated Checkout & Buy Now Pay Later (BNPL)
    "Shop Pay": {
        "category": "checkout_bnpl",
        "markers": (
            "shopify-payment-button",
            "shop.app/pay",
            "shopify-accelerated-checkout",
            "shop-pay-instalments",
            '"shoppay"',
            "shop_pay",
        ),
    },
    "Klarna": {
        "category": "checkout_bnpl",
        "markers": ("js.klarna.com", "osm.klarna.com", "klarna-placement", "x.klarnacdn.net"),
    },
    "Afterpay": {
        "category": "checkout_bnpl",
        "markers": ("js.afterpay.com", "static.afterpay.com", "afterpay-placement", "present-afterpay"),
    },
    "Affirm": {
        "category": "checkout_bnpl",
        "markers": ("cdn1.affirm.com", "affirm-as-low-as"),
    },
}

AD_PIXEL_SIGNATURES: dict[str, tuple[str, ...]] = {
    "Meta Pixel": ("connect.facebook.net", "fbevents.js", "fbq('init'", 'fbq("init"'),
    "TikTok Pixel": ("analytics.tiktok.com", "ttq.load("),
    "Pinterest Tag": ("s.pinimg.com/ct/core.js", "pintrk("),
    "Google Tag Manager": ("googletagmanager.com/gtm.js", "gtm-"),
    "Google Ads": ("googleadservices.com/pagead", "googletagmanager.com/gtag/js?id=aw-", "'aw-", '"aw-'),
    "Snapchat Pixel": ("sc-static.net/scevent.min.js", "snaptr("),
    "Reddit Pixel": ("alb.reddit.com/snoo.js", "rdt('init'"),
}

REPEAT_CONSUMABLE_KEYWORDS: tuple[str, ...] = (
    "coffee",
    "espresso",
    "tea",
    "matcha",
    "skin",
    "serum",
    "cleanser",
    "cosmetic",
    "beauty",
    "hair",
    "beard",
    "groom",
    "supplement",
    "vitamin",
    "protein",
    "nutrition",
    "nootropic",
    "wellness",
    "soap",
    "detergent",
    "clean",
    "refill",
    "snack",
    "food",
    "sauce",
    "olive oil",
    "beverage",
    "drink",
    "pet",
    "dog",
    "cat",
)


def detect_stack(html_blob: str) -> tuple[list[str], list[str], dict[str, list[str]]]:
    """
    Scan combined HTML/script content (case-insensitive) and return:
    (installed_apps, ad_pixels, apps_by_category)
    """
    lowered = html_blob.lower()
    installed_apps: list[str] = []
    by_category: dict[str, list[str]] = {}

    for app_name, meta in APP_SIGNATURES.items():
        markers = meta["markers"]  # type: ignore[index]
        cat = str(meta["category"])  # type: ignore[index]
        if any(m in lowered for m in markers):  # type: ignore[union-attr]
            installed_apps.append(app_name)
            by_category.setdefault(cat, []).append(app_name)

    ad_pixels: list[str] = []
    for pixel_name, markers in AD_PIXEL_SIGNATURES.items():
        if any(m in lowered for m in markers):
            ad_pixels.append(pixel_name)

    return installed_apps, ad_pixels, by_category

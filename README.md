# ShopPulse — Real-Time Async Shopify Leads, 38+ Tech-Stack & MX Email Engine

[![Run on Apify](https://img.shields.io/badge/Run%20on-Apify-97d700?logo=apify&logoColor=white)](https://apify.com/velox_studio_dev/shoppulse)


**Stop paying for stale e-commerce CSV dumps where 35% of stores closed last year and half the emails are `sentry.io` or `logo@2x.png`.**

**ShopPulse** (by **Velox Studio**) is a blazing-fast, zero-browser async Python CLI and Apify Actor that discovers and enriches Shopify & D2C storefronts **live at query time**—extracting real-time SKU pricing, fingerprinting **38+ installed apps & ad pixels**, decoding Cloudflare-protected contact emails, verifying **live DNS MX records**, and generating ready-to-send **agency sales pitch angles**.

---

## Why ShopPulse Beats Legacy "Shopify Lead" Scrapers

| Capability | Legacy Static DB Actors (2.5★–3.3★) | **ShopPulse v1.0 (Real-Time Engine)** |
| :--- | :--- | :--- |
| **Store Freshness** | Stale 6–18 month static snapshots (~35% dead domains) | **100% Live HTTP + `2026` catalog activity check** |
| **Dead Domain Billing** | Charges credits even for parked/404 rows | **$0.00 for dead/offline/filtered URLs** (Pay-Per-Live-Store) |
| **Catalog & AOV Math** | Missing or outdated estimates | **Live `/products.json` + JSON-LD fallback** (`min`, `median`, `max` price, SKU count) |
| **Tech-Stack Accuracy** | Delayed historical crawl tags | **Live DOM/script fingerprinting across 38+ apps & ad pixels** |
| **Contact Email Quality** | Polluted with `@sentry.io`, `@wixpress`, `.png` | **Multi-path crawl + Cloudflare `data-cfemail` decoder + noise filter** |
| **Deliverability Proof** | Unverified strings (high bounce risk) | **Live async DNS MX check + Mail Host classification** (`Google Workspace`, `Microsoft 365`, `Zoho`, `Proton`) |
| **Runtime Footprint** | Slow headless Chromium + expensive proxies | **Pure async `httpx` + `dnspython` (~1.2–3.5 stores/sec, zero browser bloat)** |

---

## Real-World Live Benchmark (Verified Live Run)

Executed directly via `shoppulse enrich` + `shoppulse discover "specialty coffee"` with **zero proxies and zero headless browsers**:

| Domain | Shopify | SKUs Sampled | Median Price | Live Detected Stack & Pixels | MX-Verified Email | Mail Host | Agency Score |
| :--- | :---: | :---: | :---: | :--- | :--- | :--- | :---: |
| `deathwishcoffee.com` | Yes | 146 | `$35.00` | Klaviyo, Gorgias, Smile.io, Rebuy, Shop Pay, GTM, Google Ads | `hey@deathwishcoffee.com` | Custom MX | **82 / 100** |
| `allbirds.com` | Yes | 250 | `$88.00` | Attentive, Triple Whale, Shop Pay, GTM | `help@allbirds.com` | Microsoft 365 | **74 / 100** |
| `beardbrand.com` | Yes | 65 | `$35.50` | Klaviyo, ReCharge, Judge.me, Shop Pay, Google Ads | `support@beardbrand.com` | Google Workspace | **65 / 100** |
| `magicmind.com` | Yes | 17 | `$48.00` | Klaviyo, Skio, Judge.me, Rebuy, Shop Pay, GTM, Google Ads | `hello@magicmind.com` | Google Workspace | **65 / 100** |
| `graza.co` | Yes | 82 | `$57.04` | Klaviyo, Postscript, Okendo, Elevar, Shop Pay, GTM | `hello@graza.co` | Google Workspace | **62 / 100** |
| `colourpop.com` | Yes | 250 | `$14.00` | Klaviyo, Attentive, Gorgias, Yotpo, Okendo, Triple Whale, Clarity, Shop Pay | `colourpop@colourpop.com` | Custom MX | **50 / 100** |
| `chamberlaincoffee.com` | Yes | —* | — | Okendo, GTM | `hi@chamberlaincoffee.com` | Google Workspace | **68 / 100** |
| `blueland.com` | Yes | —* | — | GTM | `help@blueland.com` | Google Workspace | **68 / 100** |
| `movementcoffee.com` | Yes | 43 | `$26.00` | Shop Pay, Google Ads *(Discovered via keyword)* | `hello@movementcoffee.com` | Google Workspace | **91 / 100** |
| `casecoffeeroasters.com` | Yes | 250 | `$89.50` | Klaviyo, ReCharge, Shop Pay, GTM *(Discovered via keyword)* | `info@casecoffeeroasters.com` | Google Workspace | **89 / 100** |

*\*Headless/custom storefronts disabling `/products.json` are still verified via Shopify headers, `/meta.json`, and multi-path contact/MX extraction. Full output saved in [`samples/live_verified_sample.json`](./samples/live_verified_sample.json) and [`samples/live_verified_sample.csv`](./samples/live_verified_sample.csv).*

---

## 38+ Fingerprinted Apps, BNPL Providers & Ad Pixels

- **Email & SMS Marketing**: `Klaviyo`, `Omnisend`, `Attentive`, `Postscript`, `Mailchimp`, `Privy`, `PushOwl`
- **Helpdesk & CX Chat**: `Gorgias`, `Zendesk`, `Tidio`, `Intercom`, `Re:amaze`
- **Subscriptions**: `ReCharge`, `Skio`, `Loop Subscriptions`, `Stay AI`
- **Reviews & UGC**: `Judge.me`, `Loox`, `Yotpo`, `Okendo`, `Stamped.io`, `Trustpilot`, `Junip`
- **Loyalty & Upsell**: `Smile.io`, `LoyaltyLion`, `Rebuy`
- **Attribution & CRO**: `Triple Whale`, `Elevar`, `Northbeam`, `Hotjar`, `Microsoft Clarity`
- **Checkout & BNPL**: `Shop Pay`, `Klarna`, `Afterpay`, `Affirm`
- **Ad Pixels & Tags**: `Meta Pixel`, `TikTok Pixel`, `Pinterest Tag`, `Google Tag Manager`, `Google Ads`, `Snapchat Pixel`, `Reddit Pixel`

---

## CLI Quickstart (Open-Core MIT)

### Installation
```bash
git clone https://github.com/velox-studio-dev/shoppulse.git
cd shoppulse
pip install -e .
```

### 1. Enrich Specific Domains or a CSV/TXT List
```bash
shoppulse enrich beardbrand.com deathwishcoffee.com graza.co magicmind.com \
  --output leads.json \
  --csv leads.csv
```

### 2. Discover Live Custom-Domain Shopify Stores by Niche Keyword (No CSV Needed)
```bash
shoppulse discover "specialty coffee" --limit 15 --only-with-emails --csv coffee_leads.csv
```

### 3. Agency Gap Finder (e.g., Stores Running Paid Ads *Without* Klaviyo)
```bash
shoppulse enrich --input raw_domains.csv \
  --only-shopify \
  --only-with-emails \
  --required-app "Google Ads" \
  --excluded-app "Klaviyo" \
  --csv klaviyo_prospects.csv
```

---

## v1.0 Open-Beta Launch Week (Free High-Throughput Access)

During our **v1.0 Launch Week**, both the **CLI (`250` domains/run, `100` discovered stores/query, `25x` concurrency)** and the **Hosted Apify Store Actor** are **100% free to run** while we gather community benchmarks and add requested app signatures!

| Feature | v1.0 Free Launch Edition (MIT) | **ShopPulse Pro (Bulk Agency Tier)** |
| :--- | :---: | :---: |
| **Live Tech-Stack + MX Email Verification** | **Included** | **Included** |
| **Agency `opportunity_score` & `pitch_angles`** | **Included** | **Included** |
| **Domains Enriched per Run** | Up to **250 / run** | **Unlimited (`100,000+` CSV)** |
| **Live Keyword Discovery Limit** | Up to **100 / query** | **Up to `500` / query** |
| **Max Async Concurrency** | **`25x`** | **`50x` High-Throughput** |

*(Need `100,000+` bulk domain runs or custom agency signatures? Open a GitHub Issue or email `veloxstudio.dev@proton.me`.)*

---

## Hosted Apify Store Actor (Zero Local Setup)

Prefer zero local Python setup, scheduled cloud runs, or direct **Clay / Make / Zapier / n8n** integration?
- Run **ShopPulse** directly on **Apify Store** (`velox_studio_dev/shoppulse-shopify-leads-tech-stack`) — **Free during v1.0 Launch Week!**

### Example Apify JSON Input
```json
{
  "domains": ["beardbrand.com", "graza.co"],
  "searchKeywords": ["specialty coffee", "clean skincare"],
  "maxDiscoveredPerKeyword": 50,
  "onlyShopify": true,
  "onlyWithEmails": true,
  "excludedApps": ["Klaviyo"],
  "maxConcurrency": 20
}
```

---

## Output JSON Record Schema

```json
{
  "domain": "graza.co",
  "brand_name": "GRAZA",
  "is_live": true,
  "is_shopify": true,
  "platform": "shopify",
  "currency": "USD",
  "product_count_sampled": 82,
  "min_price": 15.0,
  "median_price": 57.04,
  "max_price": 570.0,
  "is_active_2026": true,
  "installed_apps": ["Klaviyo", "Postscript", "Okendo", "Elevar", "Shop Pay"],
  "ad_pixels": ["Google Tag Manager"],
  "primary_email": "hello@graza.co",
  "email_mx_valid": true,
  "email_provider": "Google Workspace",
  "social_links": {
    "instagram": "https://www.instagram.com/graza",
    "tiktok": "https://www.tiktok.com/@getgraza"
  },
  "opportunity_score": 62,
  "pitch_angles": [
    "Repeat-purchase / consumable catalog without a subscription engine (ReCharge/Skio/Loop) detected — recurring LTV & subscribe-and-save pitch."
  ]
}
```

---

## Responsible Use & Compliance
ShopPulse inspects only publicly accessible storefront metadata, public contact pages, and standard DNS MX records using polite concurrency and standard HTTP timeouts. It never attempts to bypass authentication, paywalls, or anti-bot challenges.

Built and maintained by **Velox Studio** (`veloxstudio.dev@proton.me`).

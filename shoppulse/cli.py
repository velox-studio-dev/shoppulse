"""
ShopPulse v1.0 — Open-Core CLI Interface.
Built by Velox Studio (veloxstudio.dev@proton.me).
"""

from __future__ import annotations

import asyncio
import csv
from pathlib import Path
import sys
import time
import click

from . import __version__
from .engine import (
    StoreRecord,
    discover_shopify_domains,
    enrich_domains,
    export_records_csv,
    export_records_json,
    filter_records,
    normalize_domain,
)
from .license import (
    POLAR_CHECKOUT_URL,
    deactivate_license,
    get_current_license,
    validate_and_activate_key,
)


def _load_domains_from_file(file_path: Path) -> list[str]:
    text = file_path.read_text(encoding="utf-8", errors="ignore")
    if file_path.suffix.lower() == ".csv":
        reader = csv.reader(text.splitlines())
        domains: list[str] = []
        for idx, row in enumerate(reader):
            if not row:
                continue
            first_col = row[0].strip()
            if idx == 0 and first_col.lower() in ("domain", "url", "website", "store", "shop"):
                continue
            if first_col:
                domains.append(first_col)
        return domains

    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _render_table(records: list[StoreRecord], is_pro: bool) -> None:
    if not records:
        click.echo("No stores matched the specified criteria.")
        return

    header = (
        f"{'DOMAIN':<26} {'SHOPIFY':<8} {'SKUs':>5} {'MED $':>8} "
        f"{'APPS':>4} {'PIXELS':>6} {'MX EMAIL':<30} {'SCORE':>5}"
    )
    click.echo("=" * len(header))
    click.echo(header)
    click.echo("-" * len(header))
    for r in records:
        med_str = f"{r.median_price:.2f}" if r.median_price is not None else "-"
        shop_str = "YES" if r.is_shopify else ("LIVE" if r.is_live else "DEAD")
        email_disp = r.primary_email[:28] + (".." if len(r.primary_email) > 28 else "")
        if r.primary_email and r.email_mx_valid:
            email_disp = f"{email_disp}"
        elif not r.primary_email:
            email_disp = "-"
        score_str = str(r.opportunity_score) if r.is_live else "-"
        click.echo(
            f"{r.domain[:25]:<26} {shop_str:<8} {r.product_count_sampled:>5} {med_str:>8} "
            f"{len(r.installed_apps):>4} {len(r.ad_pixels):>6} {email_disp:<30} {score_str:>5}"
        )
    click.echo("=" * len(header))

    live_count = sum(1 for r in records if r.is_live)
    shopify_count = sum(1 for r in records if r.is_shopify)
    mx_count = sum(1 for r in records if r.email_mx_valid)
    click.echo(
        f"Summary: {len(records)} returned | {live_count} live | "
        f"{shopify_count} verified Shopify | {mx_count} MX-verified emails | "
        f"Tier: {'PRO' if is_pro else 'FREE (<=25 domains/run)'}"
    )


@click.group()
@click.version_option(version=__version__, prog_name="ShopPulse (by Velox Studio)")
def main() -> None:
    """ShopPulse — Real-Time Async Shopify & E-Commerce Lead Intelligence Engine."""


@main.command("enrich")
@click.argument("domains", nargs=-1)
@click.option("--input", "-i", "input_file", type=click.Path(exists=True, dir_okay=False), help="Path to .txt or .csv list of domains.")
@click.option("--output", "-o", "json_out", type=click.Path(dir_okay=False), help="Write full enriched JSON output to path.")
@click.option("--csv", "csv_out", type=click.Path(dir_okay=False), help="Write flattened agency-ready CSV output to path.")
@click.option("--concurrency", "-c", default=10, show_default=True, type=int, help="Concurrent async store workers.")
@click.option("--only-shopify", is_flag=True, help="Keep only verified Shopify stores.")
@click.option("--only-with-emails", is_flag=True, help="Keep only stores with extracted contact emails.")
@click.option("--required-app", "required_apps", multiple=True, help="Filter stores having app/pixel (repeatable, e.g. --required-app 'Meta Pixel').")
@click.option("--excluded-app", "excluded_apps", multiple=True, help="Filter stores MISSING app/pixel (e.g. --excluded-app Klaviyo).")
def cmd_enrich(
    domains: tuple[str, ...],
    input_file: str | None,
    json_out: str | None,
    csv_out: str | None,
    concurrency: int,
    only_shopify: bool,
    only_with_emails: bool,
    required_apps: tuple[str, ...],
    excluded_apps: tuple[str, ...],
) -> None:
    """Enrich domains in real time (catalog, pricing, 35+ apps/pixels, MX-verified emails, pitch angles)."""
    raw_list: list[str] = list(domains)
    if input_file:
        raw_list.extend(_load_domains_from_file(Path(input_file)))

    seen: set[str] = set()
    clean_domains: list[str] = []
    for raw in raw_list:
        nd = normalize_domain(raw)
        if nd and nd not in seen:
            seen.add(nd)
            clean_domains.append(nd)

    if not clean_domains:
        raise click.UsageError("Provide at least one domain argument or --input <file>.")

    lic = get_current_license()
    if len(clean_domains) > lic.max_domains_per_run:
        click.echo(
            f"[FREE TIER LIMIT] {len(clean_domains)} domains provided; Free Community Tier caps at "
            f"{lic.max_domains_per_run} domains per run.\n"
            f"  -> Enriching the first {lic.max_domains_per_run} domains now.\n"
            f"  -> Get $29 Lifetime Pro Key: {POLAR_CHECKOUT_URL}\n"
            f"  -> Activate instantly      : shoppulse activate <KEY>",
            err=True,
        )
        clean_domains = clean_domains[: lic.max_domains_per_run]

    eff_concurrency = max(1, min(concurrency, lic.max_concurrency))
    t0 = time.perf_counter()
    click.echo(f"[ShopPulse v{__version__}] Enriching {len(clean_domains)} domain(s) (concurrency={eff_concurrency})...")

    records = asyncio.run(enrich_domains(clean_domains, concurrency=eff_concurrency))
    records = filter_records(
        records,
        only_shopify=only_shopify,
        only_with_emails=only_with_emails,
        required_apps=list(required_apps),
        excluded_apps=list(excluded_apps),
    )

    elapsed = time.perf_counter() - t0
    _render_table(records, is_pro=lic.is_pro)
    click.echo(f"Completed in {elapsed:.2f}s ({len(clean_domains) / max(elapsed, 0.01):.1f} stores/sec).")

    if json_out:
        p = export_records_json(records, json_out)
        click.echo(f"Saved JSON -> {p}")
    if csv_out:
        p = export_records_csv(records, csv_out)
        click.echo(f"Saved CSV  -> {p}")


@main.command("discover")
@click.argument("keyword")
@click.option("--limit", "-l", default=10, show_default=True, type=int, help="Max candidate Shopify domains to discover.")
@click.option("--enrich/--no-enrich", default=True, show_default=True, help="Immediately enrich discovered stores live.")
@click.option("--output", "-o", "json_out", type=click.Path(dir_okay=False), help="Write enriched JSON output to path.")
@click.option("--csv", "csv_out", type=click.Path(dir_okay=False), help="Write enriched CSV output to path.")
@click.option("--only-with-emails", is_flag=True, help="Keep only stores with extracted contact emails.")
@click.option("--concurrency", "-c", default=10, show_default=True, type=int, help="Concurrent async workers.")
def cmd_discover(
    keyword: str,
    limit: int,
    enrich: bool,
    json_out: str | None,
    csv_out: str | None,
    only_with_emails: bool,
    concurrency: int,
) -> None:
    """Discover live Shopify stores by niche keyword (e.g. 'specialty coffee', 'matcha', 'skincare')."""
    lic = get_current_license()
    if limit > lic.max_discover_limit:
        click.echo(
            f"[FREE TIER LIMIT] Requested --limit {limit}; capping discovery at {lic.max_discover_limit} stores.\n"
            f"  -> Unlock 500 stores/query ($29 Pro): {POLAR_CHECKOUT_URL}",
            err=True,
        )
        limit = lic.max_discover_limit

    click.echo(f"[ShopPulse Discovery] Searching live Shopify footprints for keyword: '{keyword}' (limit={limit})...")
    domains = asyncio.run(discover_shopify_domains(keyword=keyword, limit=limit))

    if not domains:
        click.echo("No candidate domains returned from public search index.")
        return

    click.echo(f"Discovered {len(domains)} candidate domain(s): {', '.join(domains[:8])}{'...' if len(domains) > 8 else ''}")

    if not enrich:
        for d in domains:
            click.echo(d)
        return

    eff_concurrency = max(1, min(concurrency, lic.max_concurrency))
    records = asyncio.run(enrich_domains(domains, concurrency=eff_concurrency))
    records = filter_records(records, only_shopify=True, only_with_emails=only_with_emails)
    _render_table(records, is_pro=lic.is_pro)

    if json_out:
        p = export_records_json(records, json_out)
        click.echo(f"Saved JSON -> {p}")
    if csv_out:
        p = export_records_csv(records, csv_out)
        click.echo(f"Saved CSV  -> {p}")


@main.command("activate")
@click.argument("license_key")
@click.option("--org-id", default=None, help="Optional Polar.sh organization UUID override.")
def cmd_activate(license_key: str, org_id: str | None) -> None:
    """Validate and activate a ShopPulse Pro license key via Polar.sh."""
    status = validate_and_activate_key(key=license_key, organization_id=org_id)
    if status.is_pro:
        click.echo(f"[ACTIVATED] {status.message}")
        click.echo(f"  Tier           : PRO ({status.key_masked})")
        click.echo(f"  Max Domains    : Unlimited ({status.max_domains_per_run:,}/run)")
        click.echo(f"  Max Concurrency: {status.max_concurrency}x")
        click.echo(f"  Max Discovery  : {status.max_discover_limit} stores/query")
    else:
        click.echo(f"[ACTIVATION FAILED] {status.message} (status={status.status})", err=True)
        sys.exit(1)


@main.command("deactivate")
def cmd_deactivate() -> None:
    """Remove locally stored ShopPulse Pro license key."""
    removed = deactivate_license()
    if removed:
        click.echo("Local ShopPulse Pro license deactivated. Reverted to Community Free Tier.")
    else:
        click.echo("No active local license file found.")


@main.command("status")
def cmd_status() -> None:
    """Show current ShopPulse tier and operational limits."""
    lic = get_current_license()
    click.echo(f"ShopPulse v{__version__} — Velox Studio")
    click.echo(f"  Active Tier     : {lic.tier.upper()}")
    if lic.key_masked:
        click.echo(f"  License Key     : {lic.key_masked} ({lic.status})")
    click.echo(f"  Domains / Run   : {lic.max_domains_per_run:,}")
    click.echo(f"  Discovery Limit : {lic.max_discover_limit}")
    click.echo(f"  Max Concurrency : {lic.max_concurrency}x")
    click.echo(f"  Note            : {lic.message}")
    if not lic.is_pro:
        click.echo(f"  Upgrade ($29)   : {POLAR_CHECKOUT_URL}")


if __name__ == "__main__":
    main()

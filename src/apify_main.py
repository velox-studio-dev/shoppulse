"""
ShopPulse v1.0 — Turnkey Apify Store Actor Entrypoint (Pay-Per-Event: 'store-enriched').
Charges $0.0029 ONLY for verified live stores matching user filters; dead/offline URLs cost $0.00.
Built by Velox Studio (veloxstudio.dev@proton.me).
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from shoppulse.engine import (
    StoreRecord,
    discover_shopify_domains,
    enrich_domains,
    filter_records,
    normalize_domain,
)


async def execute_actor_pipeline(
    actor_api: Any,
    enrich_batch_fn: Callable[..., Any] = enrich_domains,
    discover_fn: Callable[..., Any] = discover_shopify_domains,
) -> dict[str, int]:
    """
    Core testable Apify Actor pipeline:
    1. Reads input (`domains`, `searchKeywords`, filters, `maxConcurrency`).
    2. Discovers & deduplicates candidate domains.
    3. Enriches stores concurrently in micro-batches so Pay-Per-Event budget limits stop cleanly.
    4. Charges `store-enriched` ($0.0029) ONLY on live stores passing user filters.
    """
    actor_input: dict[str, Any] = await actor_api.get_input() or {}

    raw_domains: list[str] = list(actor_input.get("domains") or [])
    keywords: list[str] = list(actor_input.get("searchKeywords") or [])
    max_per_kw = int(actor_input.get("maxDiscoveredPerKeyword", 25))
    only_shopify = bool(actor_input.get("onlyShopify", False))
    only_with_emails = bool(actor_input.get("onlyWithEmails", False))
    required_apps: list[str] = list(actor_input.get("requiredApps") or [])
    excluded_apps: list[str] = list(actor_input.get("excludedApps") or [])
    concurrency = max(1, min(int(actor_input.get("maxConcurrency", 15)), 50))

    for kw in keywords:
        kw_clean = str(kw).strip()
        if not kw_clean:
            continue
        actor_api.log.info(f"Discovering live Shopify stores for keyword: '{kw_clean}' (max={max_per_kw})")
        found = await discover_fn(kw_clean, limit=max_per_kw)
        actor_api.log.info(f"Discovered {len(found)} candidate domains for '{kw_clean}'.")
        raw_domains.extend(found)

    seen: set[str] = set()
    unique_domains: list[str] = []
    for d in raw_domains:
        nd = normalize_domain(str(d))
        if nd and nd not in seen:
            seen.add(nd)
            unique_domains.append(nd)

    if not unique_domains:
        actor_api.log.warning("No valid domains or discovery keywords provided. Exiting cleanly.")
        return {"processed": 0, "charged_and_pushed": 0, "skipped_dead_or_filtered": 0}

    actor_api.log.info(
        f"Starting ShopPulse real-time enrichment across {len(unique_domains)} unique domain(s) "
        f"(concurrency={concurrency})..."
    )

    stats = {"processed": 0, "charged_and_pushed": 0, "skipped_dead_or_filtered": 0}
    batch_size = max(10, concurrency * 2)

    for offset in range(0, len(unique_domains), batch_size):
        chunk = unique_domains[offset : offset + batch_size]
        records: list[StoreRecord] = await enrich_batch_fn(chunk, concurrency=concurrency)
        stats["processed"] += len(records)

        live_records = [r for r in records if r.is_live]
        matched_records = filter_records(
            live_records,
            only_shopify=only_shopify,
            only_with_emails=only_with_emails,
            required_apps=required_apps,
            excluded_apps=excluded_apps,
        )
        stats["skipped_dead_or_filtered"] += len(records) - len(matched_records)

        budget_reached = False
        for rec in matched_records:
            charge_result = await actor_api.charge(event_name="store-enriched", count=1)
            charged_count = getattr(charge_result, "charged_count", None) if charge_result is not None else None
            limit_hit = bool(getattr(charge_result, "event_charge_limit_reached", False))

            # Before PPE monetization is toggled ON in Apify Console, Actor.charge returns
            # charged_count=0 with event_charge_limit_reached=False. Always push data unless
            # the user's spending limit blocked the charge (limit_hit and charged_count == 0).
            if not (limit_hit and charged_count == 0):
                await actor_api.push_data(rec.to_dict())
                stats["charged_and_pushed"] += 1

            if limit_hit:
                actor_api.log.info(
                    "User's Apify Pay-Per-Event maximum charge budget reached. Stopping run gracefully."
                )
                budget_reached = True
                break

        if budget_reached:
            break

    actor_api.log.info(
        f"ShopPulse complete: {stats['charged_and_pushed']} live stores pushed & charged | "
        f"{stats['skipped_dead_or_filtered']} dead/filtered domains skipped at $0.00 cost."
    )
    return stats


async def main() -> None:
    from apify import Actor  # Imported inside entrypoint so CLI users don't require apify installed

    async with Actor:
        await execute_actor_pipeline(Actor)


if __name__ == "__main__":
    asyncio.run(main())

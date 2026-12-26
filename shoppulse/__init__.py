"""
ShopPulse v1.0 — Real-Time Async Shopify & E-Commerce Intelligence Engine.
Built by Velox Studio (veloxstudio.dev@proton.me).
"""

from .engine import (
    StoreRecord,
    decode_cfemail,
    discover_shopify_domains,
    enrich_domain,
    enrich_domains,
    export_records_csv,
    export_records_json,
    normalize_domain,
    verify_email_mx,
)
from .license import LicenseStatus, get_current_license, validate_and_activate_key

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "StoreRecord",
    "LicenseStatus",
    "decode_cfemail",
    "discover_shopify_domains",
    "enrich_domain",
    "enrich_domains",
    "export_records_csv",
    "export_records_json",
    "get_current_license",
    "normalize_domain",
    "validate_and_activate_key",
    "verify_email_mx",
]

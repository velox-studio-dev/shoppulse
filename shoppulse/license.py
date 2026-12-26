"""
ShopPulse v1.0 — Open-Core Polar.sh License Key Validation & Local Activation Store.
Uses Polar's public Customer Portal license validation endpoint (no secret API token shipped in client).
Built by Velox Studio (veloxstudio.dev@proton.me).
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import httpx

# Live Polar.sh Organization UUID & Checkout Link (Velox Studio)
DEFAULT_POLAR_ORG_ID = "e8372c1b-9cc0-4fbb-863f-988985d73aa5"
POLAR_CHECKOUT_URL = "https://buy.polar.sh/polar_cl_pbb4NBr9q3eBLzJPmaSyj6Y2ThxAdHQnI76AB4It044"
POLAR_VALIDATE_URL = "https://api.polar.sh/v1/customer-portal/license-keys/validate"

FREE_TIER_LIMITS = {
    "tier": "free",
    "max_domains_per_run": 25,
    "max_discover_limit": 15,
    "max_concurrency": 10,
    "include_pitch_angles": True,  # Shown in CLI preview; bulk >25 export requires Pro
}

PRO_TIER_LIMITS = {
    "tier": "pro",
    "max_domains_per_run": 100_000,
    "max_discover_limit": 500,
    "max_concurrency": 50,
    "include_pitch_angles": True,
}


@dataclasses.dataclass
class LicenseStatus:
    is_pro: bool
    tier: str
    key_masked: str
    status: str
    source: str
    expires_at: str | None = None
    max_domains_per_run: int = 25
    max_discover_limit: int = 15
    max_concurrency: int = 10
    message: str = ""

    def to_dict(self) -> dict[str, object]:
        return dataclasses.asdict(self)


def get_config_path() -> Path:
    custom = os.environ.get("SHOPPULSE_CONFIG_DIR")
    base = Path(custom) if custom else (Path.home() / ".config" / "shoppulse")
    base.mkdir(parents=True, exist_ok=True)
    return base / "license.json"


def mask_key(key: str) -> str:
    clean = key.strip()
    if len(clean) <= 10:
        return "***"
    return f"{clean[:7]}...{clean[-4:]}"


def generate_offline_test_key(seed: str = "VELOX-PRO-2026") -> str:
    """
    Generate a deterministic checksummed offline test key (only accepted when
    SHOPPULSE_ALLOW_TEST_KEYS=1 is set in CI / unit tests).
    """
    digest = hashlib.sha256(f"shoppulse-test:{seed}".encode("utf-8")).hexdigest()[:12].upper()
    return f"SP-TEST-{seed.upper()}-{digest}"


def _verify_offline_test_key(key: str) -> bool:
    if os.environ.get("SHOPPULSE_ALLOW_TEST_KEYS") != "1":
        return False
    parts = key.strip().split("-")
    if len(parts) < 4 or parts[0] != "SP" or parts[1] != "TEST":
        return False
    provided_sig = parts[-1]
    seed = "-".join(parts[2:-1])
    expected_sig = hashlib.sha256(f"shoppulse-test:{seed}".encode("utf-8")).hexdigest()[:12].upper()
    return provided_sig == expected_sig


def validate_key_with_polar(
    key: str,
    organization_id: str | None = None,
    timeout: float = 8.0,
) -> LicenseStatus:
    """
    Validate a license key against Polar.sh Customer Portal public endpoint:
    POST https://api.polar.sh/v1/customer-portal/license-keys/validate
    """
    clean_key = key.strip()
    if not clean_key:
        return LicenseStatus(
            is_pro=False,
            tier="free",
            key_masked="",
            status="invalid",
            source="none",
            message="Empty license key.",
        )

    if _verify_offline_test_key(clean_key):
        return LicenseStatus(
            is_pro=True,
            tier="pro",
            key_masked=mask_key(clean_key),
            status="granted",
            source="offline_test_mode",
            max_domains_per_run=int(PRO_TIER_LIMITS["max_domains_per_run"]),
            max_discover_limit=int(PRO_TIER_LIMITS["max_discover_limit"]),
            max_concurrency=int(PRO_TIER_LIMITS["max_concurrency"]),
            message="Pro Tier unlocked via verified offline test key.",
        )

    org_id = (
        organization_id
        or os.environ.get("SHOPPULSE_POLAR_ORG_ID")
        or DEFAULT_POLAR_ORG_ID
    )

    payload = {
        "key": clean_key,
        "organization_id": org_id,
    }

    try:
        with httpx.Client(timeout=timeout, headers={"User-Agent": "ShopPulse-CLI/1.0"}) as client:
            resp = client.post(POLAR_VALIDATE_URL, json=payload)
    except Exception as exc:
        return LicenseStatus(
            is_pro=False,
            tier="free",
            key_masked=mask_key(clean_key),
            status="network_error",
            source="polar_api",
            message=f"Could not reach Polar license server: {exc}",
        )

    if resp.status_code == 200:
        data = resp.json()
        status_val = str(data.get("status", "")).lower()
        expires_at = data.get("expires_at")
        is_active = status_val in ("granted", "active")
        if is_active and expires_at:
            try:
                exp_dt = dt.datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
                if exp_dt < dt.datetime.now(dt.timezone.utc):
                    is_active = False
                    status_val = "expired"
            except ValueError:
                pass

        if is_active:
            return LicenseStatus(
                is_pro=True,
                tier="pro",
                key_masked=mask_key(clean_key),
                status=status_val,
                source="polar_api",
                expires_at=expires_at,
                max_domains_per_run=int(PRO_TIER_LIMITS["max_domains_per_run"]),
                max_discover_limit=int(PRO_TIER_LIMITS["max_discover_limit"]),
                max_concurrency=int(PRO_TIER_LIMITS["max_concurrency"]),
                message="ShopPulse Pro license validated via Polar.sh.",
            )
        return LicenseStatus(
            is_pro=False,
            tier="free",
            key_masked=mask_key(clean_key),
            status=status_val or "revoked",
            source="polar_api",
            expires_at=expires_at,
            message=f"License key is not active (status={status_val}).",
        )

    return LicenseStatus(
        is_pro=False,
        tier="free",
        key_masked=mask_key(clean_key),
        status=f"http_{resp.status_code}",
        source="polar_api",
        message="Invalid or unrecognized Polar.sh license key.",
    )


def validate_and_activate_key(key: str, organization_id: str | None = None) -> LicenseStatus:
    result = validate_key_with_polar(key=key, organization_id=organization_id)
    if result.is_pro:
        cfg_path = get_config_path()
        record = {
            "key": key.strip(),
            "key_masked": result.key_masked,
            "tier": "pro",
            "status": result.status,
            "source": result.source,
            "expires_at": result.expires_at,
            "activated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        cfg_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return result


def deactivate_license() -> bool:
    cfg_path = get_config_path()
    if cfg_path.exists():
        cfg_path.unlink()
        return True
    return False


def get_current_license() -> LicenseStatus:
    env_key = os.environ.get("SHOPPULSE_LICENSE_KEY", "").strip()
    if env_key:
        return validate_key_with_polar(env_key)

    cfg_path = get_config_path()
    if cfg_path.exists():
        try:
            saved = json.loads(cfg_path.read_text(encoding="utf-8"))
            saved_key = str(saved.get("key", "")).strip()
            if saved.get("source") == "offline_test_mode":
                if _verify_offline_test_key(saved_key):
                    return LicenseStatus(
                        is_pro=True,
                        tier="pro",
                        key_masked=mask_key(saved_key),
                        status="granted",
                        source="offline_test_mode",
                        max_domains_per_run=int(PRO_TIER_LIMITS["max_domains_per_run"]),
                        max_discover_limit=int(PRO_TIER_LIMITS["max_discover_limit"]),
                        max_concurrency=int(PRO_TIER_LIMITS["max_concurrency"]),
                        message="ShopPulse Pro active (offline test key).",
                    )
            elif saved.get("tier") == "pro" and saved_key:
                expires_at = saved.get("expires_at")
                if expires_at:
                    exp_dt = dt.datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
                    if exp_dt < dt.datetime.now(dt.timezone.utc):
                        return _free_status("Saved Pro license expired.")
                return LicenseStatus(
                    is_pro=True,
                    tier="pro",
                    key_masked=str(saved.get("key_masked") or mask_key(saved_key)),
                    status=str(saved.get("status", "granted")),
                    source=str(saved.get("source", "polar_api")),
                    expires_at=expires_at,
                    max_domains_per_run=int(PRO_TIER_LIMITS["max_domains_per_run"]),
                    max_discover_limit=int(PRO_TIER_LIMITS["max_discover_limit"]),
                    max_concurrency=int(PRO_TIER_LIMITS["max_concurrency"]),
                    message="ShopPulse Pro active.",
                )
        except Exception:
            pass

    return _free_status("Community Open-Source Tier (up to 25 domains/run).")


def _free_status(msg: str) -> LicenseStatus:
    return LicenseStatus(
        is_pro=False,
        tier="free",
        key_masked="",
        status="community",
        source="free_tier",
        max_domains_per_run=int(FREE_TIER_LIMITS["max_domains_per_run"]),
        max_discover_limit=int(FREE_TIER_LIMITS["max_discover_limit"]),
        max_concurrency=int(FREE_TIER_LIMITS["max_concurrency"]),
        message=msg,
    )

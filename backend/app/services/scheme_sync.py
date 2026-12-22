"""
Async Scheme Sync Worker for Samriddhi.
Fetches scheme updates via httpx from EXTERNAL_SCHEMES_API_URLS / EXTERNAL_SCHEMES_API_URL
(JSON APIs or RSS/Atom XML feeds, with built-in fallback feed), normalizes fields,
computes SHA-256 source_hash to skip unchanged records, and performs PostgreSQL UPSERT
(ON CONFLICT (scheme_code) DO UPDATE).
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import CATEGORY_INCOME_CEILINGS
from app.db.session import SessionLocal
from app.models.scheme import Scheme
from app.services.mock_schemes_feed import DEFAULT_SOURCE_URL, get_mock_schemes_feed

logger = logging.getLogger(__name__)

SECTOR_ICON_MAP = {
    "MICRO": "🛒",
    "MICRO_WOMEN": "👩‍💼",
    "TERM": "🏢",
    "EDU_DOMESTIC": "🎓",
    "EDU_ABROAD": "✈️",
    "GREEN_ENERGY": "🌱",
    "SMALL_BUSINESS": "🔧",
    "SANITATION": "🚛",
    "ARTISAN": "🎨",
    "AGRI_WOMEN": "🌾",
    "HEALTHCARE_PWD": "♿",
    "EV_TRANSPORT": "🛺",
}


def _parse_float(value: Any, default: float) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_int(value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _infer_income_limit(raw: Dict[str, Any], caste_category: str) -> float:
    for key in ("income_limit", "annual_income_limit", "income_ceiling", "max_income"):
        if raw.get(key) is not None and raw.get(key) != "":
            return _parse_float(raw.get(key), CATEGORY_INCOME_CEILINGS.get(caste_category, 500000.0))

    eligibility = str(raw.get("eligibility_criteria") or raw.get("eligibilityCriteria") or "")
    match = re.search(r"₹\s*([\d,]+)", eligibility)
    if match:
        cleaned = match.group(1).replace(",", "")
        parsed = _parse_float(cleaned, 0.0)
        if parsed > 0:
            return parsed

    return float(CATEGORY_INCOME_CEILINGS.get(caste_category, 500000.0))


def compute_scheme_hash(normalized: Dict[str, Any]) -> str:
    """Computes deterministic SHA-256 hash over normalized business fields for diffing."""
    canonical = {
        "scheme_code": normalized["scheme_code"],
        "title": normalized["title"],
        "state": normalized["state"],
        "caste_category": normalized["caste_category"],
        "sector": normalized["sector"],
        "max_loan_amount": round(float(normalized["max_loan_amount"]), 2),
        "interest_rate": round(float(normalized["interest_rate"]), 2),
        "income_limit": round(float(normalized["income_limit"]), 2),
        "source_url": normalized.get("source_url") or "",
        "status": normalized["status"],
        "interest_rate_male": round(float(normalized["interest_rate_male"]), 2),
        "govt_share_percent": round(float(normalized["govt_share_percent"]), 2),
        "beneficiary_margin_percent": round(float(normalized["beneficiary_margin_percent"]), 2),
        "moratorium_months": int(normalized["moratorium_months"]),
        "max_tenure_years": int(normalized["max_tenure_years"]),
        "apex_corp": normalized.get("apex_corp") or "",
        "description": normalized.get("description") or "",
        "eligibility_criteria": normalized.get("eligibility_criteria") or "",
        "icon": normalized.get("icon") or "✨",
    }
    serialized = json.dumps(canonical, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def normalize_scheme(raw: Dict[str, Any], default_source_url: str = DEFAULT_SOURCE_URL) -> Dict[str, Any]:
    """Normalizes an incoming external or fallback scheme JSON object into the `schemes` row shape."""
    scheme_code = str(
        raw.get("scheme_code")
        or raw.get("scheme_id")
        or raw.get("id")
        or ""
    ).strip()
    if not scheme_code:
        raise ValueError("Scheme entry is missing required identifier (`scheme_code` / `scheme_id` / `id`).")

    title = str(
        raw.get("title")
        or raw.get("scheme_name")
        or raw.get("name")
        or scheme_code
    ).strip()

    state = str(
        raw.get("state")
        or raw.get("state_code")
        or raw.get("targetStateCode")
        or "ALL"
    ).strip().upper()

    caste_category = str(
        raw.get("caste_category")
        or raw.get("target_caste")
        or raw.get("targetCaste")
        or "ALL"
    ).strip().upper()

    sector = str(
        raw.get("sector")
        or raw.get("category")
        or raw.get("code")
        or "MICRO"
    ).strip().upper()

    max_loan_amount = _parse_float(
        raw.get("max_loan_amount")
        if raw.get("max_loan_amount") is not None
        else raw.get("max_project_cost")
        if raw.get("max_project_cost") is not None
        else raw.get("maxCost"),
        140000.0,
    )

    interest_rate = _parse_float(
        raw.get("interest_rate")
        if raw.get("interest_rate") is not None
        else raw.get("interest_rate_female")
        if raw.get("interest_rate_female") is not None
        else raw.get("interestFemale"),
        5.5,
    )

    interest_rate_male = _parse_float(
        raw.get("interest_rate_male")
        if raw.get("interest_rate_male") is not None
        else raw.get("interestMale"),
        interest_rate,
    )

    govt_share_percent = _parse_float(
        raw.get("govt_share_percent")
        if raw.get("govt_share_percent") is not None
        else raw.get("govtSharePercent"),
        90.0,
    )

    beneficiary_margin_percent = _parse_float(
        raw.get("beneficiary_margin_percent")
        if raw.get("beneficiary_margin_percent") is not None
        else raw.get("marginPercent"),
        max(0.0, round(100.0 - govt_share_percent, 2)),
    )

    moratorium_months = _parse_int(
        raw.get("moratorium_months")
        if raw.get("moratorium_months") is not None
        else raw.get("moratoriumMonths"),
        3,
    )

    max_tenure_years = _parse_int(
        raw.get("max_tenure_years")
        if raw.get("max_tenure_years") is not None
        else raw.get("repaymentYears"),
        3,
    )

    income_limit = _infer_income_limit(raw, caste_category)

    raw_status = str(raw.get("status") or "active").strip().lower()
    status_val = "draft" if raw_status in ("draft", "inactive", "pending", "archived") else "active"

    source_url = str(
        raw.get("source_url")
        or raw.get("guideline_url")
        or f"{default_source_url.rstrip('/')}/{scheme_code}"
    ).strip()

    apex_corp = str(raw.get("apex_corp") or raw.get("apexCorp") or "SAMRIDDHI").strip()
    description = str(raw.get("description") or "").strip()
    eligibility_criteria = str(
        raw.get("eligibility_criteria")
        or raw.get("eligibilityCriteria")
        or f"{caste_category} Beneficiary, Annual Family Income ≤ ₹ {income_limit:,.0f}"
    ).strip()
    icon = str(raw.get("icon") or SECTOR_ICON_MAP.get(sector, "✨")).strip()

    normalized: Dict[str, Any] = {
        "scheme_code": scheme_code,
        "title": title[:255],
        "state": state[:16],
        "caste_category": caste_category[:32],
        "sector": sector[:64],
        "max_loan_amount": round(max_loan_amount, 2),
        "interest_rate": round(interest_rate, 2),
        "income_limit": round(income_limit, 2),
        "source_url": source_url,
        "status": status_val,
        "interest_rate_male": round(interest_rate_male, 2),
        "govt_share_percent": round(govt_share_percent, 2),
        "beneficiary_margin_percent": round(beneficiary_margin_percent, 2),
        "moratorium_months": moratorium_months,
        "max_tenure_years": max_tenure_years,
        "apex_corp": apex_corp[:64],
        "description": description,
        "eligibility_criteria": eligibility_criteria,
        "icon": icon[:16],
    }
    normalized["source_hash"] = compute_scheme_hash(normalized)
    return normalized


def _extract_scheme_list(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("schemes", "items", "data", "records", "results"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                return [item for item in candidate if isinstance(item, dict)]
    raise ValueError("Unsupported external schemes API payload shape; expected JSON array or {schemes|data|items} wrapper.")


def _parse_feed_urls(api_url: Optional[str]) -> List[str]:
    raw_multi = os.getenv("EXTERNAL_SCHEMES_API_URLS", "") or (settings.EXTERNAL_SCHEMES_API_URLS or "")
    urls: List[str] = []

    if raw_multi.strip():
        for part in raw_multi.split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in urls:
                urls.append(cleaned)

    if api_url and api_url.strip():
        for part in api_url.split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in urls:
                urls.append(cleaned)

    return urls


def _extract_rss_or_atom_schemes(xml_text: str, feed_url: str) -> List[Dict[str, Any]]:
    root = ET.fromstring(xml_text)
    host = urlparse(feed_url).netloc or "rss_feed"
    items: List[Dict[str, Any]] = []

    # RSS 2.0 (<item>) and Atom (<entry>)
    entries = (
        root.findall(".//item")
        or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        or root.findall(".//entry")
    )
    for idx, elem in enumerate(entries):
        def _text(*tags: str) -> str:
            for tag in tags:
                found = elem.find(tag)
                if found is not None:
                    if found.text and found.text.strip():
                        return found.text.strip()
                    href = found.attrib.get("href", "").strip()
                    if href:
                        return href
            return ""

        title = _text("title", "{http://www.w3.org/2005/Atom}title")
        if not title:
            continue
        link = _text("link", "{http://www.w3.org/2005/Atom}link")
        guid = _text("guid", "id", "{http://www.w3.org/2005/Atom}id") or link or f"{host}-{idx}"
        desc = _text("description", "summary", "{http://www.w3.org/2005/Atom}summary")
        pub_date = _text("pubDate", "updated", "{http://www.w3.org/2005/Atom}updated")

        scheme_code = "RSS-" + hashlib.sha256(f"{host}:{guid}:{title}".encode("utf-8")).hexdigest()[:12].upper()
        full_desc = f"{desc} (Published: {pub_date})".strip() if pub_date else desc
        items.append({
            "scheme_code": scheme_code,
            "title": title,
            "state": "ALL",
            "caste_category": "ALL",
            "sector": "MICRO",
            "source_url": link or feed_url,
            "description": full_desc,
            "apex_corp": host[:64],
            "status": "active",
        })
    return items


async def fetch_external_schemes(api_url: str, timeout_seconds: float = 15.0) -> List[Dict[str, Any]]:
    """Asynchronously fetches scheme records (JSON API or RSS/Atom XML) from an external URL."""
    async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True) as client:
        response = await client.get(api_url)
        response.raise_for_status()
        content_type = (response.headers.get("content-type") or "").lower()
        body_text = response.text.lstrip()

        if (
            "xml" in content_type
            or "rss" in content_type
            or body_text.startswith("<?xml")
            or body_text.startswith("<rss")
            or body_text.startswith("<feed")
        ):
            return _extract_rss_or_atom_schemes(body_text, api_url)

        payload = response.json()
        return _extract_scheme_list(payload)


def _upsert_batch(db: Session, batch: List[Dict[str, Any]], now_ts: datetime) -> None:
    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
    rows_with_ts = [{**row, "synced_at": now_ts} for row in batch]

    if dialect_name == "sqlite":
        stmt = sqlite_insert(Scheme).values(rows_with_ts)
    else:
        stmt = pg_insert(Scheme).values(rows_with_ts)

    update_cols = {
        "title": stmt.excluded.title,
        "state": stmt.excluded.state,
        "caste_category": stmt.excluded.caste_category,
        "sector": stmt.excluded.sector,
        "max_loan_amount": stmt.excluded.max_loan_amount,
        "interest_rate": stmt.excluded.interest_rate,
        "income_limit": stmt.excluded.income_limit,
        "source_url": stmt.excluded.source_url,
        "source_hash": stmt.excluded.source_hash,
        "status": stmt.excluded.status,
        "synced_at": stmt.excluded.synced_at,
        "interest_rate_male": stmt.excluded.interest_rate_male,
        "govt_share_percent": stmt.excluded.govt_share_percent,
        "beneficiary_margin_percent": stmt.excluded.beneficiary_margin_percent,
        "moratorium_months": stmt.excluded.moratorium_months,
        "max_tenure_years": stmt.excluded.max_tenure_years,
        "apex_corp": stmt.excluded.apex_corp,
        "description": stmt.excluded.description,
        "eligibility_criteria": stmt.excluded.eligibility_criteria,
        "icon": stmt.excluded.icon,
    }
    upsert_stmt = stmt.on_conflict_do_update(index_elements=["scheme_code"], set_=update_cols)
    db.execute(upsert_stmt)


def upsert_schemes(db: Session, normalized_rows: List[Dict[str, Any]], batch_size: int = 250) -> Dict[str, int]:
    """
    Deduplicates by scheme_code, skips rows whose SHA-256 source_hash is unchanged,
    and executes batched UPSERT (ON CONFLICT (scheme_code) DO UPDATE).
    """
    deduped_by_code: Dict[str, Dict[str, Any]] = {}
    for row in normalized_rows:
        deduped_by_code[row["scheme_code"]] = row

    existing_hashes: Dict[str, str] = {
        code: src_hash for code, src_hash in db.query(Scheme.scheme_code, Scheme.source_hash).all()
    }

    to_upsert: List[Dict[str, Any]] = []
    inserted = 0
    updated = 0
    skipped_unchanged = 0

    for code, row in deduped_by_code.items():
        existing_hash = existing_hashes.get(code)
        if existing_hash == row["source_hash"]:
            skipped_unchanged += 1
            continue
        if existing_hash is None:
            inserted += 1
        else:
            updated += 1
        to_upsert.append(row)

    now_ts = datetime.now(timezone.utc)
    if to_upsert:
        try:
            for idx in range(0, len(to_upsert), batch_size):
                _upsert_batch(db, to_upsert[idx : idx + batch_size], now_ts)
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            raise

    total_in_db = db.query(Scheme).count()
    return {
        "fetched": len(normalized_rows),
        "inserted": inserted,
        "updated": updated,
        "skipped_unchanged": skipped_unchanged,
        "total_in_db": total_in_db,
    }


async def run_scheme_sync(
    db: Optional[Session] = None,
    api_url: Optional[str] = None,
    schemes_override: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Main async sync entry point.
    Fetches from EXTERNAL_SCHEMES_API_URL when configured; otherwise uses the built-in fallback feed.
    On external fetch/network/parse errors, logs the error and preserves the existing DB snapshot.
    """
    owns_session = db is None
    session = db if db is not None else (SessionLocal() if SessionLocal is not None else None)
    now_iso = datetime.now(timezone.utc).isoformat()

    if session is None:
        logger.error("Database session is unavailable; cannot execute scheme sync.")
        return {
            "success": False,
            "status": "database_unavailable",
            "source": "database",
            "fetched": 0,
            "inserted": 0,
            "updated": 0,
            "skipped_unchanged": 0,
            "total_in_db": 0,
            "snapshot_preserved": True,
            "synced_at": now_iso,
            "error": "Database driver or connection is unavailable.",
        }

    configured_url = api_url if api_url is not None else (
        os.getenv("EXTERNAL_SCHEMES_API_URL") or settings.EXTERNAL_SCHEMES_API_URL
    )
    configured_url = configured_url.strip() if isinstance(configured_url, str) and configured_url.strip() else None
    timeout_seconds = float(os.getenv("SYNC_TIMEOUT_SECONDS", settings.SYNC_TIMEOUT_SECONDS))

    feed_urls = _parse_feed_urls(configured_url)
    source_label = "builtin_fallback_feed"
    source_errors: List[str] = []

    try:
        if schemes_override is not None:
            source_label = "direct_override"
            raw_schemes = schemes_override
        elif feed_urls:
            raw_schemes = []
            successful_feeds: List[str] = []
            for url in feed_urls:
                try:
                    fetched = await fetch_external_schemes(url, timeout_seconds=timeout_seconds)
                    raw_schemes.extend(fetched)
                    successful_feeds.append(url)
                except (httpx.TimeoutException, httpx.HTTPError, ET.ParseError, ValueError, TypeError) as exc:
                    logger.warning("Feed sync failed for %s: %s", url, exc)
                    source_errors.append(f"{url}: {exc}")

            if successful_feeds:
                source_label = ",".join(successful_feeds)
            else:
                # All live feeds failed -> preserve existing DB snapshot without overwriting with stale mock
                total_existing = 0
                try:
                    total_existing = session.query(Scheme).count()
                except SQLAlchemyError as db_exc:
                    logger.warning("Could not count existing snapshot after fetch failure: %s", db_exc)
                return {
                    "success": False,
                    "status": "error_preserved_snapshot",
                    "source": ",".join(feed_urls),
                    "fetched": 0,
                    "inserted": 0,
                    "updated": 0,
                    "skipped_unchanged": 0,
                    "total_in_db": total_existing,
                    "snapshot_preserved": True,
                    "synced_at": now_iso,
                    "error": " | ".join(source_errors),
                }
        else:
            raw_schemes = get_mock_schemes_feed()

        default_url = feed_urls[0] if feed_urls else DEFAULT_SOURCE_URL
        normalized_rows = [
            normalize_scheme(item, default_source_url=default_url)
            for item in raw_schemes
        ]
        bind = session.get_bind()
        if bind is not None:
            Scheme.__table__.create(bind=bind, checkfirst=True)
        stats = upsert_schemes(session, normalized_rows)

        logger.info(
            "Scheme sync completed (%s): fetched=%s inserted=%s updated=%s skipped=%s total=%s",
            source_label,
            stats["fetched"],
            stats["inserted"],
            stats["updated"],
            stats["skipped_unchanged"],
            stats["total_in_db"],
        )
        return {
            "success": True,
            "status": "synced",
            "source": source_label,
            "fetched": stats["fetched"],
            "inserted": stats["inserted"],
            "updated": stats["updated"],
            "skipped_unchanged": stats["skipped_unchanged"],
            "total_in_db": stats["total_in_db"],
            "snapshot_preserved": True,
            "synced_at": now_iso,
            "error": " | ".join(source_errors) if source_errors else None,
        }
    except SQLAlchemyError as exc:
        logger.error("Database error during scheme sync (%s): %s", source_label, exc)
        return {
            "success": False,
            "status": "database_error",
            "source": source_label,
            "fetched": 0,
            "inserted": 0,
            "updated": 0,
            "skipped_unchanged": 0,
            "total_in_db": 0,
            "snapshot_preserved": True,
            "synced_at": now_iso,
            "error": str(exc),
        }
    finally:
        if owns_session:
            session.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    result = asyncio.run(run_scheme_sync())
    print(json.dumps(result, indent=2))

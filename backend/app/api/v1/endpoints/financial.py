import logging
import math
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.constants import INDIAN_STATES, STATUTORY_SCHEMES
from app.db.session import get_db
from app.models.scheme import Scheme
from app.schemas.payload import (
    FinancialCalculationRequest,
    FinancialCalculationResponse,
    PaginatedSchemesResponse,
    SchemeItemResponse,
)
from app.services.financial_engine import calculate_amortization
from app.services.matching_engine import recommend_scheme
from app.services.mock_schemes_feed import get_mock_schemes_feed
from app.services.scheme_sync import normalize_scheme

logger = logging.getLogger(__name__)

router = APIRouter()


def _scheme_model_to_dict(row: Scheme) -> Dict[str, Any]:
    return {
        "id": row.id,
        "scheme_code": row.scheme_code,
        "title": row.title,
        "state": row.state,
        "caste_category": row.caste_category,
        "sector": row.sector,
        "max_loan_amount": float(row.max_loan_amount),
        "interest_rate": float(row.interest_rate),
        "income_limit": float(row.income_limit),
        "source_url": row.source_url,
        "source_hash": row.source_hash,
        "status": row.status,
        "synced_at": row.synced_at.isoformat() if row.synced_at else None,
        "interest_rate_male": float(row.interest_rate_male),
        "govt_share_percent": float(row.govt_share_percent),
        "beneficiary_margin_percent": float(row.beneficiary_margin_percent),
        "moratorium_months": int(row.moratorium_months),
        "max_tenure_years": int(row.max_tenure_years),
        "apex_corp": row.apex_corp,
        "description": row.description or "",
        "eligibility_criteria": row.eligibility_criteria or "",
        "icon": row.icon or "✨",
    }


def _scheme_model_to_engine_dict(row: Scheme) -> Dict[str, Any]:
    return {
        "scheme_id": row.scheme_code,
        "scheme_name": row.title,
        "category": row.sector,
        "target_caste": row.caste_category,
        "apex_corp": row.apex_corp or "SAMRIDDHI",
        "max_project_cost": float(row.max_loan_amount),
        "govt_share_percent": float(row.govt_share_percent),
        "beneficiary_margin_percent": float(row.beneficiary_margin_percent),
        "interest_rate_male": float(row.interest_rate_male),
        "interest_rate_female": float(row.interest_rate),
        "moratorium_months": int(row.moratorium_months),
        "max_tenure_years": int(row.max_tenure_years),
        "description": row.description or "",
    }


def _filter_memory_schemes(
    state_val: Optional[str],
    caste_val: Optional[str],
    sector_val: Optional[str],
    keyword_val: Optional[str],
    status_val: Optional[str],
    max_income: Optional[float],
    page: int,
    limit: int,
) -> PaginatedSchemesResponse:
    feed = [normalize_scheme(item) for item in get_mock_schemes_feed()]
    catalog_total = sum(1 for s in feed if status_val in (None, "", "ALL", "all") or s["status"] == status_val)

    filtered: List[Dict[str, Any]] = []
    for s in feed:
        if status_val and status_val.lower() != "all" and s["status"].lower() != status_val.lower():
            continue
        if state_val and state_val != "ALL" and s["state"] not in ("ALL", state_val):
            continue
        if caste_val and caste_val != "ALL":
            sc = s["caste_category"].upper()
            if caste_val == "MINORITY":
                if not sc.startswith("MIN_") and sc != "ALL":
                    continue
            elif sc != caste_val and sc != "ALL":
                continue
        if sector_val and sector_val != "ALL" and s["sector"].upper() != sector_val:
            continue
        if max_income is not None and s["income_limit"] < max_income:
            continue
        if keyword_val:
            q = keyword_val.lower()
            if not (
                q in s["title"].lower()
                or q in s["scheme_code"].lower()
                or q in s["sector"].lower()
                or q in (s.get("description") or "").lower()
                or q in (s.get("apex_corp") or "").lower()
            ):
                continue
        filtered.append(s)

    total = len(filtered)
    total_pages = max(1, math.ceil(total / limit))
    start = (page - 1) * limit
    page_items = filtered[start : start + limit]

    return PaginatedSchemesResponse(
        items=[SchemeItemResponse(**item) for item in page_items],
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
        catalog_total=catalog_total,
        source="fallback_memory",
    )


@router.post("/calculate", response_model=FinancialCalculationResponse)
def compute_amortization_schedule(
    req: FinancialCalculationRequest,
    db: Optional[Session] = Depends(get_db),
):
    """
    Computes Concessional Loan Amortization Schedule across all welfare categories.
    Looks up scheme parameters from PostgreSQL first, falling back to statutory constants.
    """
    custom_scheme = None
    if db is not None:
        try:
            db_scheme = db.query(Scheme).filter(Scheme.scheme_code == req.scheme_id).first()
            if db_scheme is not None:
                custom_scheme = _scheme_model_to_engine_dict(db_scheme)
        except SQLAlchemyError as exc:
            logger.warning("PostgreSQL scheme lookup skipped during calculation: %s", exc)

    return calculate_amortization(
        project_cost=req.project_cost,
        annual_family_income=req.annual_family_income,
        gender=req.gender,
        scheme_id=req.scheme_id,
        custom_scheme=custom_scheme,
        caste_category=req.caste_category,
    )


@router.post("/recommend-scheme")
def match_beneficiary_scheme(payload: Dict[str, Any]):
    """
    Matches applicant social category, activity, cost, gender, and state to recommended scheme.
    """
    gender = payload.get("gender", "FEMALE")
    cost = float(payload.get("project_cost", 140000.0))
    activity = payload.get("activity_purpose", "RETAIL")
    state_code = payload.get("state_code")
    caste_category = payload.get("caste_category", "SC")

    return recommend_scheme(
        gender=gender,
        project_cost=cost,
        activity_purpose=activity,
        state_code=state_code,
        caste_category=caste_category,
    )


@router.get("/schemes", response_model=PaginatedSchemesResponse)
def get_all_statutory_schemes(
    state: Optional[str] = Query(default=None),
    caste_category: Optional[str] = Query(default=None),
    sector: Optional[str] = Query(default=None),
    keyword: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default="active"),
    max_income: Optional[float] = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1, le=500),
    # Legacy query parameter aliases for backward compatibility
    state_code: Optional[str] = Query(default=None),
    target_caste: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Optional[Session] = Depends(get_db),
):
    """
    Queries PostgreSQL `schemes` table with B-Tree indexed filters (`state`, `caste_category`,
    `sector`, `income_limit`), keyword search, and pagination (`page`, `limit=12`).
    Falls back gracefully to the built-in catalog when PostgreSQL is unavailable.
    """
    eff_state = (state or state_code or "").strip().upper() or None
    eff_caste = (caste_category or target_caste or "").strip().upper() or None
    eff_sector = (sector or category or "").strip().upper() or None
    eff_keyword = (keyword or search or "").strip() or None
    eff_status = (status or "active").strip().lower()

    if db is None:
        return _filter_memory_schemes(
            eff_state, eff_caste, eff_sector, eff_keyword, eff_status, max_income, page, limit
        )

    try:
        base_query = db.query(Scheme)
        if eff_status != "all":
            catalog_total = base_query.filter(Scheme.status == eff_status).count()
            query = base_query.filter(Scheme.status == eff_status)
        else:
            catalog_total = base_query.count()
            query = base_query

        if eff_state and eff_state != "ALL":
            query = query.filter(Scheme.state.in_(["ALL", eff_state]))

        if eff_caste and eff_caste != "ALL":
            if eff_caste == "MINORITY":
                query = query.filter(or_(Scheme.caste_category.like("MIN_%"), Scheme.caste_category == "ALL"))
            else:
                query = query.filter(Scheme.caste_category.in_(["ALL", eff_caste]))

        if eff_sector and eff_sector != "ALL":
            query = query.filter(Scheme.sector == eff_sector)

        if max_income is not None:
            query = query.filter(Scheme.income_limit >= max_income)

        if eff_keyword:
            pattern = f"%{eff_keyword}%"
            query = query.filter(
                or_(
                    Scheme.title.ilike(pattern),
                    Scheme.scheme_code.ilike(pattern),
                    Scheme.sector.ilike(pattern),
                    Scheme.description.ilike(pattern),
                    Scheme.apex_corp.ilike(pattern),
                )
            )

        total = query.count()
        total_pages = max(1, math.ceil(total / limit))
        offset_val = (page - 1) * limit
        rows = query.order_by(Scheme.id.asc()).offset(offset_val).limit(limit).all()

        return PaginatedSchemesResponse(
            items=[SchemeItemResponse(**_scheme_model_to_dict(r)) for r in rows],
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
            catalog_total=catalog_total,
            source="postgresql",
        )
    except SQLAlchemyError as exc:
        logger.warning("PostgreSQL query failed on /financial/schemes; using memory fallback: %s", exc)
        return _filter_memory_schemes(
            eff_state, eff_caste, eff_sector, eff_keyword, eff_status, max_income, page, limit
        )


@router.get("/states")
def get_all_indian_states():
    """Returns directory of all 28 Indian States & UTs."""
    return INDIAN_STATES

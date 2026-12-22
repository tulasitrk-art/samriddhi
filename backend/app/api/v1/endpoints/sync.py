import hmac
import os
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.payload import SyncSchemesResponse
from app.services.scheme_sync import run_scheme_sync

router = APIRouter()


def _verify_admin_sync_key(
    request: Request,
    admin_sync_key: Optional[str] = Header(default=None, alias="ADMIN_SYNC_KEY"),
    x_admin_sync_key: Optional[str] = Header(default=None, alias="X-Admin-Sync-Key"),
) -> str:
    provided_key = (
        admin_sync_key
        or x_admin_sync_key
        or request.headers.get("ADMIN_SYNC_KEY")
        or request.headers.get("X-ADMIN-SYNC-KEY")
    )
    expected_key = os.getenv("ADMIN_SYNC_KEY", settings.ADMIN_SYNC_KEY)

    if not provided_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing ADMIN_SYNC_KEY header.",
        )

    if not hmac.compare_digest(provided_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid ADMIN_SYNC_KEY credential.",
        )

    return provided_key


@router.post("/sync-schemes", response_model=SyncSchemesResponse)
async def trigger_scheme_sync(
    api_url: Optional[str] = Query(
        default=None,
        description="Optional override URL for the external schemes JSON feed (defaults to EXTERNAL_SCHEMES_API_URL).",
    ),
    _: str = Depends(_verify_admin_sync_key),
    db: Optional[Session] = Depends(get_db),
):
    """
    Protected administrative endpoint to manually trigger the asynchronous scheme sync worker.
    Requires the `ADMIN_SYNC_KEY` header.
    """
    result = await run_scheme_sync(db=db, api_url=api_url)
    return SyncSchemesResponse(**result)

from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.auth import AuthUser, get_current_user
from app.core.responses import success_response
from app.db.session import get_db
from app.schemas.common import ErrorEnvelope, SuccessEnvelope
from app.schemas.dashboard import DashboardOut
from app.services.dashboard_service import DEFAULT_OVERVIEW_SYMBOLS, DashboardService

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


def get_dashboard_service(db: Session = Depends(get_db)) -> DashboardService:
    return DashboardService(db)


def _parse_symbols(raw: Optional[str]) -> tuple[str, ...]:
    if not raw or not raw.strip():
        return DEFAULT_OVERVIEW_SYMBOLS
    parsed = [part.strip().upper() for part in raw.split(",") if part.strip()]
    return tuple(parsed[:10]) if parsed else DEFAULT_OVERVIEW_SYMBOLS


@router.get(
    "",
    response_model=SuccessEnvelope[DashboardOut],
    responses={
        401: {"model": ErrorEnvelope, "description": "Missing, invalid, or expired access token"},
    },
    summary="Aggregate per-user dashboard widgets with partial-failure isolation",
)
def get_dashboard(
    symbols: Optional[str] = Query(
        default=None,
        description="Optional comma-separated ticker symbols for market overview (max 10).",
    ),
    user: AuthUser = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
    service: DashboardService = Depends(get_dashboard_service),
) -> dict[str, Any]:
    dashboard = service.get_dashboard(
        user_id=user.id,
        authorization_header=authorization,
        symbols=_parse_symbols(symbols),
    )
    return success_response(dashboard)
"""FastAPI routers for notification-service."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import Principal, get_current_principal
from app.database import get_db
from app.schemas import NotificationDTO
from app.services import NotificationService

router = APIRouter()


def get_notification_service() -> NotificationService:
    return NotificationService()


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "notification-service"}


@router.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/notifications", response_model=list[NotificationDTO])
def list_notifications(
    booking_id: UUID | None = Query(default=None),
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: NotificationService = Depends(get_notification_service),
) -> list[NotificationDTO]:
    items = service.list_notifications(
        db,
        principal=principal,
        booking_id=str(booking_id) if booking_id else None,
    )
    return [NotificationDTO.model_validate(item) for item in items]


@router.get("/notifications/{notification_id}", response_model=NotificationDTO)
def get_notification(
    notification_id: UUID,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationDTO:
    item = service.get_notification_for_principal(db, str(notification_id), principal)
    return NotificationDTO.model_validate(item)

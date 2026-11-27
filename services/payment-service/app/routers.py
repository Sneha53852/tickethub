"""FastAPI routers for payment-service."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import Principal, get_current_principal
from app.database import get_db
from app.schemas import PaymentCreateRequest, PaymentDTO, WebhookAckResponse
from app.services import PaymentService

router = APIRouter()


def get_payment_service() -> PaymentService:
    return PaymentService()


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "payment-service"}


@router.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.post("/payments", response_model=PaymentDTO, status_code=201)
def create_payment(
    payload: PaymentCreateRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentDTO:
    payment = service.initiate_payment(
        db,
        principal=principal,
        booking_id=str(payload.booking_id),
        simulate_outcome=payload.simulate_outcome,
    )
    return PaymentDTO.model_validate(payment)


@router.get("/payments/{payment_id}", response_model=PaymentDTO)
def get_payment(
    payment_id: UUID,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentDTO:
    payment = service.get_payment_for_principal(db, str(payment_id), principal)
    return PaymentDTO.model_validate(payment)


@router.post("/payments/webhook", response_model=WebhookAckResponse)
async def payment_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None),
    x_razorpay_event_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
) -> WebhookAckResponse:
    raw_body = await request.body()
    result = service.handle_razorpay_webhook(
        db,
        raw_body=raw_body,
        signature=x_razorpay_signature,
        event_id=x_razorpay_event_id,
    )
    return WebhookAckResponse(**result)

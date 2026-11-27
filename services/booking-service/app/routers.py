"""FastAPI routers for booking-service."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import Principal, get_current_principal, verify_internal_token
from app.database import get_db
from app.repositories import BookingRepository
from app.schemas import BookingCreateRequest, BookingDTO, SeatStatesResponse
from app.services import BookingService

router = APIRouter()


def get_booking_service() -> BookingService:
    return BookingService()


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "booking-service"}


@router.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.post("/bookings", response_model=BookingDTO, status_code=201)
def create_booking(
    payload: BookingCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: BookingService = Depends(get_booking_service),
) -> JSONResponse:
    body, status_code = service.reserve_seats(
        db,
        principal=principal,
        show_id=payload.show_id,
        seat_ids=payload.seat_ids,
        idempotency_key=idempotency_key or "",
    )
    return JSONResponse(status_code=status_code, content=body)


@router.get("/bookings/{booking_id}", response_model=BookingDTO)
def get_booking(
    booking_id: UUID,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: BookingService = Depends(get_booking_service),
) -> BookingDTO:
    booking = service.get_booking_for_principal(db, str(booking_id), principal)
    return BookingDTO.model_validate(booking)


@router.post("/bookings/{booking_id}/cancel", response_model=BookingDTO)
def cancel_booking(
    booking_id: UUID,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    service: BookingService = Depends(get_booking_service),
) -> BookingDTO:
    booking = service.cancel_booking(db, str(booking_id), principal)
    return BookingDTO.model_validate(booking)


@router.get(
    "/internal/shows/{show_id}/seat-states",
    response_model=SeatStatesResponse,
    dependencies=[Depends(verify_internal_token)],
)
def internal_show_seat_states(show_id: UUID, db: Session = Depends(get_db)) -> SeatStatesResponse:
    states = BookingRepository.get_active_seat_states(db, str(show_id))
    return SeatStatesResponse(show_id=str(show_id), seat_states=states)


@router.get(
    "/internal/bookings/{booking_id}",
    response_model=BookingDTO,
    dependencies=[Depends(verify_internal_token)],
)
def internal_get_booking(booking_id: UUID, db: Session = Depends(get_db)) -> BookingDTO:
    booking = BookingRepository.get_booking(db, str(booking_id))
    if booking is None:
        from app.exceptions import DomainError

        raise DomainError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} was not found.")
    return BookingDTO.model_validate(booking)


@router.post(
    "/internal/bookings/{booking_id}/confirm",
    response_model=BookingDTO,
    dependencies=[Depends(verify_internal_token)],
)
def internal_confirm_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    service: BookingService = Depends(get_booking_service),
) -> BookingDTO:
    booking = service.confirm_booking(db, str(booking_id))
    return BookingDTO.model_validate(booking)


@router.post(
    "/internal/bookings/{booking_id}/fail-payment",
    response_model=BookingDTO,
    dependencies=[Depends(verify_internal_token)],
)
def internal_fail_payment_booking(
    booking_id: UUID,
    db: Session = Depends(get_db),
    service: BookingService = Depends(get_booking_service),
) -> BookingDTO:
    booking = service.fail_payment_booking(db, str(booking_id))
    return BookingDTO.model_validate(booking)

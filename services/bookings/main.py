"""Bookings API (v1 and v2 from the same code; SERVICE_VERSION picks one).

v2 adds ancillaries and self-service options, so Kong's canary plugin can shift
traffic from v1 to v2 and the difference is visible in the response.
"""
import os
import random
import string
from copy import deepcopy
from datetime import date as Date, datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from shared import airline_data as data

VERSION = os.getenv("SERVICE_VERSION", "v1")

app = FastAPI(
    title="SkyLink Bookings API",
    version="2.0.0" if VERSION == "v2" else "1.0.0",
    description="Create, read and rebook SkyLink Air bookings. Mock data for the Kong POC.",
)

BOOKINGS = data.seed_bookings()


class Passenger(BaseModel):
    first_name: str = Field(..., examples=["Maria"])
    last_name: str = Field(..., examples=["Garcia"])
    email: str = Field(..., examples=["maria.garcia@example.com"])
    phone: str | None = None
    passport_number: str | None = None
    loyalty_id: str | None = None


class BookingRequest(BaseModel):
    flight_number: str = Field(..., examples=["SL101"])
    date: Date
    cabin: str = Field("ECONOMY", pattern="^(ECONOMY|PREMIUM|BUSINESS)$")
    passenger: Passenger


class RebookRequest(BaseModel):
    new_flight_number: str = Field(..., examples=["SL206"])
    new_date: Date | None = None


@app.middleware("http")
async def version_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Service-Version"] = VERSION
    return response


def render(booking: dict) -> dict:
    out = deepcopy(booking)
    status = data.flight_status(booking["flight_number"])
    flight = data.get_flight(booking["flight_number"])
    out["flight"] = {**flight, **status}
    out["service_version"] = VERSION
    if VERSION == "v2":
        out["ancillaries"] = {"checked_bags": 1 if booking["cabin"] == "ECONOMY" else 2,
                              "seat_selection": booking["cabin"] != "ECONOMY",
                              "lounge_access": booking["cabin"] == "BUSINESS"}
        out["self_service_options"] = (["REBOOK", "REFUND_REQUEST", "MEAL_VOUCHER"]
                                       if status["status"] != "ON_TIME" else ["CHANGE_SEAT", "ADD_BAG"])
    return out


def get_or_404(pnr: str) -> dict:
    booking = BOOKINGS.get(pnr.upper())
    if booking is None:
        raise HTTPException(status_code=404, detail=f"Booking {pnr} not found")
    return booking


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": "bookings", "version": VERSION}


@app.get("/bookings/{pnr}", tags=["bookings"], summary="Get a booking by PNR")
def get_booking(pnr: str):
    return render(get_or_404(pnr))


@app.post("/bookings", tags=["bookings"], status_code=201, summary="Create a booking")
def create_booking(req: BookingRequest):
    if data.get_flight(req.flight_number) is None:
        raise HTTPException(status_code=422, detail=f"Unknown flight {req.flight_number}")
    pnr = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    BOOKINGS[pnr] = {"pnr": pnr, "flight_number": req.flight_number.upper(), "date": req.date.isoformat(),
                     "cabin": req.cabin, "status": "CONFIRMED", "passenger": req.passenger.model_dump()}
    return render(BOOKINGS[pnr])


@app.post("/bookings/{pnr}/rebook", tags=["bookings"], summary="Move a booking to another flight")
def rebook(pnr: str, req: RebookRequest):
    booking = get_or_404(pnr)
    new_flight = data.get_flight(req.new_flight_number)
    if new_flight is None:
        raise HTTPException(status_code=422, detail=f"Unknown flight {req.new_flight_number}")
    old_flight = data.get_flight(booking["flight_number"])
    if new_flight["destination"] != old_flight["destination"]:
        raise HTTPException(status_code=422, detail="New flight must go to the same destination")
    if data.flight_status(new_flight["flight_number"])["status"] == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cannot rebook onto a cancelled flight")
    booking.setdefault("history", []).append({
        "from_flight": booking["flight_number"], "from_date": booking["date"],
        "at": datetime.now(timezone.utc).isoformat(),
    })
    booking["flight_number"] = new_flight["flight_number"]
    if req.new_date:
        booking["date"] = req.new_date.isoformat()
    booking["status"] = "REBOOKED"
    return render(booking)

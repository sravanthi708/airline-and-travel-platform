"""Check-in API: online check-in and boarding passes (mock data).

Reads bookings from the Bookings service over HTTP, as a real microservice would.
"""
import os
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from shared import airline_data as data

BOOKINGS_URL = os.getenv("BOOKINGS_URL", "http://localhost:8002")

app = FastAPI(
    title="SkyLink Check-in API",
    version="1.0.0",
    description="Online check-in and boarding passes for SkyLink Air. Mock data for the Kong POC.",
)

BOARDING_PASSES: dict[str, dict] = {}


class CheckinRequest(BaseModel):
    pnr: str = Field(..., examples=["DEF456"])
    last_name: str = Field(..., examples=["Chen"])


def fetch_booking(pnr: str) -> dict | None:
    try:
        r = httpx.get(f"{BOOKINGS_URL}/bookings/{pnr}", timeout=5)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Bookings service unavailable: {exc}") from exc
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": "checkin"}


@app.post("/checkin", tags=["checkin"], summary="Check in and get a boarding pass")
def check_in(req: CheckinRequest):
    pnr = req.pnr.upper()
    booking = fetch_booking(pnr)
    if booking is None:
        raise HTTPException(status_code=404, detail=f"Booking {pnr} not found")
    # Checked on every call, also after check-in: the PNR alone must never return a boarding pass.
    if booking["passenger"]["last_name"].lower() != req.last_name.strip().lower():
        raise HTTPException(status_code=403, detail="Last name does not match the booking")
    if pnr in BOARDING_PASSES:
        return BOARDING_PASSES[pnr]
    status = data.flight_status(booking["flight_number"])
    if status["status"] == "CANCELLED":
        raise HTTPException(status_code=409, detail=f"Flight {booking['flight_number']} is cancelled; please rebook first")

    flight = data.get_flight(booking["flight_number"])
    hh, mm = map(int, flight["departure_time"].split(":"))
    departure = datetime.fromisoformat(booking["date"]).replace(hour=hh, minute=mm, tzinfo=timezone.utc)
    departure += timedelta(minutes=status["delay_minutes"] or 0)
    seq = len(BOARDING_PASSES) + 1
    row = 3 if booking["cabin"] == "BUSINESS" else 12 if booking["cabin"] == "PREMIUM" else 30
    BOARDING_PASSES[pnr] = {
        "pnr": pnr,
        "passenger_name": f"{booking['passenger']['last_name'].upper()}/{booking['passenger']['first_name'].upper()}",
        "flight_number": flight["flight_number"],
        "origin": flight["origin"],
        "destination": flight["destination"],
        "departure": departure.isoformat(),
        "boarding_time": (departure - timedelta(minutes=40)).isoformat(),
        "gate": f"B{(int(flight['flight_number'][2:]) % 40) + 1}",
        "seat": f"{row + seq % 10}{'ACDF'[seq % 4]}",
        "cabin": booking["cabin"],
        "sequence": seq,
        "barcode": f"M1{pnr}{flight['flight_number']}{seq:03d}",
        "flight_status": status["status"],
    }
    return BOARDING_PASSES[pnr]


@app.get("/checkin/{pnr}", tags=["checkin"], summary="Get the boarding pass for a checked-in booking")
def get_boarding_pass(pnr: str):
    bp = BOARDING_PASSES.get(pnr.upper())
    if bp is None:
        raise HTTPException(status_code=404, detail=f"No check-in found for {pnr}")
    return bp

"""Mock data for the SkyLink Air POC.

Everything in this file is invented. SkyLink Air is a fictional airline used to
demonstrate Kong Gateway and Kong AI Gateway; no real people, bookings or flights.
"""
from __future__ import annotations

import copy
from datetime import date

AIRLINE = {"name": "SkyLink Air", "code": "SL"}

AIRPORTS = {
    "JFK": "New York JFK",
    "LHR": "London Heathrow",
    "DXB": "Dubai International",
    "SIN": "Singapore Changi",
    "DEL": "Delhi Indira Gandhi",
    "BOM": "Mumbai Chhatrapati Shivaji",
    "SFO": "San Francisco",
}

CABIN_MULTIPLIER = {"ECONOMY": 1.0, "PREMIUM": 1.8, "BUSINESS": 3.5}

# Daily schedule. departure_time is local time; the date comes from the request.
SCHEDULE = [
    {"flight_number": "SL101", "origin": "JFK", "destination": "LHR", "departure_time": "08:15", "duration_minutes": 415, "aircraft": "A350-900", "base_fare_usd": 640},
    {"flight_number": "SL105", "origin": "JFK", "destination": "LHR", "departure_time": "19:30", "duration_minutes": 410, "aircraft": "B787-9", "base_fare_usd": 590},
    {"flight_number": "SL202", "origin": "LHR", "destination": "DXB", "departure_time": "10:40", "duration_minutes": 400, "aircraft": "A380-800", "base_fare_usd": 520},
    {"flight_number": "SL206", "origin": "LHR", "destination": "DXB", "departure_time": "21:05", "duration_minutes": 395, "aircraft": "B777-300ER", "base_fare_usd": 480},
    {"flight_number": "SL303", "origin": "DXB", "destination": "SIN", "departure_time": "02:50", "duration_minutes": 445, "aircraft": "A350-900", "base_fare_usd": 450},
    {"flight_number": "SL307", "origin": "DXB", "destination": "SIN", "departure_time": "14:20", "duration_minutes": 440, "aircraft": "B787-9", "base_fare_usd": 470},
    {"flight_number": "SL404", "origin": "DEL", "destination": "BOM", "departure_time": "06:00", "duration_minutes": 130, "aircraft": "A321neo", "base_fare_usd": 95},
    {"flight_number": "SL408", "origin": "DEL", "destination": "BOM", "departure_time": "18:45", "duration_minutes": 135, "aircraft": "A321neo", "base_fare_usd": 110},
    {"flight_number": "SL505", "origin": "SFO", "destination": "JFK", "departure_time": "07:00", "duration_minutes": 330, "aircraft": "B737 MAX 8", "base_fare_usd": 310},
]

# Live operational problems. A flight not listed here is on time.
DISRUPTIONS = {
    "SL202": {"status": "DELAYED", "delay_minutes": 180, "reason": "WEATHER",
              "detail": "Dense fog at London Heathrow is reducing arrival and departure rates."},
    "SL303": {"status": "CANCELLED", "delay_minutes": None, "reason": "STRIKE",
              "detail": "Ground handling staff strike at Dubai International."},
    "SL404": {"status": "DELAYED", "delay_minutes": 45, "reason": "TECHNICAL",
              "detail": "Late arrival of the inbound aircraft."},
}

_BOOKINGS = {
    "ABC123": {"pnr": "ABC123", "flight_number": "SL202", "date": "2026-12-10", "cabin": "ECONOMY", "status": "CONFIRMED",
               "passenger": {"first_name": "Maria", "last_name": "Garcia", "email": "maria.garcia@example.com",
                             "phone": "+44 7700 900123", "passport_number": "X1234567", "loyalty_id": "SL-1000234"}},
    "XYZ789": {"pnr": "XYZ789", "flight_number": "SL303", "date": "2026-12-11", "cabin": "BUSINESS", "status": "CONFIRMED",
               "passenger": {"first_name": "Arjun", "last_name": "Mehta", "email": "arjun.mehta@example.com",
                             "phone": "+91 98100 00042", "passport_number": "Z7654321", "loyalty_id": "SL-1000567"}},
    "DEF456": {"pnr": "DEF456", "flight_number": "SL101", "date": "2026-12-12", "cabin": "PREMIUM", "status": "CONFIRMED",
               "passenger": {"first_name": "James", "last_name": "Chen", "email": "james.chen@example.com",
                             "phone": "+1 212 555 0147", "passport_number": "P2468135", "loyalty_id": None}},
    "GHI012": {"pnr": "GHI012", "flight_number": "SL404", "date": "2026-12-10", "cabin": "ECONOMY", "status": "CONFIRMED",
               "passenger": {"first_name": "Priya", "last_name": "Sharma", "email": "priya.sharma@example.com",
                             "phone": "+91 99200 00077", "passport_number": "K1357924", "loyalty_id": "SL-1000890"}},
}


def get_flight(flight_number: str) -> dict | None:
    flight_number = flight_number.upper()
    return next((f for f in SCHEDULE if f["flight_number"] == flight_number), None)


def find_flights(origin: str, destination: str) -> list[dict]:
    return [f for f in SCHEDULE if f["origin"] == origin.upper() and f["destination"] == destination.upper()]


def flight_status(flight_number: str) -> dict:
    flight_number = flight_number.upper()
    d = DISRUPTIONS.get(flight_number)
    if d is None:
        return {"flight_number": flight_number, "status": "ON_TIME", "delay_minutes": 0, "reason": None, "detail": None}
    return {"flight_number": flight_number, **d}


def fare(flight: dict, cabin: str, on: date) -> int:
    """Deterministic fare, so cached and uncached responses can be compared."""
    return round(flight["base_fare_usd"] * CABIN_MULTIPLIER[cabin] + (on.day % 5) * 15)


def seats_left(flight_number: str, on: date) -> int:
    return (int(flight_number[2:]) + on.day * 7) % 40 + 1


def seed_bookings() -> dict:
    """A fresh copy of the sample bookings; each service keeps its own in memory."""
    return copy.deepcopy(_BOOKINGS)

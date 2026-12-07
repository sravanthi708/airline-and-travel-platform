"""Flight Search API: search the schedule and read live flight status (mock data)."""
from datetime import date as Date, datetime, timezone

from fastapi import FastAPI, HTTPException, Query

from shared import airline_data as data

app = FastAPI(
    title="SkyLink Flight Search API",
    version="1.0.0",
    description="Search SkyLink Air flights and check live flight status. Mock data for the Kong POC.",
)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": "flight-search"}


@app.get("/flights/search", tags=["flights"], summary="Search flights between two airports")
def search_flights(
    origin: str = Query(..., min_length=3, max_length=3, description="IATA code", examples=["LHR"]),
    destination: str = Query(..., min_length=3, max_length=3, description="IATA code", examples=["DXB"]),
    date: Date = Query(..., description="Travel date (YYYY-MM-DD)", examples=["2026-12-10"]),
    cabin: str = Query("ECONOMY", pattern="^(ECONOMY|PREMIUM|BUSINESS)$"),
):
    results = []
    for f in data.find_flights(origin, destination):
        status = data.flight_status(f["flight_number"])
        results.append({
            **f,
            "date": date.isoformat(),
            "cabin": cabin,
            "fare_usd": data.fare(f, cabin, date),
            "seats_left": data.seats_left(f["flight_number"], date),
            "status": status["status"],
            "delay_minutes": status["delay_minutes"],
        })
    return {
        "origin": origin.upper(),
        "destination": destination.upper(),
        "date": date.isoformat(),
        "count": len(results),
        "flights": results,
        # Changes on every upstream call, so a cached response is easy to spot.
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/flights/{flight_number}/status", tags=["flights"], summary="Live status of one flight")
def get_flight_status(flight_number: str):
    flight = data.get_flight(flight_number)
    if flight is None:
        raise HTTPException(status_code=404, detail=f"Flight {flight_number} not found")
    return {**flight, **data.flight_status(flight_number)}


@app.get("/disruptions", tags=["flights"], summary="All flights currently delayed or cancelled")
def list_disruptions():
    items = [{**data.get_flight(fn), **data.flight_status(fn)} for fn in data.DISRUPTIONS]
    return {"count": len(items), "disruptions": items}

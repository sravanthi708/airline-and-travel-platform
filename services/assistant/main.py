"""AI Disruption Assistant.

Gathers facts from the airline APIs (booking, flight status, alternatives), then asks
an LLM to explain the options. The LLM is only ever reached through Kong AI Gateway
(AI_GATEWAY_URL), which applies OIDC auth, prompt guards, token limits and logging.
If the gateway refuses or is down, the assistant answers from the facts alone.
"""
import json
import os
import re
import time
from datetime import date as Date, timedelta
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

FLIGHTS_URL = os.getenv("FLIGHTS_URL", "http://localhost:8001")
BOOKINGS_URL = os.getenv("BOOKINGS_URL", "http://localhost:8002")
# Kong AI Gateway route (OpenAI-compatible). For local runs without Kong this can
# point straight at Ollama: http://localhost:11434/v1/chat/completions
AI_GATEWAY_URL = os.getenv("AI_GATEWAY_URL", "http://localhost:8000/ai/disruption/chat")
# The AI route is protected by OpenID Connect: the assistant is the Keycloak client
# "assistant-service" and sends a client-credentials token. Unset = no auth (local runs).
AI_TOKEN_URL = os.getenv("AI_TOKEN_URL", "")
AI_CLIENT_ID = os.getenv("AI_CLIENT_ID", "assistant-service")
AI_CLIENT_SECRET = os.getenv("AI_CLIENT_SECRET", "")
# Empty = let Kong choose the model (ai-proxy-advanced balances and fails over between targets).
AI_MODEL = os.getenv("AI_MODEL", "")
AI_TIMEOUT = float(os.getenv("AI_TIMEOUT", "60"))

LANGUAGES = {"en": "English", "es": "Spanish"}
STATIC = Path(__file__).parent / "static"

app = FastAPI(
    title="SkyLink Disruption Assistant API",
    version="1.0.0",
    description="AI assistant that helps customers and agents during flight disruptions.",
)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000, examples=["My flight is delayed, what are my options?"])
    pnr: str | None = Field(None, pattern="^[A-Za-z0-9]{6}$", description="6-character booking reference",
                            examples=["ABC123"])
    language: str = Field("en", pattern="^(en|es)$")


async def _get(client: httpx.AsyncClient, url: str, **params) -> dict | None:
    try:
        r = await client.get(url, params=params or None, timeout=5)
        return r.json() if r.status_code == 200 else None
    except httpx.HTTPError:
        return None


async def build_context(pnr: str | None) -> dict:
    """Collect the facts the LLM may use. Passenger PII is dropped here, before any LLM call."""
    async with httpx.AsyncClient() as client:
        ctx: dict = {}
        disruptions = await _get(client, f"{FLIGHTS_URL}/disruptions")
        ctx["current_disruptions"] = [
            {k: d[k] for k in ("flight_number", "origin", "destination", "status", "delay_minutes", "reason", "detail")}
            for d in (disruptions or {}).get("disruptions", [])
        ]
        if not pnr:
            return ctx
        booking = await _get(client, f"{BOOKINGS_URL}/bookings/{pnr.upper()}")
        if booking is None:
            ctx["booking"] = None
            ctx["note"] = f"No booking found for reference {pnr.upper()}."
            return ctx
        flight = booking["flight"]
        ctx["booking"] = {
            "pnr": booking["pnr"],
            "passenger_first_name": booking["passenger"]["first_name"],
            "cabin": booking["cabin"],
            "date": booking["date"],
            "flight": {k: flight.get(k) for k in ("flight_number", "origin", "destination", "departure_time",
                                                    "status", "delay_minutes", "reason", "detail")},
        }
        if flight["status"] != "ON_TIME":
            alternatives = []
            day = Date.fromisoformat(booking["date"])
            for d in (day, day + timedelta(days=1)):
                res = await _get(client, f"{FLIGHTS_URL}/flights/search", origin=flight["origin"],
                                 destination=flight["destination"], date=d.isoformat(), cabin=booking["cabin"])
                for f in (res or {}).get("flights", []):
                    if f["flight_number"] != flight["flight_number"] and f["status"] != "CANCELLED":
                        alternatives.append({k: f[k] for k in ("flight_number", "date", "departure_time",
                                                               "status", "seats_left", "fare_usd")})
            ctx["rebooking_options"] = alternatives
        return ctx


def build_messages(req: ChatRequest, ctx: dict) -> list[dict]:
    language = LANGUAGES[req.language]
    return [
        {"role": "system", "content": (
            "You are the SkyLink Air disruption assistant. Help the customer understand their flight "
            "disruption and their options. Use only the facts in the CONTEXT JSON; if something is not "
            "in it, say you do not know. Never invent flights, prices or policies. Keep answers short "
            f"(under 120 words) and answer in {language}.")},
        # Context and question go in one user message: Kong's semantic cache and prompt
        # guard look at the last user message, so answers are cached per booking.
        {"role": "user", "content": "CONTEXT:\n" + json.dumps(ctx, ensure_ascii=False)
                                    + "\n\nQUESTION:\n" + req.message},
    ]


_token: dict = {"value": None, "expires": 0.0}


async def get_access_token(client: httpx.AsyncClient, force: bool = False) -> str | None:
    """Client-credentials token from Keycloak, cached until 30 s before it expires."""
    if not AI_TOKEN_URL:
        return None
    if not force and _token["value"] and time.time() < _token["expires"]:
        return _token["value"]
    r = await client.post(AI_TOKEN_URL, timeout=10, data={
        "grant_type": "client_credentials", "client_id": AI_CLIENT_ID, "client_secret": AI_CLIENT_SECRET})
    r.raise_for_status()
    data = r.json()
    _token.update(value=data["access_token"], expires=time.time() + data.get("expires_in", 300) - 30)
    return _token["value"]


async def call_llm(messages: list[dict]) -> dict:
    """Send the chat request to Kong AI Gateway. Returns {reply, source, usage, model}."""
    body = {"messages": messages}
    if AI_MODEL:
        body["model"] = AI_MODEL
    try:
        async with httpx.AsyncClient() as client:
            for attempt in (1, 2):
                headers = {"Content-Type": "application/json"}
                token = await get_access_token(client, force=attempt == 2)
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                r = await client.post(AI_GATEWAY_URL, json=body, headers=headers, timeout=AI_TIMEOUT)
                if r.status_code != 401 or not token:
                    break
    except httpx.HTTPError as exc:
        return {"reply": None, "source": "gateway-unreachable", "error": str(exc)}
    if r.status_code == 401:
        return {"reply": None, "source": "gateway-unauthorized", "error": "AI gateway rejected the assistant's token"}
    if r.status_code == 429:
        return {"reply": None, "source": "gateway-rate-limited", "error": "AI usage limit reached"}
    if r.status_code in (400, 403):
        return {"reply": None, "source": "gateway-blocked", "error": r.text[:300]}
    if r.status_code != 200:
        return {"reply": None, "source": "gateway-error", "error": f"HTTP {r.status_code}: {r.text[:300]}"}
    payload = r.json()
    return {
        "reply": payload["choices"][0]["message"]["content"],
        "source": "llm",
        "model": payload.get("model"),
        "usage": payload.get("usage"),
        # Set by Kong's ai-semantic-cache plugin: Hit, Miss or Bypass.
        "cache": r.headers.get("x-cache-status"),
    }


# Rule-based fallback: the question is sorted by keywords (English and Spanish word stems).
_GREETING = re.compile(r"^\W*(hi|hello|hey|hola|good (morning|afternoon|evening)|buenos d[ií]as|buenas( tardes| noches)?"
                       r"|thanks?( you)?|gracias)\W*$", re.I)
_ON_TOPIC = re.compile(r"\b(flight|delay|late|cancel|rebook|re-book|option|status|booking|reservation|depart|arriv"
                       r"|gate|seat|connect|alternativ|disrupt|change|next|reschedul|miss|stuck|wait"
                       r"|vuelo|retras|reserva|opci|cambi|salida|llegada|puerta|asiento|siguiente)", re.I)
# Travel questions this POC has no data for: answered with a hand-off to an agent.
_NO_DATA = re.compile(r"\b(food|meal|eat|drink|snack|hungry|baggage|luggage|bag|suitcase|refund|compensat|money"
                      r"|voucher|hotel|lounge|wifi|wi-fi|pet|wheelchair|visa|passport|insurance|upgrade|price|fare"
                      r"|comida|equipaje|maleta|reembolso|compensaci|hotel|precio)", re.I)


def fallback_reply(ctx: dict, language: str, message: str = "", source: str = "") -> str:
    """Rule-based answer from the facts, used when the AI gateway does not answer."""
    es = language == "es"
    if source == "gateway-blocked":
        return ("Lo siento, no puedo ayudar con esa solicitud. Puedo informarle sobre su vuelo y sus opciones."
                if es else "Sorry, I can't help with that request. I can tell you about your flight and your options.")
    if message and not _GREETING.match(message) and not _ON_TOPIC.search(message):
        if _NO_DATA.search(message):
            return ("No tengo esa información. Un agente de SkyLink Air puede ayudarle en el aeropuerto o por teléfono."
                    if es else "I don't have information about that. A SkyLink Air agent can help you at the "
                               "airport or by phone. I can tell you about your flight status and rebooking options.")
        return ("Solo puedo ayudar con interrupciones de vuelos de SkyLink Air: estado del vuelo, retrasos, "
                "cancelaciones y opciones de cambio." if es else
                "I can only help with SkyLink Air flight disruptions: your flight status, delays, cancellations "
                "and rebooking options. Try \"What are my options?\"")
    booking = ctx.get("booking")
    if booking:
        f = booking["flight"]
        if f["status"] == "ON_TIME":
            return (f"Su vuelo {f['flight_number']} opera a tiempo." if es
                    else f"Your flight {f['flight_number']} is on time.")
        what = ((f"retrasado {f['delay_minutes']} minutos" if es else f"delayed by {f['delay_minutes']} minutes")
                if f["status"] == "DELAYED" else ("cancelado" if es else "cancelled"))
        lines = [f"{'Su vuelo' if es else 'Your flight'} {f['flight_number']} "
                 f"{'está' if es else 'is'} {what}: {f['detail']}"]
        opts = ctx.get("rebooking_options") or []
        if opts:
            lines.append("Opciones de cambio:" if es else "Rebooking options:")
            lines += [f"- {o['flight_number']} {o['date']} {o['departure_time']} ({o['seats_left']} seats)" for o in opts]
        return "\n".join(lines)
    if ctx.get("note"):
        return ctx["note"]
    items = ctx.get("current_disruptions") or []
    if not items:
        return "No hay interrupciones activas." if es else "There are no active disruptions."
    head = "Interrupciones activas:" if es else "Current disruptions:"
    return head + "\n" + "\n".join(f"- {d['flight_number']} {d['origin']}-{d['destination']}: {d['status']} ({d['reason']})"
                                   for d in items)


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok", "service": "assistant"}


@app.get("/", include_in_schema=False)
@app.get("/assistant", include_in_schema=False)
def chat_page():
    # Served at /assistant too, so the page works unchanged behind the Kong route /assistant.
    return FileResponse(STATIC / "index.html")


@app.post("/assistant/chat", tags=["assistant"], summary="Ask the disruption assistant")
async def chat(req: ChatRequest):
    ctx = await build_context(req.pnr)
    result = await call_llm(build_messages(req, ctx))
    if result["reply"] is None:
        result["reply"] = fallback_reply(ctx, req.language, req.message, result["source"])
    return {**result, "context": ctx}

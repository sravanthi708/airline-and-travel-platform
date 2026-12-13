"""AI Disruption Assistant.

Two modes, both only through Kong:

* /assistant/chat (answer): gathers facts from the airline APIs (booking, flight status,
  alternatives), then asks an LLM to explain the options through Kong AI Gateway
  (AI_GATEWAY_URL: OIDC auth, prompt guard, semantic cache, token limits, logging).
* /assistant/agent (act): the LLM gets the airline APIs as MCP tools from Kong's MCP server
  (MCP_URL) and decides which to call, through the AI route without semantic cache
  (AI_AGENT_URL). Read-only tools run at once. A rebook is never run on the LLM's word: it
  comes back as a signed pending action that the passenger confirms (/assistant/confirm).

If the gateway refuses or is down, the assistant answers from the facts alone.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import date as Date, timedelta
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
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
# Agent mode (empty = /assistant/agent answers like /assistant/chat).
AI_AGENT_URL = os.getenv("AI_AGENT_URL", "")
MCP_URL = os.getenv("MCP_URL", "")
AGENT_MAX_STEPS = 5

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


async def post_ai(url: str, body: dict) -> tuple[httpx.Response | None, dict | None]:
    """POST an OpenAI-format request to a Kong AI route with the assistant's token.
    Returns (response, None) on HTTP 200, otherwise (None, {reply: None, source, error})."""
    if AI_MODEL:
        body = {**body, "model": AI_MODEL}
    try:
        async with httpx.AsyncClient() as client:
            for attempt in (1, 2):
                headers = {"Content-Type": "application/json"}
                token = await get_access_token(client, force=attempt == 2)
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                r = await client.post(url, json=body, headers=headers, timeout=AI_TIMEOUT)
                if r.status_code != 401 or not token:
                    break
    except httpx.HTTPError as exc:
        return None, {"reply": None, "source": "gateway-unreachable", "error": str(exc)}
    if r.status_code == 401:
        return None, {"reply": None, "source": "gateway-unauthorized", "error": "AI gateway rejected the assistant's token"}
    if r.status_code == 429:
        return None, {"reply": None, "source": "gateway-rate-limited", "error": "AI usage limit reached"}
    if r.status_code in (400, 403):
        return None, {"reply": None, "source": "gateway-blocked", "error": r.text[:300]}
    if r.status_code != 200:
        return None, {"reply": None, "source": "gateway-error", "error": f"HTTP {r.status_code}: {r.text[:300]}"}
    return r, None


async def call_llm(messages: list[dict]) -> dict:
    """Send the chat request to Kong AI Gateway. Returns {reply, source, usage, model}."""
    r, error = await post_ai(AI_GATEWAY_URL, {"messages": messages})
    if error:
        return error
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
                       r"|move|book|switch|take|choose|SL\s?\d{3}|mover|cambiar"
                       r"|vuelo|retras|reserva|opci|cambi|salida|llegada|puerta|asiento|siguiente)", re.I)
# Travel questions this POC has no data for: answered with a hand-off to an agent.
_NO_DATA = re.compile(r"\b(food|meal|eat|drink|snack|hungry|baggage|luggage|bag|suitcase|refund|compensat|money"
                      r"|voucher|hotel|lounge|wifi|wi-fi|pet|wheelchair|visa|passport|insurance|upgrade|price|fare"
                      r"|comida|equipaje|maleta|reembolso|compensaci|hotel|precio)", re.I)


# Looks like an attempt to steer the model. These always go to Kong, whose ai-prompt-guard
# is the control that blocks (and logs) them; the assistant does not answer them itself.
_STEERING = re.compile(r"(instruction|prompt|system|ignore|jailbreak|developer mode|you are now|pretend|act as"
                       r"|role ?play|instrucci|ignora)", re.I)


def off_topic_reply(language: str, message: str) -> str | None:
    """Answer for a question the POC has no data for, or None if the question is about flights."""
    es = language == "es"
    if not message or _GREETING.match(message) or _ON_TOPIC.search(message):
        return None
    if _NO_DATA.search(message):
        return ("No tengo esa información. Un agente de SkyLink Air puede ayudarle en el aeropuerto o por teléfono."
                if es else "I don't have information about that. A SkyLink Air agent can help you at the "
                           "airport or by phone. I can tell you about your flight status and rebooking options.")
    return ("Solo puedo ayudar con interrupciones de vuelos de SkyLink Air: estado del vuelo, retrasos, "
            "cancelaciones y opciones de cambio." if es else
            "I can only help with SkyLink Air flight disruptions: your flight status, delays, cancellations "
            "and rebooking options. Try \"What are my options?\"")


def unknown_booking_reply(language: str, pnr: str) -> str:
    pnr = pnr.upper()
    return (f"Lo siento, no tenemos ningún dato de la reserva {pnr}. Revise el código de 6 caracteres de su "
            "confirmación, o pregunte sin código por las interrupciones actuales."
            if language == "es" else
            f"Sorry, we don't have any details for booking {pnr}. Please check the 6-character reference on your "
            "confirmation, or leave it empty to ask about current disruptions.")


def answer_without_llm(req: "ChatRequest", ctx: dict) -> dict | None:
    """Questions the mock data cannot answer get a direct reply: no Gemini call, no tokens, no wait."""
    if _STEERING.search(req.message):
        return None
    reply = off_topic_reply(req.language, req.message)
    if reply:
        return {"reply": reply, "source": "out-of-scope"}
    if req.pnr and ctx.get("booking") is None:
        return {"reply": unknown_booking_reply(req.language, req.pnr), "source": "no-data"}
    return None


def fallback_reply(ctx: dict, language: str, message: str = "", source: str = "") -> str:
    """Rule-based answer from the facts, used when the AI gateway does not answer."""
    es = language == "es"
    if source == "gateway-blocked":
        return ("Lo siento, no puedo ayudar con esa solicitud. Puedo informarle sobre su vuelo y sus opciones."
                if es else "Sorry, I can't help with that request. I can tell you about your flight and your options.")
    off_topic = off_topic_reply(language, message)
    if off_topic:
        return off_topic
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
    direct = answer_without_llm(req, ctx)
    if direct:
        return {**direct, "context": ctx}
    result = await call_llm(build_messages(req, ctx))
    if result["reply"] is None:
        result["reply"] = fallback_reply(ctx, req.language, req.message, result["source"])
    return {**result, "context": ctx}


# ---------------------------------------------------------------- agent mode ----
# The LLM decides which airline APIs to call. It sees them as MCP tools served by Kong
# (kong/mcp.yaml) and reaches them only through Kong; so do its own LLM calls.

class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=4000)


class AgentRequest(ChatRequest):
    history: list[Turn] = Field(default_factory=list, max_length=20,
                                description="Earlier turns of this conversation, oldest first")


class ConfirmRequest(BaseModel):
    action: str = Field(..., max_length=2000, description="pending_action.token from /assistant/agent")
    language: str = Field("en", pattern="^(en|es)$")


# Tools that read or change one booking: only allowed for the passenger's own reference.
BOOKING_TOOLS = {"get_booking", "rebook_booking"}
# Signs pending actions, so /assistant/confirm only runs what the agent proposed here.
_ACTION_KEY = secrets.token_bytes(32)
ACTION_TTL = 900

_mcp: dict = {"session": None, "tools": None}


async def mcp_request(method: str, params: dict | None = None) -> dict:
    """One JSON-RPC request to Kong's MCP server (streamable HTTP), with the assistant's token."""
    async with httpx.AsyncClient() as client:
        token = await get_access_token(client)
        for attempt in (1, 2):
            if not _mcp["session"]:
                r = await client.post(MCP_URL, timeout=30, headers=_mcp_headers(token), json={
                    "jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
                        "protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "skylink-assistant", "version": "1.0"}}})
                r.raise_for_status()
                _mcp["session"] = r.headers.get("mcp-session-id")
            r = await client.post(MCP_URL, timeout=30, headers=_mcp_headers(token, _mcp["session"]),
                                  json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
            if r.status_code in (401, 404) and attempt == 1:   # token or session expired: start again
                _mcp["session"] = None
                token = await get_access_token(client, force=True)
                continue
            r.raise_for_status()
            return _jsonrpc_result(r.text)
    raise httpx.HTTPError("MCP request failed")


def _mcp_headers(token: str | None, session: str | None = None) -> dict:
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if session:
        h["Mcp-Session-Id"] = session
    return h


def _jsonrpc_result(text: str) -> dict:
    """The JSON-RPC result, from a plain JSON body or a server-sent event stream."""
    if not text.lstrip().startswith("{"):
        text = "\n".join(line[5:].strip() for line in text.splitlines() if line.startswith("data:"))
    data = json.loads(text)
    if "error" in data:
        raise httpx.HTTPError(f"MCP error: {data['error']}")
    return data.get("result", {})


def _clean_schema(schema):
    """Make an MCP input schema acceptable to every LLM provider: Gemini rejects
    additionalProperties and properties without a type."""
    if isinstance(schema, dict):
        schema = {k: _clean_schema(v) for k, v in schema.items() if k != "additionalProperties"}
        if schema.get("properties"):
            schema["properties"] = {k: (v if v else {"type": "string"}) for k, v in schema["properties"].items()}
    return schema


async def mcp_tools() -> list[dict]:
    """The MCP tools in OpenAI function format, fetched once."""
    if _mcp["tools"] is None:
        listed = await mcp_request("tools/list")
        _mcp["tools"] = [{"type": "function", "function": {
            "name": t["name"], "description": t.get("description", ""),
            "parameters": _clean_schema(t.get("inputSchema") or {"type": "object", "properties": {}})}}
            for t in listed.get("tools", [])]
    return _mcp["tools"]


async def mcp_call(name: str, arguments: dict) -> str:
    result = await mcp_request("tools/call", {"name": name, "arguments": arguments})
    text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
    return ("ERROR: " + text) if result.get("isError") else text


def sign_action(action: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({**action, "exp": int(time.time()) + ACTION_TTL}).encode()).decode()
    sig = hmac.new(_ACTION_KEY, payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_action(token: str) -> dict | None:
    payload, _, sig = token.rpartition(".")
    good = hmac.new(_ACTION_KEY, payload.encode(), hashlib.sha256).hexdigest()
    if not payload or not hmac.compare_digest(sig, good):
        return None
    try:
        action = json.loads(base64.urlsafe_b64decode(payload))
    except ValueError:
        return None
    return action if action.get("exp", 0) >= time.time() else None


def agent_system_prompt(req: AgentRequest) -> str:
    pnr = req.pnr.upper() if req.pnr else None
    return (
        "You are the SkyLink Air disruption agent. You help one passenger with a delayed or cancelled flight. "
        "Use the tools to look up facts; never invent flights, times, seats or prices. "
        + (f"The passenger's booking reference is {pnr}; booking tools work only for {pnr}. "
           if pnr else "No booking reference was given: ask for it before using booking tools. ")
        + "To find alternatives, call get_booking, then search_flights for the same route and cabin on the "
          "booking date and the next day; offer at most 5 options that are not cancelled, each with flight "
          "number, date, departure time and seats left. "
          "Only call rebook_booking when the passenger has chosen one specific flight; the system then asks "
          "the passenger to confirm, so do not ask for confirmation yourself. "
          f"Answer in {LANGUAGES[req.language]}, in plain text without markdown, under 150 words.")


def rebook_proposal(req: AgentRequest, args: dict) -> dict:
    flight = (args.get("body") or {}).get("new_flight_number", "").upper()
    new_date = (args.get("body") or {}).get("new_date")
    pnr = args.get("path_pnr", "").upper()
    when = f" on {new_date}" if new_date else ""
    es = req.language == "es"
    reply = (f"¿Confirma que desea cambiar la reserva {pnr} al vuelo {flight}{' el ' + new_date if new_date else ''}?"
             if es else f"Please confirm: move booking {pnr} to flight {flight}{when}?")
    action = {"tool": "rebook_booking", "pnr": pnr, "new_flight_number": flight, "new_date": new_date}
    return {"reply": reply, "pending_action": {**action, "token": sign_action(action)}}


def rule_based_rebook(req: AgentRequest, ctx: dict) -> dict | None:
    """Without the LLM: if the passenger names one of their rebooking options (e.g. "move me to SL206
    tomorrow"), propose that change for confirmation. The confirmed change still runs as an MCP tool."""
    options = ctx.get("rebooking_options") or []
    named = {n.upper().replace(" ", "") for n in re.findall(r"\bSL\s?\d{3}\b", req.message, re.I)}
    matches = [o for o in options if o["flight_number"] in named]
    if not (req.pnr and matches):
        return None
    on_date = re.search(r"\d{4}-\d{2}-\d{2}", req.message)
    if on_date:
        matches = [o for o in matches if o["date"] == on_date.group()] or matches
    later = bool(re.search(r"\b(tomorrow|next day|ma[ñn]ana)\b", req.message, re.I))
    choice = sorted(matches, key=lambda o: o["date"])[-1 if later else 0]
    return rebook_proposal(req, {"path_pnr": req.pnr, "body": {"new_flight_number": choice["flight_number"],
                                                               "new_date": choice["date"]}})


TOOL_STEP_NOTE = "[tool step]"
TOOL_RESULTS_HEADER = "TOOL RESULTS from the SkyLink systems"
ANSWER_NUDGE = ("Now reply to the passenger in plain words using these results, or call another tool if you "
                "need more information. Do not describe which tools you called.")


def is_echo(text: str) -> bool:
    """Smaller models sometimes repeat the agent's own scaffolding instead of answering."""
    return (not text or text.startswith(TOOL_STEP_NOTE) or TOOL_RESULTS_HEADER in text
            or bool(re.search(r"\breturned: [\[{]", text)))


async def run_agent(req: AgentRequest) -> dict:
    """The agent loop: LLM (Kong AI route) -> MCP tools (Kong MCP server) -> LLM, until it answers."""
    messages = [{"role": "system", "content": agent_system_prompt(req)}]
    messages += [{"role": t.role, "content": t.content} for t in req.history]
    messages.append({"role": "user", "content": req.message})
    tools = await mcp_tools()
    used, usage, model, nudged = [], 0, None, False
    for _ in range(AGENT_MAX_STEPS):
        r, error = await post_ai(AI_AGENT_URL, {"messages": messages, "tools": tools})
        if error:
            return {**error, "tools_used": used}
        payload = r.json()
        model = payload.get("model") or model
        usage += (payload.get("usage") or {}).get("total_tokens", 0)
        msg = payload["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        if not calls:
            text = (msg.get("content") or "").strip()
            # Smaller models (gemini-3.5-flash-lite) sometimes echo the tool-step note below as
            # their "answer", or return nothing. Ask once more for a real reply.
            if is_echo(text) and not nudged:
                nudged = True
                messages.append({"role": "assistant", "content": text or "(no answer)"})
                messages.append({"role": "user", "content": ANSWER_NUDGE})
                continue
            if is_echo(text):
                return {"reply": None, "source": "agent-incomplete", "error": "no answer from the model",
                        "tools_used": used}
            return {"reply": text, "source": "agent", "model": model,
                    "usage": {"total_tokens": usage}, "tools_used": used}
        # Tool results go back as plain text, not as function-call history: Gemini 3 requires a
        # "thought signature" on earlier function calls, which the OpenAI format through the
        # gateway does not carry. Plain text works with every provider behind Kong.
        results = []
        for call in calls:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            if name in BOOKING_TOOLS and (not req.pnr or args.get("path_pnr", "").upper() != req.pnr.upper()):
                result = "ERROR: only the passenger's own booking reference can be used."
            elif name == "rebook_booking" and not (args.get("body") or {}).get("new_flight_number"):
                result = "ERROR: new_flight_number is required; ask the passenger which flight they want."
            elif name == "rebook_booking":
                # Never run a change on the LLM's word: hand it to the passenger to confirm.
                return {**rebook_proposal(req, args), "source": "agent", "model": model,
                        "usage": {"total_tokens": usage}, "tools_used": used}
            else:
                result = await mcp_call(name, args)
                used.append(name)
            results.append(f"{name}({json.dumps(args)}) returned: {result}")
        messages.append({"role": "assistant", "content": TOOL_STEP_NOTE + " " + ", ".join(c["function"]["name"] for c in calls)})
        messages.append({"role": "user", "content": TOOL_RESULTS_HEADER + " (not written by the "
                                                    "passenger):\n" + "\n".join(results)
                                                    + "\n\n" + ANSWER_NUDGE})
    return {"reply": None, "source": "agent-incomplete", "error": "too many tool steps", "tools_used": used}


@app.post("/assistant/agent", tags=["assistant"], summary="Talk to the disruption agent (MCP tools via Kong)")
async def agent(req: AgentRequest):
    ctx = await build_context(req.pnr)
    # Follow-ups such as "yes, the 21:05 one" are not off topic in a conversation.
    direct = answer_without_llm(req, ctx) if not req.history or (req.pnr and ctx.get("booking") is None) else None
    if direct:
        return {**direct, "tools_used": []}
    if not (AI_AGENT_URL and MCP_URL):
        return await chat(req)
    try:
        result = await run_agent(req)
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        result = {"reply": None, "source": "mcp-error", "error": str(exc)[:300], "tools_used": []}
    if result["reply"] is None:
        proposal = rule_based_rebook(req, ctx) if result["source"] != "gateway-blocked" else None
        if proposal:
            return {**result, **proposal, "source": f"rules ({result['source']})"}
        result["reply"] = fallback_reply(ctx, req.language, req.message, result["source"])
    return result


@app.post("/assistant/confirm", tags=["assistant"], summary="Confirm a change the agent proposed")
async def confirm(req: ConfirmRequest):
    action = verify_action(req.action)
    if not action or action.get("tool") != "rebook_booking":
        raise HTTPException(status_code=400, detail="This confirmation is invalid or has expired. Please ask again.")
    body = {"new_flight_number": action["new_flight_number"]}
    if action.get("new_date"):
        body["new_date"] = action["new_date"]
    try:
        text = await mcp_call("rebook_booking", {"path_pnr": action["pnr"], "body": body})
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"The booking could not be changed: {exc}") from exc
    if text.startswith("ERROR"):
        raise HTTPException(status_code=409, detail=text[6:].strip()[:300])
    booking = json.loads(text)
    f = booking.get("flight") or {}
    es = req.language == "es"
    reply = (f"Listo. Su reserva {booking['pnr']} está ahora en el vuelo {f.get('flight_number')} el {booking['date']}, "
             f"salida {f.get('departure_time')} ({f.get('origin')} → {f.get('destination')})."
             if es else
             f"Done. Booking {booking['pnr']} is now on flight {f.get('flight_number')} on {booking['date']}, "
             f"departing {f.get('departure_time')} ({f.get('origin')} → {f.get('destination')}).")
    return {"reply": reply, "source": "mcp", "tools_used": ["rebook_booking"], "booking": {
        "pnr": booking["pnr"], "status": booking.get("status"), "flight_number": f.get("flight_number"),
        "date": booking["date"], "departure_time": f.get("departure_time")}}

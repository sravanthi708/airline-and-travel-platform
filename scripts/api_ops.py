"""API Ops: put one API into maintenance and bring it back, through Konnect.

    python scripts/api_ops.py status                      # which APIs are in maintenance (exit 3 if any with --freeze)
    python scripts/api_ops.py on bookings --message "Bookings is being upgraded" --until "2026-12-09 22:00 UTC"
    python scripts/api_ops.py off bookings
    python scripts/api_ops.py verify bookings             # call the API through the gateway and show the result

Normally run by the "API Ops" GitHub workflow, which needs an approval before it runs.

Maintenance = Kong's request-termination plugin on that API's service: callers get HTTP 503
with a JSON message. The plugin is tagged "api-ops" (not "skylink-poc"), so the CD pipeline's
decK sync never removes it, and CD refuses to deploy while any API is in maintenance
(change freeze). Authentication still runs first: a caller without a valid token gets 401.

Needs KONNECT_TOKEN (environment variable).
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KONNECT = os.getenv("KONNECT_ADDR", "https://us.api.konghq.com")
CONTROL_PLANE = os.getenv("KONNECT_CONTROL_PLANE_NAME", "airline-poc")
GATEWAY = os.getenv("GATEWAY_URL", "http://localhost")
TAG = "api-ops"

# API name -> Kong service, and a request that shows its state (method, path, body, caller).
APIS = {
    "flight-search": ("skylink-flight-search-api", "GET", "/flights/search?origin=LHR&destination=DXB&date=2026-12-10", None),
    "bookings": ("skylink-bookings-api", "GET", "/bookings/ABC123", None),
    "check-in": ("skylink-check-in-api", "POST", "/checkin", {"pnr": "DEF456", "last_name": "Chen"}),
    "loyalty": ("skylink-loyalty-api", "GET", "/loyalty/SL-1000234", None),
}


def konnect(method, path, body=None):
    token = os.environ.get("KONNECT_TOKEN", "").strip()
    if not token:
        raise SystemExit("KONNECT_TOKEN is not set")
    req = urllib.request.Request(KONNECT + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Konnect {method} {path}: HTTP {e.code} {e.read()[:300]!r}")


def cp_path():
    cps = konnect("GET", f"/v2/control-planes?filter[name][eq]={CONTROL_PLANE}")["data"]
    if not cps:
        raise SystemExit(f"control plane {CONTROL_PLANE} not found")
    return f"/v2/control-planes/{cps[0]['id']}/core-entities"


def maintenance_plugins(base):
    """All request-termination plugins created by API Ops, with their service name."""
    plugins = konnect("GET", f"{base}/plugins?tags={TAG}&size=1000")["data"]
    services = {s["id"]: s["name"] for s in konnect("GET", f"{base}/services?size=1000")["data"]}
    return [(services.get((p.get("service") or {}).get("id"), "?"), p) for p in plugins
            if p["name"] == "request-termination"]


def status(args):
    base = cp_path()
    active = maintenance_plugins(base)
    by_service = {svc: p for svc, p in active}
    for api, (svc, *_rest) in APIS.items():
        p = by_service.get(svc)
        if p:
            body = json.loads(p["config"].get("body") or "{}")
            print(f"MAINTENANCE  {api:14} since {body.get('since', '?')}  until {body.get('until', '?')}  "
                  f"by {body.get('by', '?')}  : {body.get('message', '')}")
        else:
            print(f"live         {api}")
    if args.freeze and active:
        print("\nChange freeze: an API is in maintenance. Turn maintenance off before deploying.")
        sys.exit(3)


def on(args):
    svc = APIS[args.api][0]
    base = cp_path()
    body = {
        "status": "maintenance",
        "api": args.api,
        "message": args.message,
        "until": args.until,
        "since": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "by": os.getenv("GITHUB_ACTOR", os.getenv("USERNAME", "admin")),
    }
    plugin = {
        "name": "request-termination",
        "config": {"status_code": 503, "content_type": "application/json", "body": json.dumps(body)},
        "tags": [TAG, f"maintenance-{args.api}"],
        "enabled": True,
    }
    existing = [p for s, p in maintenance_plugins(base) if s == svc]
    if existing:
        konnect("PATCH", f"{base}/plugins/{existing[0]['id']}", plugin)
        print(f"{args.api}: maintenance updated")
    else:
        ids = {s["name"]: s["id"] for s in konnect("GET", f"{base}/services?size=1000")["data"]}
        konnect("POST", f"{base}/services/{ids[svc]}/plugins", plugin)
        print(f"{args.api}: maintenance ON (HTTP 503 for every caller with a valid token)")
    print("  message:", args.message, "| until:", args.until)


def off(args):
    svc = APIS[args.api][0]
    base = cp_path()
    removed = 0
    for s, p in maintenance_plugins(base):
        if s == svc:
            konnect("DELETE", f"{base}/plugins/{p['id']}")
            removed += 1
    print(f"{args.api}: maintenance OFF" if removed else f"{args.api}: was not in maintenance")


def verify(args):
    """Call the API through the gateway as mobile-app and report what callers see now."""
    from get_token import get_token
    _svc, method, path, body = APIS[args.api]
    token = get_token("mobile-app")["access_token"]
    req = urllib.request.Request(GATEWAY + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            code, text = r.status, r.read()[:200]
    except urllib.error.HTTPError as e:
        code, text = e.code, e.read()[:200]
    print(f"{method} {path} -> HTTP {code}  {text.decode(errors='replace')}")
    want = 503 if args.expect == "maintenance" else None
    if args.expect == "maintenance" and code != want:
        raise SystemExit(f"expected 503, got {code}")
    if args.expect == "live" and code == 503:
        raise SystemExit("still in maintenance")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status")
    s.add_argument("--freeze", action="store_true", help="exit 3 if any API is in maintenance (CD change freeze)")
    o = sub.add_parser("on")
    o.add_argument("api", choices=APIS)
    o.add_argument("--message", default="This API is under planned maintenance. Please retry later.")
    o.add_argument("--until", default="soon")
    f = sub.add_parser("off")
    f.add_argument("api", choices=APIS)
    v = sub.add_parser("verify")
    v.add_argument("api", choices=APIS)
    v.add_argument("--expect", choices=["maintenance", "live"])
    args = ap.parse_args()
    {"status": status, "on": on, "off": off, "verify": verify}[args.cmd](args)


if __name__ == "__main__":
    main()

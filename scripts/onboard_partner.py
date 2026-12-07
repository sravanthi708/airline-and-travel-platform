"""Onboard (or offboard) an API partner after their Dev Portal sign-up is approved.

    python scripts/onboard_partner.py acme-travel                 # onboard
    python scripts/onboard_partner.py acme-travel --offboard      # revoke access

Onboarding:
  1. Keycloak: creates the OAuth client <partner> (client credentials) with the partner
     scopes flights, bookings and loyalty.
  2. Kong (Konnect): creates the consumer <partner> and adds it to the consumer group
     travel-partners, which applies 100 requests/min and removes passport and phone
     numbers from booking responses.
  3. Writes the client ID and secret to C:/skylink-poc-state/partners/<partner>.json for
     the administrator to hand over through a secure channel. The secret is not printed.

Needs: kubectl access (Keycloak admin password), KONNECT_TOKEN.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

KEYCLOAK = "http://localhost:8180"
REALM = "skylink"
KONNECT = os.environ.get("KONNECT_ADDR", "https://us.api.konghq.com")
CONTROL_PLANE = os.environ.get("KONNECT_CONTROL_PLANE_NAME", "airline-poc")
GROUP = "travel-partners"
SCOPES = ["flights", "bookings", "loyalty"]
TAG = "partner-onboarded"  # not "skylink-poc", so decK syncs never delete onboarded partners
OUT_DIR = Path(os.environ.get("STATE_DIR", "C:/skylink-poc-state")) / "partners"


def http(method, url, token=None, body=None, form=None):
    headers = {}
    data = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw.decode(errors="replace")


def kubectl_secret(name, ns, key):
    out = subprocess.run(["kubectl", "get", "secret", name, "-n", ns, "-o", f"jsonpath={{.data.{key}}}"],
                         check=True, capture_output=True, text=True).stdout
    return base64.b64decode(out).decode()


def keycloak_admin_token():
    password = kubectl_secret("keycloak-admin", "keycloak", "password")
    s, body = http("POST", f"{KEYCLOAK}/realms/master/protocol/openid-connect/token",
                   form={"grant_type": "password", "client_id": "admin-cli", "username": "admin", "password": password})
    if s != 200:
        sys.exit(f"Keycloak admin login failed: HTTP {s}")
    return body["access_token"]


def konnect_token():
    tok = os.environ.get("KONNECT_TOKEN") or os.environ.get("DECK_KONNECT_TOKEN")
    if not tok:
        sys.exit("Set KONNECT_TOKEN")
    return tok


def control_plane_url(tok):
    s, body = http("GET", f"{KONNECT}/v2/control-planes?filter%5Bname%5D={CONTROL_PLANE}", tok)
    if s != 200 or not body["data"]:
        sys.exit(f"Control plane {CONTROL_PLANE} not found")
    return f"{KONNECT}/v2/control-planes/{body['data'][0]['id']}/core-entities"


def kc_client(admin, partner):
    s, body = http("GET", f"{KEYCLOAK}/admin/realms/{REALM}/clients?clientId={partner}", admin)
    return body[0] if s == 200 and body else None


def onboard(partner):
    admin = keycloak_admin_token()
    client = kc_client(admin, partner)
    if client is None:
        s, body = http("POST", f"{KEYCLOAK}/admin/realms/{REALM}/clients", admin, {
            "clientId": partner, "name": f"Partner: {partner}", "enabled": True, "protocol": "openid-connect",
            "publicClient": False, "clientAuthenticatorType": "client-secret", "serviceAccountsEnabled": True,
            "standardFlowEnabled": False, "directAccessGrantsEnabled": False,
            "defaultClientScopes": SCOPES, "optionalClientScopes": [],
            "attributes": {"skylink.partner": "true"}})
        if s != 201:
            sys.exit(f"Keycloak: could not create client: HTTP {s} {body}")
        client = kc_client(admin, partner)
        print(f"Keycloak: created client {partner} with scopes {' '.join(SCOPES)}")
    else:
        print(f"Keycloak: client {partner} already exists")
    s, secret = http("GET", f"{KEYCLOAK}/admin/realms/{REALM}/clients/{client['id']}/client-secret", admin)

    tok = konnect_token()
    cp = control_plane_url(tok)
    s, consumer = http("GET", f"{cp}/consumers/{partner}", tok)
    if s == 404:
        s, consumer = http("POST", f"{cp}/consumers", tok,
                           {"username": partner, "custom_id": f"keycloak:{partner}", "tags": [TAG]})
        if s != 201:
            sys.exit(f"Konnect: could not create consumer: HTTP {s} {consumer}")
        print(f"Kong: created consumer {partner}")
    else:
        print(f"Kong: consumer {partner} already exists")
    s, body = http("POST", f"{cp}/consumer_groups/{GROUP}/consumers", tok, {"consumer": consumer["id"]})
    if s not in (200, 201, 409):
        sys.exit(f"Konnect: could not add {partner} to {GROUP}: HTTP {s} {body}")
    print(f"Kong: {partner} is in consumer group {GROUP} (100 req/min, no passport/phone in bookings)")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{partner}.json"
    out.write_text(json.dumps({
        "client_id": partner, "client_secret": secret["value"], "scopes": SCOPES,
        "token_url": f"{KEYCLOAK}/realms/{REALM}/protocol/openid-connect/token",
        "gateway": "http://localhost"}, indent=2), encoding="utf-8")
    print(f"Credentials written to {out} (hand over securely; not printed here)")


def offboard(partner):
    admin = keycloak_admin_token()
    client = kc_client(admin, partner)
    if client:
        http("DELETE", f"{KEYCLOAK}/admin/realms/{REALM}/clients/{client['id']}", admin)
        print(f"Keycloak: deleted client {partner} (no new tokens can be issued)")
    tok = konnect_token()
    cp = control_plane_url(tok)
    s, _ = http("DELETE", f"{cp}/consumers/{partner}", tok)
    print(f"Kong: deleted consumer {partner}" if s == 204 else f"Kong: consumer {partner} not found")
    (OUT_DIR / f"{partner}.json").unlink(missing_ok=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("partner", help="partner id, e.g. acme-travel (lowercase letters, digits, dashes)")
    ap.add_argument("--offboard", action="store_true", help="revoke the partner's access")
    args = ap.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,40}", args.partner):
        sys.exit("partner id: 3-41 lowercase letters, digits or dashes")
    if args.partner in ("mobile-app", "ops-agent", "assistant-service", "travel-partner"):
        sys.exit("that id belongs to a built-in client")
    (offboard if args.offboard else onboard)(args.partner)

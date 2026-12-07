"""Get a Keycloak access token for one of the POC clients.

    python scripts/get_token.py mobile-app            # prints the token
    python scripts/get_token.py travel-partner --claims

The client secret is read from the realm secret in Kubernetes (created by Terraform),
so no secret is stored in the repo.
"""
import argparse
import base64
import json
import subprocess
import sys
import urllib.parse
import urllib.request

TOKEN_URL = "http://localhost:8180/realms/skylink/protocol/openid-connect/token"


def client_secret(client_id: str) -> str:
    raw = subprocess.run(
        ["kubectl", "get", "secret", "skylink-realm", "-n", "keycloak",
         "-o", "jsonpath={.data.skylink-realm\\.json}"],
        check=True, capture_output=True, text=True).stdout
    realm = json.loads(base64.b64decode(raw))
    for c in realm["clients"]:
        if c["clientId"] == client_id:
            return c["secret"]
    sys.exit(f"unknown client {client_id}; choose from {[c['clientId'] for c in realm['clients']]}")


def get_token(client_id: str) -> dict:
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": client_id,
                                   "client_secret": client_secret(client_id)}).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=10) as r:
        return json.load(r)


def claims(token: str) -> dict:
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("client", choices=["mobile-app", "travel-partner", "ops-agent", "assistant-service"])
    ap.add_argument("--claims", action="store_true", help="print the decoded claims instead of the token")
    args = ap.parse_args()
    tok = get_token(args.client)["access_token"]
    if args.claims:
        c = claims(tok)
        print(json.dumps({k: c.get(k) for k in ("iss", "azp", "scope", "exp")}, indent=2))
    else:
        print(tok)

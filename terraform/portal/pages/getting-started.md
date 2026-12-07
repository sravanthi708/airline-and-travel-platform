# Getting started

All SkyLink APIs sit behind one gateway and use **OAuth 2.0 client credentials** (OpenID Connect).

| | |
|---|---|
| Gateway | `http://localhost` (POC environment) |
| Token endpoint | `http://localhost:8180/realms/skylink/protocol/openid-connect/token` |
| Token lifetime | 5 minutes |

## 1. Get an access token

```bash
curl -s -X POST http://localhost:8180/realms/skylink/protocol/openid-connect/token \
  -d grant_type=client_credentials \
  -d client_id=YOUR_CLIENT_ID \
  -d client_secret=YOUR_CLIENT_SECRET
```

The response contains `access_token`. Its `scope` claim lists the APIs you may call, for example `flights bookings loyalty`.

## 2. Call an API

```bash
curl -s "http://localhost/flights/search?origin=LHR&destination=DXB&date=2026-12-10" \
  -H "Authorization: Bearer ACCESS_TOKEN"
```

## 3. Try it in the portal

Open an API in [APIs](/apis), choose an operation, click **Try it**, paste the access token into the **keycloakToken** field and send.

## Limits and responses

| Header | Meaning |
|---|---|
| `X-RateLimit-Limit-minute` / `X-RateLimit-Remaining-minute` | Your per-minute quota (partners: 100) |
| `X-Correlation-ID` | Quote this ID when you contact support |
| `X-Cache-Status` | `Hit` when the gateway answered from cache |

| Status | Meaning |
|---|---|
| `401` | Missing, expired or invalid token |
| `403` | Your client does not have the scope this API needs |
| `429` | Rate limit reached: wait for the next minute |

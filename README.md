# SkyLink Air: Kong API & AI Gateway POC

Airline & Travel Platform use case: booking APIs plus an AI disruption assistant, with
Kong Konnect as the single entry point for every API call and every LLM call.
SkyLink Air is fictional and all data is mock data.

## What is in the repo

| Path | Contents |
|---|---|
| `services/flight_search` | Flight search, live flight status, current disruptions |
| `services/bookings` | Bookings: get, create, rebook. `SERVICE_VERSION=v1` or `v2` (for the canary) |
| `services/checkin` | Online check-in and boarding passes (calls Bookings) |
| `services/assistant` | AI Disruption Assistant and chat page; reaches the LLM only through Kong AI Gateway |
| `services/shared` | Mock flights, disruptions and bookings |
| `openapi/` | OpenAPI specs: generated from the code, plus `loyalty.yaml` (served by Kong's Mocking plugin) |
| `tests/` | pytest tests |

## Sample data

| PNR | Last name | Flight | Situation |
|---|---|---|---|
| ABC123 | Garcia | SL202 LHR→DXB | Delayed 3h (weather) |
| XYZ789 | Mehta | SL303 DXB→SIN | Cancelled (strike) |
| DEF456 | Chen | SL101 JFK→LHR | On time |
| GHI012 | Sharma | SL404 DEL→BOM | Delayed 45m (technical) |

## Run locally (without Kong)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q tests          # tests
docker compose up --build -d                        # all services + Ollama
docker compose exec ollama ollama pull llama3.2:1b  # first time only
```

| Service | URL |
|---|---|
| Flight search | http://localhost:8001/docs |
| Bookings v1 / v2 | http://localhost:8002/docs, http://localhost:8012/docs |
| Check-in | http://localhost:8003/docs |
| Assistant chat page | http://localhost:8004/assistant |

After changing an API, regenerate the specs: `.\.venv\Scripts\python scripts\export_openapi.py`

## Through Kong (the POC)

Everything is deployed by GitHub Actions (`.github/workflows/cd.yml`) on a self-hosted
runner on the POC laptop: images, Terraform (`terraform/konnect`, `terraform/platform`,
`terraform/portal`), decK sync of the OpenAPI-generated config, then `scripts/smoke_test.py`.

| What | Where |
|---|---|
| API gateway (NGINX edge → Kong) | http://localhost |
| Assistant chat page | http://localhost/assistant |
| Keycloak (tokens) | http://localhost:8180 |
| Grafana (read-only without login) | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| Dev Portal | https://4b2f6018bd41.us.kongportals.com |

```powershell
.\.venv\Scripts\python scripts\get_token.py mobile-app        # Keycloak access token
.\.venv\Scripts\python scripts\smoke_test.py                  # 22 end-to-end checks
.\.venv\Scripts\python scripts\make_postman.py                # Postman collection + local environment
.\.venv\Scripts\python scripts\onboard_partner.py acme-travel # onboard a partner (or --offboard)
```

Terraform state and the data plane certificate live outside the repo in `C:\skylink-poc-state`.
The design is described in `docs/SkyLink-Kong-POC-Blueprint.docx`.

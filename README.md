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
| `services/Dockerfile`, `services/requirements.lock` | Golden image definition and hash-locked dependencies |
| `.github/workflows/images.yml` | Golden images: build, Trivy gate, GHCR, cosign signature, SBOM, SLSA provenance |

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
runner on the POC laptop: verified golden images, Terraform (`terraform/konnect`,
`terraform/platform`, `terraform/portal`), decK sync of the OpenAPI-generated config, then
`scripts/smoke_test.py`.

**Golden images:** `.github/workflows/images.yml` builds every service from `services/Dockerfile`
(base pinned by digest, dependencies from `services/requirements.lock` with hashes, OS patched,
non-root, no pip) on GitHub-hosted runners, fails on any fixable HIGH/CRITICAL Trivy finding,
pushes to `ghcr.io/<owner>/skylink-<service>:<commit8>`, signs the digest with cosign (keyless,
GitHub OIDC) and attaches an SPDX SBOM and SLSA provenance. The deploy job verifies all of it
(`scripts/verify_images.py`) and deploys by digest; Kyverno rejects any other image in namespace
`airline`. Check an image yourself:

```powershell
cosign verify ghcr.io/sravanthi708/skylink-bookings:<commit8> `
  --certificate-identity-regexp '^https://github\.com/sravanthi708/airline-and-travel-platform/\.github/workflows/images\.yml@' `
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
gh attestation verify oci://ghcr.io/sravanthi708/skylink-bookings:<commit8> --repo sravanthi708/airline-and-travel-platform
```

Local dev images (`scripts/build-images.ps1`) are only for a local Terraform run with
`-var=image_policy_mode=Warn`.

One-time setup after the first Images run: GitHub → your profile → Packages → each
`skylink-*` package → Package settings → Change visibility → **Public**, so Kyverno can read the
signatures without registry credentials (the repository is public; the images hold no secrets).

**Approval:** after CI passes, the deploy waits for a reviewer (environment `poc`): open the run →
Review deployments → Approve and deploy. The steps are in `deploy.yml`, shared by CD and Rollback.

**Rollback:** Actions → **Rollback** → Run workflow. Leave the version empty to go back to the
previous good version (or give a commit SHA that CD deployed successfully), enter a reason, then
approve. The same deploy steps run on that commit, including the smoke test.

| What | Where |
|---|---|
| API gateway (Kong) | http://localhost |
| Partner API with mTLS (client certificate) | https://localhost/partner/bookings/{pnr} |
| Self-service API for portal apps (header `apikey`) | http://localhost/portal/flights/search |
| Assistant chat page | http://localhost/assistant |
| Keycloak (tokens) | http://localhost:8180 |
| Grafana (read-only without login) | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| Dev Portal | https://4b2f6018bd41.us.kongportals.com |

```powershell
.\.venv\Scripts\python scripts\get_token.py mobile-app        # Keycloak access token
.\.venv\Scripts\python scripts\smoke_test.py                  # 26 end-to-end checks
.\.venv\Scripts\python scripts\rollback_target.py             # what a rollback would go back to (needs GITHUB_TOKEN, GITHUB_REPOSITORY)
.\.venv\Scripts\python scripts\make_postman.py                # Postman collection + local environment
.\.venv\Scripts\python scripts\onboard_partner.py acme-travel # onboard a partner (or --offboard)
```

### Partner mTLS (client-to-gateway mutual TLS)

Partners can call `GET https://localhost/partner/bookings/{pnr}` with a client certificate
instead of a token. Kong terminates TLS itself; its `mtls-auth`
plugin accepts only certificates signed by the SkyLink Partner CA and maps the certificate
CN to the Kong consumer, so the partner's rate limit and PII rules apply (`kong/partner-mtls.yaml`).

```powershell
.\.venv\Scripts\python scripts\mtls_certs.py ca                       # once: partner CA
.\.venv\Scripts\python scripts\mtls_certs.py issue travel-partner      # client certificate
.\.venv\Scripts\python scripts\mtls_certs.py issue travel-partner --self-signed   # for the negative test
```

Keys are written to `C:\skylink-poc-state\mtls`; only the CA certificate (public) is in the
repo (`kong/mtls/partner-ca.pem`). Use the `.crt` + `.key` in Postman (Settings → Certificates,
host `localhost:443`) or Python. Windows' built-in `curl.exe` (Schannel) cannot present these
client certificates over TLS 1.3; use Postman or `scripts/smoke_test.py`.

### API Ops: planned maintenance

GitHub → Actions → **API Ops** → Run workflow: choose the API, `maintenance-on` / `maintenance-off` /
`status`, and the message for callers. The run waits for approval (environment `api-ops`), applies the
change in Konnect, verifies it through the gateway and writes an audit summary. During maintenance the
API returns 503 with the message, every other API keeps working, and CD refuses to deploy (change freeze).

```powershell
.\.venv\Scripts\python scripts\api_ops.py status        # needs KONNECT_TOKEN
```

Terraform state and the data plane certificate live outside the repo in `C:\skylink-poc-state`.
The design is described in `docs/SkyLink-Kong-POC-Blueprint.docx`, written in Kong's standard
blueprint template. To regenerate it (diagrams first), pass the template, which is not stored in
this public repository: `python docs/build/diagrams.py` then
`python docs/build/blueprint.py "<path to Kong Blueprint Template_v1.0.docx>"`.

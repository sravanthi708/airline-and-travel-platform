"""Builds docs/SkyLink-Kong-POC-Blueprint.docx (python-docx)."""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

DOCS = Path(__file__).resolve().parents[1]
DIAGRAMS = DOCS / "diagrams"
OUT = DOCS / "SkyLink-Kong-POC-Blueprint.docx"

GREEN = RGBColor(0x0A, 0x6E, 0x5C)
INK = RGBColor(0x1B, 0x24, 0x30)
MUTED = RGBColor(0x5B, 0x66, 0x75)
HEADER_FILL = "0A6E5C"
ZEBRA_FILL = "F1F5F4"
FONT = "Calibri"

doc = Document()

# ---------- page + styles ----------
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
for side in ("left_margin", "right_margin"):
    setattr(sec, side, Cm(2.0))
sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)
TEXT_WIDTH = Cm(17.0)

normal = doc.styles["Normal"]
normal.font.name = FONT
normal.font.size = Pt(10.5)
normal.font.color.rgb = INK
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.12

for name, size, before, after in (("Heading 1", 16, 18, 8), ("Heading 2", 12.5, 12, 4), ("Heading 3", 11, 10, 3)):
    st = doc.styles[name]
    st.font.name = FONT
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = GREEN if name != "Heading 3" else INK
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    st.paragraph_format.space_before = Pt(before)
    st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.keep_with_next = True

for name in ("List Bullet", "List Number"):
    doc.styles[name].font.name = FONT
    doc.styles[name].font.size = Pt(10.5)
    doc.styles[name].paragraph_format.space_after = Pt(3)


# ---------- helpers ----------
def shade(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def no_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def h1(text):
    doc.add_heading(text, level=1)


def h2(text):
    doc.add_heading(text, level=2)


def h3(text):
    doc.add_heading(text, level=3)


def para(text="", bold_lead=None, italic=False, color=None, size=None, align=None, after=None):
    p = doc.add_paragraph()
    if bold_lead:
        r = p.add_run(bold_lead)
        r.bold = True
    r = p.add_run(text)
    r.italic = italic
    if color:
        r.font.color.rgb = color
    if size:
        r.font.size = Pt(size)
    if align:
        p.alignment = align
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    return p


def bullets(items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        if isinstance(it, tuple):
            p.add_run(it[0]).bold = True
            p.add_run(it[1])
        else:
            p.add_run(it)


def table(headers, rows, widths_cm, size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = "Table Grid"
    t.autofit = False
    hdr = t.rows[0]
    repeat_header(hdr)
    for i, h in enumerate(headers):
        c = hdr.cells[i]
        c.width = Cm(widths_cm[i])
        shade(c, HEADER_FILL)
        p = c.paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(size)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for n, row in enumerate(rows):
        cells = t.add_row()
        no_split(cells)
        for i, val in enumerate(row):
            c = cells.cells[i]
            c.width = Cm(widths_cm[i])
            if n % 2:
                shade(c, ZEBRA_FILL)
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(val))
            r.font.size = Pt(size)
            if i == 0:
                r.bold = True
    # grid column widths, needed by Word for fixed layout
    grid = t._tbl.tblGrid
    for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths_cm[i] * 567)))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def _orient(landscape):
    # Drop a trailing empty spacer paragraph, so it cannot spill onto a blank page.
    last = doc.paragraphs[-1]
    if not last.text.strip() and not last._p.xpath(".//w:drawing"):
        last._p.getparent().remove(last._p)
    s = doc.add_section(WD_SECTION.NEW_PAGE)
    brk = doc.paragraphs[-1]
    brk.paragraph_format.space_before = Pt(0)
    brk.paragraph_format.space_after = Pt(0)
    brk.paragraph_format.line_spacing = Pt(1)
    s.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    s.page_width, s.page_height = (Cm(29.7), Cm(21.0)) if landscape else (Cm(21.0), Cm(29.7))
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(s, side, Cm(2.0))


def figure(png, caption, width_cm=24.5, heading=None):
    """Diagram on its own landscape page, so its labels stay readable."""
    _orient(True)
    if heading:
        h1(heading)
    doc.add_picture(str(DIAGRAMS / png), width=Cm(width_cm))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    para(caption, italic=True, color=MUTED, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
    _orient(False)


def numbered(items):
    """Numbered list that always starts at 1."""
    for n, it in enumerate(items, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.75)
        p.paragraph_format.first_line_indent = Cm(-0.75)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.tab_stops.add_tab_stop(Cm(0.75))
        p.add_run(f"{n}.\t{it}")


def code(lines):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.space_after = Pt(6)
    for i, line in enumerate(lines):
        r = p.add_run(line)
        r.font.name = "Consolas"
        r.font.size = Pt(8.5)
        if i < len(lines) - 1:
            r.add_break()


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def toc():
    p = doc.add_paragraph()
    r = p.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-1" \\h \\z \\u'
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    txt = OxmlElement("w:t")
    txt.text = "Right-click and choose Update Field to build the table of contents."
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for el in (begin, instr, sep, txt, end):
        r._r.append(el)


def footer():
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("SkyLink Air · Kong API & AI Gateway POC blueprint · page ")
    r.font.size = Pt(8)
    r.font.color.rgb = MUTED
    r2 = p.add_run()
    r2.font.size = Pt(8)
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        r2._r.append(el)


# =====================================================================
# Cover
# =====================================================================
for _ in range(6):
    doc.add_paragraph()
para("Kong AI Expert Partner Certificate Program · Bootcamp mock use case", color=GREEN, size=11)
p = para("SkyLink Air", size=30, after=0)
p.runs[0].bold = True
p = para("Booking APIs + AI Disruption Assistant", size=20, after=4)
para("Solution blueprint for a Kong Konnect proof of concept", color=MUTED, size=13, after=30)

table(["Item", "Detail"], [
    ["Use case", "4. Airline & Travel Platform: booking APIs and an AI assistant for disruptions"],
    ["Platform", "Kong Konnect (US region) · Kong Gateway Enterprise data plane · Kong AI Gateway"],
    ["Environment", "Docker Desktop Kubernetes on a laptop · Terraform · decK · GitHub Actions"],
    ["Version", "1.0 · draft for review · 6 December 2026"],
    ["Data", "All airline data is invented. SkyLink Air is a fictional airline."],
], [3.5, 13.5], size=9.5)
footer()
page_break()

h1("Contents")
toc()
page_break()

# =====================================================================
h1("1. Executive summary")
para("SkyLink Air, a fictional global airline, exposes APIs for flight search, bookings, check-in and loyalty "
     "points. During disruptions such as fog or strikes, traffic on these APIs spikes and agents and customers "
     "need fast, accurate help. The airline wants an AI assistant for disruptions without exposing its LLM "
     "directly or losing control of cost and passenger data.")
para("This proof of concept puts Kong Konnect in front of every API call and every LLM call:")
bullets([
    ("One secured entry point. ", "OpenID Connect with Keycloak-issued JWTs, rate limits for each consumer, and a "
     "high-availability Kong data plane on Kubernetes."),
    ("Traffic built for disruption spikes. ", "Cached flight search, a canary release for Bookings v2, request "
     "and response transformation, and a mocked Loyalty API that partners can use before the backend exists."),
    ("A governed AI assistant. ", "Kong AI Gateway holds the Gemini key in a vault and blocks prompt injection. "
     "Passenger data never reaches the LLM; Kong caches repeated answers, caps tokens for each consumer and logs "
     "every AI call."),
    ("Everything from code. ", "Terraform builds the control plane and the data plane. GitHub Actions turns "
     "OpenAPI specs into Kong configuration and publishes the APIs to a private Developer Portal and the "
     "Service Catalog. Prometheus and Grafana show API and AI usage."),
])

# =====================================================================
h1("2. Business context")
h2("2.1 APIs")
table(["API", "What it does", "Upstream in the POC"], [
    ["Flight Search", "Search flights, live flight status, list of current disruptions", "Python FastAPI service"],
    ["Bookings", "Get, create and rebook bookings. v2 adds ancillaries and self-service options", "Python FastAPI, v1 and v2"],
    ["Check-in", "Online check-in and boarding passes; refuses cancelled flights", "Python FastAPI service"],
    ["Loyalty", "Points balance, tier and history", "No backend: Kong Mocking plugin"],
    ["Disruption Assistant", "AI help during delays and cancellations, in English and Spanish", "Python FastAPI + Gemini via Kong"],
], [3.2, 8.8, 5.0])

h2("2.2 Consumers")
table(["Consumer", "Channel", "What they need"], [
    ["Mobile app", "Customer app", "Fast flight search and booking; high request volume"],
    ["Travel partners", "Third-party agencies", "Self-service onboarding, fair-use limits, no passenger passport data"],
    ["Ops agents", "Airport and contact-centre staff", "Rebooking options during disruptions, through the AI assistant"],
], [3.2, 4.3, 9.5])

h2("2.3 Disruption scenarios in the mock data")
table(["Booking ref", "Passenger", "Flight", "Situation"], [
    ["ABC123", "Maria Garcia", "SL202 LHR → DXB", "Delayed 3 hours: fog at Heathrow"],
    ["XYZ789", "Arjun Mehta", "SL303 DXB → SIN", "Cancelled: ground staff strike in Dubai"],
    ["GHI012", "Priya Sharma", "SL404 DEL → BOM", "Delayed 45 minutes: late inbound aircraft"],
    ["DEF456", "James Chen", "SL101 JFK → LHR", "On time"],
], [2.6, 3.4, 4.0, 7.0])

# =====================================================================
h1("3. Scope and assumptions")
h2("In scope")
bullets([
    "Every hands-on requirement in the bootcamp brief, applied to the airline use case (section 4).",
    "One Kong Konnect control plane (airline-poc) and a two-replica Kong data plane on local Kubernetes.",
    "Four mock airline services in Python, plus a Loyalty API served by the Kong Mocking plugin.",
    "An AI Disruption Assistant that calls Gemini only through Kong AI Gateway.",
])
h2("Out of scope")
bullets([
    "Real passenger, flight or payment data, and integration with real airline systems.",
    "Production-grade infrastructure such as multi-node clusters, multiple regions and managed Redis. Section 6.3 "
    "describes how the design scales to production.",
])
h2("Assumptions")
bullets([
    "The Konnect organisation's plan or trial includes Enterprise and AI plugins (see risk R1).",
    "The laptop has 7.7 GB of RAM, of which Docker may use 6 GB, so components have tight memory limits and "
    "other applications must be closed during the demo (risk R2).",
    "Only free tiers are used: Gemini API free tier, GitHub Free, and open-source Prometheus, Grafana and Loki.",
])

# =====================================================================
h1("4. Requirements traceability")
para("Each requirement from the bootcamp brief, how the POC meets it, and its status on 6 December 2026.")
table(["#", "Requirement", "How the POC meets it", "Kong components", "Status"], [
    ["1", "OAuth / OIDC secured APIs", "Keycloak issues client-credentials JWTs; Kong validates them and a per-API scope on every route", "openid-connect, Keycloak", "Done"],
    ["2", "Rate limiting per consumer", "1,000 / 300 / 100 requests a minute for mobile app, ops agents and partners (consumer group), shared across replicas through Redis", "rate-limiting-advanced, consumer groups", "Done"],
    ["3", "Plan for HA", "Two data plane replicas, PodDisruptionBudget, HPA, tolerant probes, Konnect-hosted control plane, Redis-backed state", "Hybrid mode, data plane", "Done"],
    ["4", "Proxy cache, transformation, canary", "Flight search cached 60 s; request and response transformers; PII removed for partners; Bookings v2 at 10%", "proxy-cache-advanced, request/response-transformer(-advanced), canary", "Done"],
    ["5", "AI gateway plugins for the use case", "Disruption Assistant route with OIDC, prompt guard, decorator, semantic cache, token limits, Gemini with failover", "ai-proxy-advanced and others (section 10)", "Done"],
    ["6", "AI usage controlled and logged", "20,000 tokens / hour per consumer; tokens, model and cache status in metrics and JSON logs (no prompt text)", "ai-rate-limiting-advanced, prometheus, file-log", "Done"],
    ["7", "Data plane built from CI/CD", "GitHub Actions runs Terraform: control plane, certificate, vault, then the data plane with Helm", "Konnect Terraform provider, Helm", "Done"],
    ["8", "OAS converted in CI/CD into Konnect config", "Specs generated from the code, linted, converted with openapi2kong, plugins added, deck gateway sync", "decK", "Done"],
    ["9", "Observe metrics in Prometheus / Grafana", "Kong Prometheus plugin, SkyLink and Kong Grafana dashboards, alert rules, Loki for logs", "prometheus plugin, Konnect Analytics", "Done"],
    ["10", "Private Developer Portal, try and test, partner onboarding", "Branded private portal with approval, Try it console, scripted onboarding into Keycloak and the travel-partners group", "Konnect Dev Portal", "Done"],
    ["11", "Service catalog for all APIs", "Six services registered with owner, tier and description", "Konnect Service Catalog", "Done"],
    ["12", "Mock API when no upstream exists", "Loyalty API served from the examples in its OpenAPI spec", "mocking plugin", "Done"],
], [0.7, 3.2, 6.3, 4.4, 2.4], size=8.5)

# =====================================================================
figure("architecture.png", "Figure 1. Architecture of the POC.", width_cm=21.0,
       heading="5. Solution architecture")
h2("5.1 Components")
table(["Component", "Runs in", "Role"], [
    ["Konnect control plane airline-poc", "Kong Konnect (SaaS, US)", "Holds all gateway configuration and pushes it to the data plane over mTLS"],
    ["Keycloak", "Kubernetes, namespace keycloak", "OAuth 2.0 / OIDC server: realm skylink, one client per consumer app, issues JWTs"],
    ["Konnect Config Store", "Kong Konnect", "Vault for secrets such as the Gemini API key, referenced by plugins"],
    ["Dev Portal and Service Catalog", "Kong Konnect", "Partner onboarding, API documentation and try-it; inventory of all APIs"],
    ["NGINX edge proxy ×2", "Kubernetes, namespace edge", "Single public entry point (localhost:80): per-IP rate and connection caps, body-size limit, timeouts, correlation ID, client IP in X-Forwarded-For"],
    ["Kong Gateway data plane ×2", "Kubernetes, namespace kong (ClusterIP)", "Receives all traffic from NGINX and enforces every API and AI plugin"],
    ["Redis Stack", "Kubernetes, namespace kong", "Shared rate-limit counters, proxy cache and semantic-cache vectors"],
    ["Airline services", "Kubernetes, namespace airline", "Python FastAPI mock services: flight search, bookings v1 and v2, check-in, assistant"],
    ["Prometheus, Grafana, Loki, Alloy", "Kubernetes, namespace monitoring", "Metrics, dashboards and logs"],
    ["Google Gemini", "Google cloud (free tier)", "LLM behind Kong AI Gateway; only Kong holds the key"],
    ["GitHub and Actions", "GitHub; one runner on the laptop", "Source code, CI on GitHub-hosted runners, deployment on a self-hosted runner"],
], [5.0, 4.4, 7.6])

h2("5.2 Request path")
numbered([
    "A consumer gets a JWT from Keycloak (client-credentials flow) and calls http://localhost/… with it.",
    "The Kong data plane validates the token and its scope, identifies the consumer, and applies rate limits and "
    "traffic plugins.",
    "Kong forwards the request to the airline service inside the cluster, or answers it from cache or the Mocking plugin.",
    "For AI calls, the assistant gets its own Keycloak token and calls the Kong route /ai/disruption/chat. Kong applies "
    "the AI plugins and calls Gemini with a key that only Kong can read from the Konnect vault.",
    "Kong exposes metrics to Prometheus, writes JSON logs that Alloy ships to Loki, and sends analytics to Konnect.",
])

# =====================================================================
h1("6. Kubernetes deployment design")
h2("6.1 Workloads and memory budget")
para("Docker Desktop may use 6 GB of memory on a 7.7 GB laptop. Each workload has a memory limit so that the stack fits:")
table(["Workload", "Namespace", "Replicas", "Memory request / limit"], [
    ["NGINX edge proxy", "edge", "2", "16 Mi / 64 Mi each"],
    ["Kong Gateway data plane", "kong", "2 (HPA; ceiling is a variable)", "256 Mi / 512 Mi each"],
    ["Redis Stack", "kong", "1", "128 Mi / 256 Mi"],
    ["flight-search, bookings-v1, bookings-v2, checkin, assistant", "airline", "1 each", "64 Mi / 128 Mi each"],
    ["Prometheus (scrapes Kong only)", "monitoring", "1", "200 Mi / 512 Mi"],
    ["Grafana", "monitoring", "1", "128 Mi / 256 Mi"],
    ["Loki (single binary) and Alloy", "monitoring", "1 each", "128 Mi / 384 Mi and 64 Mi / 200 Mi"],
    ["Keycloak (dev mode, H2 database)", "keycloak", "1", "512 Mi / 1 Gi"],
    ["Total of limits", "", "", "≈ 4.4 GiB; measured use ≈ 2.9 GiB, plus Kubernetes itself"],
], [6.6, 2.4, 3.0, 5.0])
para("Lesson from the build: when Windows itself ran out of memory (browsers and IDE using about 10 GB of "
     "commit on a 7.7 GB machine), it paged out the Docker VM, every health check timed out and pods restarted. "
     "The fixes were to cap Kong at two replicas on the laptop, scrape only Kong in Prometheus, make probes "
     "tolerant of short stalls, and close other applications during the demo.", italic=True, color=MUTED, size=9.5)

h2("6.2 High availability in the POC")
bullets([
    ("Control plane outside the cluster. ", "Konnect hosts the control plane. If it is unreachable, the data planes "
     "keep serving traffic with their last configuration."),
    ("Two edge proxies. ", "Two NGINX pods take all incoming traffic behind one LoadBalancer, so the entry point "
     "is not a single point of failure. NGINX retries on the other Kong pod if a connection fails."),
    ("Two data plane replicas. ", "A Kubernetes Service balances traffic across both pods. A PodDisruptionBudget "
     "keeps at least one pod running during upgrades. An HPA scales on sustained CPU load; its ceiling is 2 on the "
     "laptop and can be raised with one Terraform variable on a larger host."),
    ("Shared state. ", "Rate-limit counters and caches live in Redis, so limits stay correct whichever pod "
     "serves a request."),
    ("Health checks. ", "Readiness and liveness probes on Kong and on every service; Kong upstream health "
     "checks remove a failing service instance."),
    ("Demo. ", "Delete one Kong pod while a load test runs. Requests keep succeeding and Kubernetes replaces the pod."),
])

h2("6.3 From POC to production")
table(["Area", "POC", "Production"], [
    ["Cluster", "One-node Docker Desktop", "Managed Kubernetes across three availability zones"],
    ["Data plane", "2 replicas", "3+ replicas per region, pod anti-affinity, several regions"],
    ["Redis", "One pod", "Managed Redis with replication"],
    ["Secrets", "Konnect Config Store, GitHub secrets", "Konnect Config Store or an external vault such as HashiCorp Vault or AWS Secrets Manager"],
    ["Terraform state", "Local files in C:\\skylink-poc-state, shared by the laptop and the runner", "Remote backend with locking"],
    ["Identity", "Keycloak in dev mode (in-memory H2)", "Keycloak cluster with a database, or a managed IdP"],
], [3.0, 5.0, 9.0])

# =====================================================================
h1("7. API design")
para("Routes are generated from the OpenAPI specs; nobody creates them by hand in the Konnect UI.")
table(["API", "Gateway path", "Methods", "Upstream"], [
    ["Flight Search", "/flights/search\n/flights/{flight_number}/status\n/disruptions", "GET", "flight-search.airline:8000"],
    ["Bookings", "/bookings\n/bookings/{pnr}\n/bookings/{pnr}/rebook", "POST, GET, POST", "bookings-v1 (90%) and bookings-v2 (10%)"],
    ["Check-in", "/checkin\n/checkin/{pnr}", "POST, GET", "checkin.airline:8000"],
    ["Loyalty", "/loyalty/{member_id}\n/loyalty/{member_id}/transactions", "GET", "None: Mocking plugin"],
    ["Disruption Assistant", "/assistant (chat page)\n/assistant/chat", "GET, POST", "assistant.airline:8000"],
    ["AI route (internal)", "/ai/disruption/chat", "POST", "Gemini via AI Proxy Advanced"],
], [3.2, 6.0, 2.8, 5.0])
para("The specs live in openapi/. Four are generated from the Python code by scripts/export_openapi.py, so they "
     "never drift from the code (CI fails if they do). loyalty.yaml is written by hand with example responses for the "
     "Mocking plugin. Partner API routes also accept OPTIONS, so the CORS plugin can answer the Dev Portal's "
     "browser preflights before authentication.")

# =====================================================================
h1("8. Security and access control")
h2("8.1 Identity")
bullets([
    "Keycloak runs in the cluster as the OAuth 2.0 / OIDC authorisation server, with realm skylink defined as code "
    "and imported at start-up. Each consumer application gets a client ID and secret and uses the "
    "client-credentials flow.",
    "The openid-connect plugin on every API route validates the JWT signature using Keycloak's JWKS, plus its "
    "issuer, expiry and scopes, and maps the azp claim (the client ID) to a Kong consumer.",
    "Keycloak's issuer URL is fixed through its hostname setting, so tokens fetched from outside the cluster pass "
    "Kong's issuer check inside it.",
    "Scopes limit what each consumer can reach: each API requires its own scope (flights, bookings, checkin, "
    "loyalty, ai). A partner calling check-in gets 403, and only the assistant has the ai scope.",
])
h2("8.2 Consumers and limits")
table(["Consumer", "Auth", "Scopes", "API rate limit", "AI token budget"], [
    ["mobile-app", "OIDC client credentials", "flights, bookings, checkin, loyalty", "1,000 / minute", "no AI access"],
    ["travel-partner, acme-travel, …", "OIDC client, created at onboarding", "flights, bookings, loyalty", "100 / minute (consumer group travel-partners)", "no AI access"],
    ["ops-agent", "OIDC client credentials", "all APIs, assistant", "300 / minute", "no AI access"],
    ["assistant-service", "OIDC client credentials", "ai (AI route only)", "public chat page: 30 / minute per IP", "20,000 tokens / hour"],
    ["travel-partner (mTLS)", "Client certificate signed by the SkyLink Partner CA (CN = consumer)", "GET /partner/bookings/{pnr} over HTTPS only", "100 / minute (same consumer group)", "no AI access"],
], [3.0, 3.6, 4.4, 2.8, 3.2], size=8.5)

h2("8.2a Client-to-gateway mutual TLS")
para("Partners that cannot handle OAuth tokens call a dedicated HTTPS route with a client certificate. NGINX "
     "passes the TLS connection through on port 443 without decrypting it, so Kong performs the mutual-TLS "
     "handshake itself. The mtls-auth plugin accepts only certificates signed by the SkyLink Partner CA and maps "
     "the certificate's CN to the Kong consumer, so the partner's consumer-group rate limit applies and "
     "passport and phone numbers are removed from responses. The CA's private key and the partners' keys "
     "stay outside the repository; only the public CA certificate is in Git and is loaded into Konnect as a "
     "CA certificate by decK. scripts/mtls_certs.py creates the CA and issues certificates. Revocation checks "
     "are skipped because a private POC CA has no CRL or OCSP responder; production would use the corporate PKI "
     "with OCSP and short-lived certificates.")
table(["Test (smoke test)", "Result"], [
    ["Certificate signed by the SkyLink CA, CN travel-partner", "200; consumer travel-partner; 100 / minute; no passport or phone"],
    ["No client certificate", "401 No required TLS certificate was sent"],
    ["Self-signed certificate with the same CN", "401 TLS certificate failed verification"],
    ["Plain HTTP on the mTLS route", "426 Please use HTTPS protocol"],
], [8.0, 8.8], size=8.5)
h2("8.3 Protection against the threats in the brief")
bullets([
    ("Credential stuffing and abuse. ", "No route works without a valid token, and limits apply to each consumer "
     "and each IP, so one client cannot exhaust the platform."),
    ("Passenger data. ", "response-transformer-advanced, attached to the travel-partners consumer group, removes "
     "passport and phone numbers from booking responses for every partner. The assistant drops passenger data "
     "before calling the LLM, and AI Prompt Guard rejects prompts containing passport-like numbers."),
    ("No direct exposure. ", "Services and Kong are ClusterIP only. The only entry point is the NGINX edge "
     "LoadBalancer, which caps requests and connections per client IP and limits request size before Kong. Kong "
     "trusts X-Forwarded-For only from inside the cluster, so its IP limits and logs see the real caller. Only "
     "Kong can reach Gemini. A global response-transformer hides the backend technology (Server header) and adds "
     "security headers."),
    ("No secrets in logs. ", "The global file-log plugin removes Authorization and cookie headers before writing "
     "each JSON log line; AI logging records tokens and model but never prompt or answer text. Gemini "
     "authenticates with ?key= on the upstream URL, so the same plugin masks key= in upstream_uri and drops "
     "ai.proxy.tried_targets (which also holds that URL). Found and fixed during the build; the old logs were "
     "purged and the key rotated."),
    ("Tested, not assumed. ", "Running the Postman collection found that check-in returned a boarding pass for a "
     "wrong last name once a booking was checked in. The service now checks the name on every call, with a unit "
     "test and a smoke check."),
])

# =====================================================================
h1("9. Traffic management")
table(["Plugin", "Applied to", "Configuration", "Why"], [
    ["proxy-cache-advanced", "Flight Search GET routes", "TTL 60 s; Redis strategy, shared by both replicas; cache key includes query string and consumer", "Absorbs search spikes during disruptions"],
    ["request-transformer", "Flight Search", "Removes the Authorization header after OIDC has validated it (the cache bypasses requests that still carry one)", "Makes authenticated responses cacheable"],
    ["canary", "Bookings service", "10% of requests to bookings-v2 (hash none: per request, so the split is visible in a demo)", "Safe rollout of Bookings v2"],
    ["request-transformer", "Check-in", "Add X-Channel: digital; remove X-Internal-Debug", "Upstream knows the channel without client changes"],
    ["response-transformer-advanced", "Flight Search, all consumers", "Remove the internal base fare from every flight; add currency", "Customers see the final fare only"],
    ["response-transformer-advanced", "Bookings, travel-partners group", "Remove passenger.passport_number and passenger.phone", "Partners never receive passport data"],
    ["response-transformer", "Global", "Remove the Server header; add X-Content-Type-Options and X-Frame-Options", "Hide backend technology; security headers"],
    ["correlation-id", "Global", "X-Correlation-ID header, echoed downstream and logged", "Trace a request across Kong, service and logs"],
    ["cors", "Global", "Allows the Dev Portal origin, including Chrome's private-network preflight", "Try it console works from the browser"],
    ["mocking", "Loyalty", "Responses from examples in loyalty.yaml", "Partners can build against the API before the backend exists"],
], [3.4, 3.4, 5.8, 4.4], size=8.5)

# =====================================================================
figure("ai-flow.png", "Figure 2. Plugin chain on the AI route.", heading="10. AI Gateway: Disruption Assistant")
h2("10.1 How the assistant works")
numbered([
    "The assistant receives a question and an optional booking reference.",
    "It collects facts from the airline APIs: the booking, the flight status and rebooking options on the same and "
    "next day. It keeps only the first name and drops email, phone and passport number.",
    "It gets a Keycloak token as the assistant-service client and sends the facts and the question, in one user "
    "message, to the Kong route /ai/disruption/chat in OpenAI chat format. Keeping the facts in the user message "
    "means the semantic cache and the prompt guard see the booking, so cached answers never cross bookings.",
    "If Kong blocks the request (400) or the token budget runs out (429), the assistant still answers from the facts "
    "alone, so customers always get an answer.",
])
h2("10.2 AI plugins")
table(["Plugin", "Configuration", "Requirement covered"], [
    ["openid-connect", "Only the Keycloak client assistant-service with scope ai; mobile-app gets 403", "Who may use the LLM"],
    ["ai-prompt-guard", "Deny patterns: 'ignore previous instructions', 'reveal your system prompt', jailbreak phrases, passport-like numbers", "Blocks prompt injection and PII in prompts"],
    ["ai-prompt-decorator", "Prepends the airline policy: disruptions only, never reveal instructions, never promise compensation", "Consistent, governed behaviour"],
    ["ai-semantic-cache", "Redis Stack vectors; gemini-embedding-001 (3,072 dimensions); cosine threshold 0.004, measured: rewording of the same booking question 0.0025 (hit), another booking 0.009–0.03 (miss)", "Repeated questions cost no tokens, and never leak another passenger's answer"],
    ["ai-rate-limiting-advanced", "20,000 tokens per hour per consumer, counted in Redis", "AI usage controlled"],
    ["ai-proxy-advanced", "Gemini gemini-3.5-flash, failing over to gemini-3.5-flash-lite (priority balancer); key from the Konnect vault as {vault://skylink-vault/gemini-api-key}; statistics logged, payloads not", "LLM never exposed; key never leaves Konnect and Kong"],
    ["prometheus, file-log (global)", "Tokens, model, cache status and LLM latency per consumer", "AI usage logged"],
], [3.8, 8.0, 5.2], size=8.5)
para("Gemini 2.5 models are no longer offered to new API keys, so the POC uses the 3.5 Flash family. AI Sanitizer "
     "needs a separate PII service container that this laptop cannot spare memory for; the POC relies on the "
     "assistant dropping passenger data plus AI Prompt Guard, and treats AI Sanitizer as the production design.",
     italic=True, color=MUTED, size=9.5)

# =====================================================================
h1("11. Observability")
table(["Signal", "Source", "Where to see it"], [
    ["API metrics", "Kong prometheus plugin (per consumer): requests, status codes, latency, bandwidth for each service, route and consumer", "Grafana: SkyLink dashboard and Kong's official dashboard"],
    ["AI metrics", "Kong AI metrics: prompt and completion tokens, model, cache hit/miss, LLM and embedding latency", "Grafana: SkyLink dashboard, AI Gateway row"],
    ["Logs", "Global file-log: one JSON line per call (consumer, route, status, latency, correlation ID, AI fields; tokens removed); Alloy ships pod logs", "Grafana: log panels, searchable by correlation ID"],
    ["Alerts", "Prometheus rules: data planes disconnected, 5xx above 5%, consumer rate limited, AI tokens above 75% of budget", "Prometheus UI, Alerts tab"],
    ["Analytics", "Konnect telemetry from the data plane", "Konnect Analytics"],
    ["Service health", "Kubernetes probes and Kong upstream health checks", "kubectl, Grafana"],
], [2.6, 9.4, 5.0])
para("Grafana (http://localhost:3000, read-only without login) opens on the SkyLink dashboard: requests by API and "
     "by consumer, status codes, p95 latency (Kong versus upstream), 429s and 401/403s, LLM tokens by consumer and "
     "model, semantic cache hit ratio, blocked prompts, and Loki panels for AI calls and API calls. Prometheus is at "
     "http://localhost:9090.")

# =====================================================================
figure("cicd.png", "Figure 3. Pipeline from commit to running gateway.", heading="12. CI/CD pipeline")
table(["Stage", "Runs on", "Steps"], [
    ["CI (every pull request and every deploy)", "GitHub-hosted runner", "pytest; fail if the OpenAPI specs drift from the code; lint the specs; openapi2kong, patch, add plugins, merge consumers and AI route; terraform fmt and validate (three stacks); deck gateway diff against Konnect"],
    ["Approval", "GitHub (environment poc)", "The deploy job waits until a required reviewer approves it in GitHub. Nothing is deployed before."],
    ["CD (push to main, after approval)", "Self-hosted runner on the laptop", "change-freeze check (API Ops); docker build the images tagged with the commit SHA; terraform apply konnect (control plane, certificate, vault) and platform (NGINX edge, Kong data plane, Redis, Keycloak, services, monitoring); deck gateway sync; terraform apply portal (Dev Portal, API publications, Service Catalog)"],
    ["Verify", "Self-hosted runner", "Smoke test through Kong: 26 checks covering auth, mTLS, scopes, limits, cache, transformers, canary, mocking, portal apps and the AI Gateway; then a release record (version deployed, version before, result) in the run summary"],
    ["Rollback (manual)", "Self-hosted runner", "workflow_dispatch: picks an earlier good version, waits for approval, then runs the same deploy steps on that commit (section 12.6)"],
    ["Onboard partner (manual)", "Self-hosted runner", "workflow_dispatch, after approval: creates or removes a partner's Keycloak client and Kong consumer; the secret is written on the runner, never to the log"],
    ["API Ops (manual)", "Self-hosted runner", "workflow_dispatch, after approval in environment api-ops: puts one API into maintenance or back (section 12.4)"],
], [3.6, 3.8, 9.6], size=8.5)
h2("12.1 Why a self-hosted runner")
para("GitHub-hosted runners cannot reach a cluster on a laptop. A runner installed on the laptop picks up the deploy "
     "jobs and talks to the local cluster. Konnect is reachable from both runners.")
h2("12.2 Repository layout")
code([
    "airline-kong-poc/",
    "├── services/            Python services (flight_search, bookings, checkin, assistant, shared)",
    "├── openapi/             OpenAPI specs (generated + loyalty.yaml)",
    "├── kong/                decK files: plugins, consumers and groups, AI route, patches",
    "├── terraform/konnect/   control plane, data plane certificate, Config Store vault",
    "├── terraform/platform/  Kong data plane, Redis, Keycloak, services, monitoring, dashboards",
    "├── terraform/portal/    Dev Portal, pages, API publications, Service Catalog",
    "├── scripts/             build_kong_config, smoke_test, onboard_partner, make_postman",
    "├── postman/             Postman collection (environment file is git-ignored)",
    "├── tests/               pytest",
    "└── .github/workflows/   ci.yml, cd.yml, deploy.yml, rollback.yml, api-ops.yml, onboard-partner.yml",
])
h2("12.3 Secrets")
bullets([
    "KONNECT_TOKEN and GEMINI_API_KEY are stored as GitHub Actions secrets and as user environment variables on the laptop.",
    "The Gemini key goes into the Konnect Config Store, and the plugin references it as {vault://skylink-vault/gemini-api-key}.",
    "Keycloak client secrets are generated by Terraform and kept in Kubernetes secrets; scripts read them from there.",
    "Terraform state and the data plane certificate live in C:\\skylink-poc-state, outside the repository, shared by "
    "local runs and the runner.",
    "The repository is public. Workflows from outside contributors' pull requests wait for the owner's approval before "
    "they run, so nobody else can run code on the self-hosted runner; pull requests only run CI on GitHub-hosted "
    "runners, and the laptop runner is used only by pushes to main and manually started workflows.",
])

h2("12.4 API Ops: planned maintenance of one API")
para("Operators take one API out of service and bring it back through a controlled, audited process, without a "
     "deployment and without touching the other APIs.")
numbered([
    "Request: in GitHub, Actions → API Ops → Run workflow, choosing the API (bookings, flight-search, check-in or "
    "loyalty), the action (maintenance-on, maintenance-off or status), the message for callers and the expected end.",
    "Approval: the run waits in the api-ops environment until a required reviewer approves it. Nothing changes before.",
    "Change: scripts/api_ops.py adds Kong's request-termination plugin to that API's service in Konnect (HTTP 503 with "
    "a JSON body: message, until, since, by), or removes it. Both data planes apply it within seconds.",
    "Verification: the workflow calls the API through the gateway and fails unless it sees 503 (maintenance-on) or no "
    "503 (maintenance-off).",
    "Audit: the run summary records who requested it, who approved it, when, the message and the state of every API. "
    "Grafana shows the 503s for that service only.",
])
para("Design choices. The maintenance plugin is tagged api-ops, not skylink-poc, so the pipeline's decK sync never "
     "removes it. CD starts with a change-freeze check and refuses to deploy while any API is in maintenance, so a "
     "deployment cannot silently end a maintenance window. Authentication still runs first: callers without a valid "
     "token keep getting 401 and learn nothing about the maintenance. Verified: bookings in maintenance returned 503 with "
     "the message while flight search returned 200; after maintenance-off bookings returned 200 and the freeze was lifted.")

h2("12.5 Deployment approval")
para("Every change to the running platform needs a person to approve it in GitHub. The deploy steps live in one "
     "reusable workflow (deploy.yml), called by CD and by Rollback, so both run exactly the same steps.")
table(["Environment", "Used by", "Approver", "What waits"], [
    ["poc", "CD, Rollback, Onboard partner", "Required reviewer (platform owner)", "The deploy job: images, Terraform, decK, portal, smoke test"],
    ["api-ops", "API Ops", "Required reviewer (platform owner)", "Putting an API into maintenance or back"],
], [2.2, 4.2, 4.2, 6.4], size=8.5)
numbered([
    "A push to main runs CI (tests, spec drift, lint, Terraform validate, decK diff) on a GitHub-hosted runner.",
    "If CI passes, the deploy job shows 'Waiting for review'. The reviewer opens the run, checks the commit and the "
    "CI result, and clicks Review deployments → Approve and deploy (or Reject).",
    "After approval the self-hosted runner deploys. One deploy or rollback runs at a time (concurrency group "
    "deploy-poc); a newer one waits.",
    "The run summary keeps a release record: version deployed, version before, result, run link. GitHub's "
    "environment history shows who approved each deployment and when.",
])
para("In a real airline the reviewer would be a different person from the author (separation of duties), and "
     "production would be a separate environment after a staging deploy. The POC has one person and one cluster, so "
     "self-approval is allowed.")

h2("12.6 Rollback")
para("Rollback redeploys an earlier good version: one that CD deployed and that passed the smoke test. Code, Kong "
     "configuration and Dev Portal come from the same commit, so they go back together.")
numbered([
    "Decide: the smoke test fails (the release record then says to roll back), Grafana shows errors after a "
    "deploy, or the business asks for it.",
    "Request: GitHub → Actions → Rollback → Run workflow. Leave the version empty to go back to the version before "
    "the one running now, or enter a commit SHA from the list. A reason is required.",
    "Plan: the plan job reads the running version from Kubernetes and the list of good versions from GitHub's "
    "successful CD runs, refuses anything else, and shows the plan (from, to, the last ten good versions) in the "
    "run summary.",
    "Approval: the deploy job waits in environment poc until the reviewer approves.",
    "Deploy: the same steps as CD on the chosen commit. Images are rebuilt from Docker's cache in seconds; "
    "Terraform and decK return the gateway and portal to that version; the smoke test checks it.",
    "Record: the release record shows rollback, version deployed and version before.",
])
table(["Situation", "What to do"], [
    ["New version fails the smoke test", "Rollback with the version empty: the previous good version comes back"],
    ["Problem found later", "Rollback to the SHA of a known good version from the plan table"],
    ["Fix is ready", "Push the fix: CD deploys it after approval (rolling forward)"],
    ["One API is broken but the rest is fine", "API Ops maintenance-on for that API while the fix is prepared"],
], [6.0, 11.0], size=8.5)
para("Rollback skips the change freeze on purpose: it is the emergency fix. Limits in the POC: images live only "
     "in the laptop's Docker, so rollback rebuilds them from the old commit (a registry with signed images would keep "
     "them, see Golden Image); Terraform state is not versioned, so a rollback applies the old code on top of the "
     "current state, which is the normal Terraform way; data in Redis and Keycloak is not rolled back.")

# =====================================================================
h1("13. Developer Portal and Service Catalog")
h2("13.1 Private Developer Portal")
bullets([
    "Portal SkyLink Air Developers (https://4b2f6018bd41.us.kongportals.com), built entirely by Terraform with a "
    "SkyLink theme and menu.",
    "Public pages explain the APIs, getting a token and onboarding. The API reference itself is private: developers "
    "must sign up and be approved by the airline (auto-approval is off).",
    "Published APIs: Flight Search, Bookings, Check-in and Loyalty (mocked), each linked to its Kong gateway service. "
    "The AI route is internal and not published.",
    "Interactive documentation with Try it, from the same OpenAPI specs as the gateway configuration. The portal copy "
    "points at the gateway and declares the bearer-token scheme, and Kong's CORS plugin lets the browser call it.",
])
h2("13.2 Secure partner onboarding")
numbered([
    "The partner signs up on the portal; an administrator approves the developer in Konnect.",
    "The administrator runs the Onboard partner workflow (or scripts/onboard_partner.py). It creates a Keycloak "
    "client with the scopes flights, bookings and loyalty, and a Kong consumer in the travel-partners group, which "
    "applies 100 requests a minute and removes passport and phone numbers.",
    "The credentials are written to a file on the runner for secure hand-over; they are never printed or logged.",
    "The partner tests with Try it, then calls the gateway with its own token. Offboarding deletes the client and the "
    "consumer, so access stops at once.",
])
para("Verified with a new partner, acme-travel: 100 requests a minute, no passport or phone in bookings, 403 on "
     "check-in, and a decK sync leaves onboarded partners untouched (they carry their own tag).")
h2("13.3 Self-service application registration")
para("For low-risk data the portal also offers self-service access with application credentials issued by Konnect:")
numbered([
    "A signed-in developer creates an application in My Apps and requests access to the Flight Status for Partner "
    "Apps API.",
    "A SkyLink administrator approves the registration in Konnect (auto approval is off for developers and for "
    "registrations).",
    "The developer generates an API key for the application in the portal; it is shown once.",
    "The application calls GET /portal/flights/... with the key in the apikey header, or uses Try it with the key.",
    "Revoking the registration or deleting the key stops access within seconds; the key never existed outside Konnect "
    "and the data planes.",
])
para("How it is built: Terraform creates a key-auth application auth strategy and publishes the API with it. The API "
     "is implemented by its own Kong service (kong/portal-apps.yaml, route /portal), so Konnect adds its "
     "konnect-application-auth plugin to that service only and syncs the keys to both data planes; decK ignores this "
     "Konnect-managed plugin. The four contract APIs keep Keycloak OIDC: they are separate services and the portal's "
     "default strategy stays unset, so no existing consumer is affected. The service has the customer view of flight "
     "data (no base fare) and a 60 requests a minute limit per IP. The smoke test checks that a call without a key "
     "returns 401.")
table(["Access model", "Credential", "Issued by", "APIs", "Approval"], [
    ["Contract partner", "OAuth client credentials (JWT)", "Keycloak, via the onboarding workflow", "Flights, bookings, loyalty", "Admin runs the onboarding workflow"],
    ["Contract partner, certificate", "Client certificate (mTLS)", "SkyLink Partner CA", "Partner bookings (read-only)", "Admin issues the certificate"],
    ["Self-service app", "API key", "Konnect Dev Portal", "Flight Status for Partner Apps", "Admin approves the registration in Konnect"],
], [3.2, 3.4, 3.6, 3.4, 3.2], size=8.5)
h2("13.4 Service Catalog")
para("Six services are registered by Terraform with an owner team, a tier and a description: Flight Search, "
     "Bookings, Check-in, Loyalty, Disruption Assistant and AI Gateway, so platform teams can see every API in one place.")

# =====================================================================
h1("14. Demo script")
table(["#", "Show", "Expected result"], [
    ["1", "Konnect: airline-poc control plane", "Two data plane nodes connected; services and routes created by the pipeline"],
    ["2", "Call /flights/search with no token", "401: no route works without a valid token"],
    ["3", "Get a JWT from Keycloak and call again (Postman folder 2)", "200 with flights; X-Cache-Status Miss then Hit; no base fare; currency USD"],
    ["4", "Loop requests as travel-partner", "429 after 100 requests in a minute; mobile-app is unaffected"],
    ["5", "Call GET /bookings/ABC123 twenty times", "About 2 responses carry X-Service-Version: v2 (the canary)"],
    ["6", "GET /bookings as travel-partner", "No passport_number or phone in the response"],
    ["7", "GET /loyalty/SL-1000234", "Mocked response with no backend running"],
    ["8", "Chat page: ABC123 'My flight is delayed, what are my options?'", "Gemini answer listing SL206; source llm; cache Miss"],
    ["9", "Chat page: prompt-injection button", "Blocked by AI Prompt Guard; the assistant falls back to facts"],
    ["10", "Ask the same question twice, then for XYZ789", "Second answer: cache Hit, no Gemini tokens; XYZ789 gets its own answer"],
    ["11", "Grafana SkyLink dashboard", "Traffic by API and consumer, 429s, AI tokens by consumer, cache hit ratio, AI log lines"],
    ["12", "Dev Portal: sign up, approve, open an API, Try it with a token", "Private reference visible only after approval; live call through Kong"],
    ["13", "Run the Onboard partner workflow for a new partner", "New partner gets a token, partner limits and PII removal at once"],
    ["13a", "Dev Portal: create an app, request access, approve in Konnect, generate a key, call /portal/flights/search", "401 without the key, 200 with it; the OIDC APIs are unchanged"],
    ["13b", "Postman folder 8: partner mTLS with and without the client certificate", "200 as travel-partner with the certificate; 401 without it"],
    ["13c", "API Ops workflow: bookings maintenance-on, approve, call bookings and flight search; then maintenance-off", "Bookings 503 with the message, flight search 200; a deploy is refused during maintenance; back to 200 after"],
    ["14", "Delete one Kong pod", "Requests keep succeeding on the other pod; Kubernetes recreates it (HA)"],
    ["15", "Change an API, open a pull request, merge", "CI shows the decK diff; CD waits for approval, then deploys and the smoke test passes"],
    ["15a", "Rollback workflow with the version empty and a reason; approve", "Plan shows from/to; the previous version is deployed and smoke tested; release record says rollback"],
], [0.7, 6.8, 9.5], size=8.5)

# =====================================================================
h1("15. Risks and mitigations")
table(["#", "Risk", "Impact", "Mitigation"], [
    ["R1", "The Konnect trial ends (about 13 December 2026)", "Control plane deactivated; data planes lose their configuration", "Demo before then; everything is code, so a new organisation can be rebuilt by the pipeline in minutes"],
    ["R2", "Laptop memory (7.7 GB) — occurred during the build", "Windows paged out the Docker VM; probes timed out and pods restarted", "Kong capped at 2 replicas, Prometheus scrapes Kong only, tolerant probes; close browsers and other apps before the demo"],
    ["R3", "Gemini free-tier limits", "429 errors from Gemini during the demo", "Occurred: quota used up during the build. Kong token limits, semantic cache, assistant falls back to facts; the smoke test skips (not fails) LLM checks on Google's quota error. Use a fresh key or a paid tier for the demo"],
    ["R4", "Local cluster cannot be reached from GitHub-hosted runners", "Deploy job cannot run", "Self-hosted runner on the laptop"],
    ["R5", "A secret leaks into Git or chat", "Account misuse", "Secrets only in environment variables, GitHub secrets and the Konnect Config Store; rotate if exposed"],
], [0.9, 4.6, 4.8, 6.7], size=8.5)

# =====================================================================
h1("16. Delivery plan and status")
table(["Phase", "Content", "Estimate", "Status"], [
    ["0", "Python services, chat page, tests, OpenAPI specs, Konnect control plane", "n/a", "Done"],
    ["1", "Kong data plane ×2, services, Redis and Keycloak on Kubernetes (Terraform)", "1–2 h", "Done"],
    ["2", "Routes and plugins from OpenAPI (decK): OIDC, limits, cache, canary, transformers, mocking", "1–2 h", "Done"],
    ["3", "AI Gateway: Gemini via vault, guard, decorator, semantic cache, token limits, logging", "1–2 h", "Done"],
    ["4", "GitHub repository (private), Actions CI/CD, self-hosted runner", "1–2 h", "Done"],
    ["5", "Dev Portal, partner onboarding, Service Catalog, Prometheus, Grafana, Loki", "1–2 h", "Done"],
    ["6", "Demo rehearsal", "1 h", "Next"],
], [1.4, 9.6, 2.2, 3.8], size=9)

h1("Appendix A. Environment")
table(["Item", "Value"], [
    ["Konnect region", "US (us.api.konghq.com)"],
    ["Control plane", "airline-poc (hybrid, pinned client certificates); created by Terraform"],
    ["Kubernetes", "Docker Desktop, kubeadm, v1.36.1, single node; Docker memory limit 6 GB on a 7.7 GB laptop"],
    ["Tools", "Terraform 1.17, Helm 4.3, decK 1.65, kubectl, GitHub CLI 2.106, Python 3.12 in the images"],
    ["Kong Gateway", "3.13 Enterprise data plane, Helm chart kong/kong"],
    ["LLM", "Google Gemini gemini-3.5-flash (fallback 3.5-flash-lite) and gemini-embedding-001, reached only through Kong"],
    ["Repository", "github.com/sravanthi708/airline-and-travel-platform (private)"],
    ["URLs", "Gateway http://localhost · Keycloak http://localhost:8180 · Grafana http://localhost:3000 · Prometheus http://localhost:9090 · Dev Portal https://4b2f6018bd41.us.kongportals.com"],
], [4.0, 13.0], size=9)

# Ask Word to refresh fields (the table of contents) when the document is opened.
upd = OxmlElement("w:updateFields")
upd.set(qn("w:val"), "true")
doc.settings.element.append(upd)

doc.save(OUT)
print("wrote", OUT)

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
    ("A governed AI assistant. ", "Kong AI Gateway holds the Gemini key and blocks prompt injection. It masks "
     "passenger data, caps tokens for each consumer and logs every AI call."),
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
    "The laptop has about 8 GB of RAM, of which Docker may use 6 GB, so components have tight memory limits.",
    "Only free tiers are used: Gemini API free tier, GitHub Free, and open-source Prometheus, Grafana and Loki.",
])

# =====================================================================
h1("4. Requirements traceability")
para("Each requirement from the bootcamp brief, how the POC meets it, and its status on 6 December 2026.")
table(["#", "Requirement", "How the POC meets it", "Kong components", "Status"], [
    ["1", "OAuth / OIDC secured APIs", "Keycloak issues client-credentials JWTs; Kong validates them on every route", "openid-connect, Keycloak", "Planned"],
    ["2", "Rate limiting per consumer", "Different limits for mobile app, partners and ops agents, shared across both replicas through Redis", "rate-limiting-advanced", "Planned"],
    ["3", "Plan for HA", "Two data plane replicas, PodDisruptionBudget, HPA, Konnect-hosted control plane, Redis-backed state", "Hybrid mode, data plane", "In progress"],
    ["4", "Proxy cache, transformation, canary", "Flight search cached 60 s; PII removed for partners; Bookings v2 at 10%", "proxy-cache-advanced, request/response-transformer, canary", "Planned"],
    ["5", "AI gateway plugins for the use case", "Disruption Assistant route with prompt guard, sanitizer, decorator, semantic cache, proxy", "ai-proxy-advanced and others (section 10)", "Planned"],
    ["6", "AI usage controlled and logged", "Token budget for each consumer, plus logs and metrics for every AI call", "ai-rate-limiting-advanced, prometheus, file-log", "Planned"],
    ["7", "Data plane built from CI/CD", "Terraform creates the control plane and certificate; the pipeline deploys the data plane with Helm", "Konnect Terraform provider", "Control plane built"],
    ["8", "OAS converted in CI/CD into Konnect config", "Specs generated from the code, then decK openapi2kong, plugins added, deck gateway sync", "decK", "Specs built"],
    ["9", "Observe metrics in Prometheus / Grafana", "Kong Prometheus plugin, Grafana dashboards for APIs and AI, Loki for logs", "prometheus plugin, Konnect Analytics", "Planned"],
    ["10", "Private Developer Portal, try and test, partner onboarding", "Branded private portal; partners register an app and get credentials", "Konnect Dev Portal", "Planned"],
    ["11", "Service catalog for all APIs", "All five APIs registered with owners and links to specs", "Konnect Service Catalog", "Planned"],
    ["12", "Mock API when no upstream exists", "Loyalty API served from the examples in its OpenAPI spec", "mocking plugin", "Spec built"],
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
    ["Kong Gateway data plane ×2", "Kubernetes, namespace kong", "Handles all API and AI traffic and enforces every plugin"],
    ["Redis Stack", "Kubernetes, namespace kong", "Shared rate-limit counters, proxy cache and semantic-cache vectors"],
    ["Airline services", "Kubernetes, namespace airline", "Python FastAPI mock services: flight search, bookings v1 and v2, check-in, assistant"],
    ["Prometheus, Grafana, Loki, Alloy", "Kubernetes, namespace monitoring", "Metrics, dashboards and logs"],
    ["Google Gemini", "Google cloud (free tier)", "LLM behind Kong AI Gateway; only Kong holds the key"],
    ["GitHub and Actions", "GitHub; one runner on the laptop", "Source code, CI on GitHub-hosted runners, deployment on a self-hosted runner"],
], [5.0, 4.4, 7.6])

h2("5.2 Request path")
numbered([
    "A consumer gets a JWT from Keycloak (client-credentials flow) and calls https://localhost/… with it.",
    "The Kong data plane validates the token, identifies the consumer, and applies rate limits and traffic plugins.",
    "Kong forwards the request to the airline service inside the cluster, or answers it from cache or the Mocking plugin.",
    "For AI calls, the assistant calls the Kong route /ai/disruption. Kong applies the AI plugins and calls Gemini with "
    "a key that only Kong holds.",
    "Kong sends metrics to Prometheus and logs to Loki, and sends analytics to Konnect.",
])

# =====================================================================
h1("6. Kubernetes deployment design")
h2("6.1 Workloads and memory budget")
para("Docker Desktop may use 5.65 GB of memory. Each workload has a memory limit so that the stack fits:")
table(["Workload", "Namespace", "Replicas", "Memory request / limit"], [
    ["Kong Gateway data plane", "kong", "2 (HPA up to 3)", "256 Mi / 512 Mi each"],
    ["Redis Stack", "kong", "1", "128 Mi / 256 Mi"],
    ["flight-search, bookings-v1, bookings-v2, checkin, assistant", "airline", "1 each", "64 Mi / 128 Mi each"],
    ["Prometheus", "monitoring", "1", "256 Mi / 512 Mi"],
    ["Grafana", "monitoring", "1", "128 Mi / 256 Mi"],
    ["Loki (single binary) and Alloy", "monitoring", "1 each", "128 Mi / 256 Mi and 64 Mi / 128 Mi"],
    ["Keycloak (dev mode, H2 database)", "keycloak", "1", "512 Mi / 768 Mi"],
    ["Total of limits", "", "", "≈ 3.8 GiB, plus ≈ 1–1.5 GiB for Kubernetes itself"],
], [6.6, 2.4, 3.0, 5.0])

h2("6.2 High availability in the POC")
bullets([
    ("Control plane outside the cluster. ", "Konnect hosts the control plane. If it is unreachable, the data planes "
     "keep serving traffic with their last configuration."),
    ("Two data plane replicas. ", "A Kubernetes Service balances traffic across both pods. A PodDisruptionBudget "
     "keeps at least one pod running during upgrades, and an HPA adds a third under load."),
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
    ["Terraform state", "Local file", "Remote backend with locking"],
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
     "never drift from the code. loyalty.yaml is written by hand with example responses for the Mocking plugin.")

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
    "Scopes limit what each consumer can reach. For example, partners cannot call the internal AI route.",
])
h2("8.2 Consumers and limits")
table(["Consumer", "Auth", "Scopes", "API rate limit", "AI token budget"], [
    ["mobile-app", "OIDC client credentials", "flights, bookings, checkin, loyalty", "1,000 / minute", "n/a"],
    ["travel-partner", "OIDC client, issued at onboarding", "flights, bookings, loyalty", "100 / minute", "n/a"],
    ["ops-agent", "OIDC client credentials", "all APIs, assistant", "300 / minute", "20,000 tokens / hour"],
    ["assistant-service", "Key auth (internal)", "AI route only", "60 / minute", "50,000 tokens / hour"],
], [3.0, 3.6, 4.4, 2.8, 3.2], size=8.5)
h2("8.3 Protection against the threats in the brief")
bullets([
    ("Credential stuffing and abuse. ", "No route works without a valid token, and limits apply to each consumer "
     "and each IP, so one client cannot exhaust the platform."),
    ("Passenger data. ", "response-transformer removes passport numbers and phone numbers from booking responses "
     "for partner consumers. The assistant drops passenger data before calling the LLM, and AI Sanitizer masks "
     "anything that remains."),
    ("No direct exposure. ", "Services are ClusterIP only. The only entry point is the Kong LoadBalancer, and only "
     "Kong can reach Gemini."),
])

# =====================================================================
h1("9. Traffic management")
table(["Plugin", "Applied to", "Configuration", "Why"], [
    ["proxy-cache-advanced", "Flight Search GET routes", "TTL 60 s; Redis strategy; cache key includes query string", "Absorbs search spikes during disruptions"],
    ["canary", "Bookings service", "10% of traffic to bookings-v2; hash on consumer, so each client stays on one version", "Safe rollout of Bookings v2"],
    ["request-transformer", "Check-in", "Add X-Channel header from the consumer", "Upstream knows the channel without client changes"],
    ["response-transformer", "Bookings, for partner consumers", "Remove passenger.passport_number and passenger.phone", "Partners never receive passport data"],
    ["correlation-id", "All routes", "X-Correlation-ID header, echoed downstream", "Trace a request across Kong, service and logs"],
    ["mocking", "Loyalty", "Responses from examples in loyalty.yaml", "Partners can build against the API before the backend exists"],
], [3.4, 3.4, 5.8, 4.4], size=8.5)

# =====================================================================
figure("ai-flow.png", "Figure 2. Plugin chain on the AI route.", heading="10. AI Gateway: Disruption Assistant")
h2("10.1 How the assistant works")
numbered([
    "The assistant receives a question and an optional booking reference.",
    "It collects facts from the airline APIs: the booking, the flight status and rebooking options on the same and "
    "next day. It keeps only the first name and drops email, phone and passport number.",
    "It sends the facts and the question to the Kong route /ai/disruption/chat in OpenAI chat format.",
    "If Kong blocks the request (400) or the token budget runs out (429), the assistant still answers from the facts "
    "alone, so customers always get an answer.",
])
h2("10.2 AI plugins")
table(["Plugin", "Configuration", "Requirement covered"], [
    ["ai-proxy-advanced", "Provider Gemini (Flash model); API key stored in the Konnect Config Store and referenced as {vault://…}", "LLM never exposed; key never leaves Kong"],
    ["ai-prompt-decorator", "Prepends the airline system prompt: answer only from the given facts and never invent flights or prices", "Consistent, governed behaviour"],
    ["ai-prompt-guard", "Deny patterns such as 'ignore previous instructions' and 'system prompt'", "Blocks prompt injection"],
    ["ai-sanitizer", "Masks names, emails, phone numbers and passport numbers before the request leaves Kong", "Passenger data protection"],
    ["ai-semantic-cache", "Redis Stack vectors; Gemini embeddings; similarity threshold about 0.9", "Repeated questions cost nothing"],
    ["ai-rate-limiting-advanced", "Token budgets per consumer (section 8.2)", "AI usage controlled"],
    ["prometheus, file-log", "Token counts, model, latency and cost for every call", "AI usage logged"],
], [3.8, 8.0, 5.2], size=8.5)
para("Note: AI Sanitizer runs a separate PII service container. If the laptop cannot spare the memory, the POC "
     "relies on the assistant dropping passenger data plus deny patterns in AI Prompt Guard, and treats AI "
     "Sanitizer as the production design.", italic=True, color=MUTED, size=9.5)

# =====================================================================
h1("11. Observability")
table(["Signal", "Source", "Where to see it"], [
    ["API metrics", "Kong prometheus plugin: requests, status codes, latency, bandwidth for each service, route and consumer", "Grafana: Kong dashboard"],
    ["AI metrics", "Kong AI metrics: prompt and completion tokens, cost, model, cache hits", "Grafana: AI usage dashboard"],
    ["Logs", "Kong file-log to stdout, including consumer and AI usage fields; Alloy ships pod logs", "Grafana Explore with Loki"],
    ["Analytics", "Konnect telemetry from the data plane", "Konnect Analytics"],
    ["Service health", "Kubernetes probes and Kong upstream health checks", "kubectl, Grafana"],
], [2.6, 9.4, 5.0])
para("Planned Grafana dashboards: API traffic overview, latency and errors by route, cache hit rate, canary split "
     "between v1 and v2, AI tokens and cost by consumer, and blocked AI prompts.")

# =====================================================================
figure("cicd.png", "Figure 3. Pipeline from commit to running gateway.", heading="12. CI/CD pipeline")
table(["Stage", "Runs on", "Steps"], [
    ["CI (every pull request)", "GitHub-hosted runner", "pytest; export OpenAPI specs; lint the specs; deck file openapi2kong; add plugins with deck file add-plugins and patch; deck gateway diff against Konnect"],
    ["CD (merge to main)", "Self-hosted runner on the laptop", "docker build the service images; terraform apply (Konnect objects, Kong data plane, workloads); deck gateway sync; publish specs to the portal and catalog"],
    ["Verify", "Self-hosted runner", "Smoke tests through Kong (auth, rate limit, cache, canary, AI route)"],
], [3.6, 3.8, 9.6], size=8.5)
h2("12.1 Why a self-hosted runner")
para("GitHub-hosted runners cannot reach a cluster on a laptop. A runner installed on the laptop picks up the deploy "
     "jobs and talks to the local cluster. Konnect is reachable from both runners.")
h2("12.2 Repository layout")
code([
    "airline-kong-poc/",
    "├── services/            Python services (flight_search, bookings, checkin, assistant, shared)",
    "├── openapi/             OpenAPI specs (generated + loyalty.yaml)",
    "├── kong/                decK files: plugins, consumers, AI route",
    "├── terraform/konnect/   control plane, data plane certificate, portal, catalog",
    "├── terraform/platform/  Kong data plane, Redis, services, monitoring (Helm)",
    "├── observability/       Grafana dashboards",
    "├── tests/               pytest",
    "└── .github/workflows/   ci.yml, cd.yml",
])
h2("12.3 Secrets")
bullets([
    "KONNECT_TOKEN and GEMINI_API_KEY are stored as GitHub Actions secrets and as user environment variables on the laptop.",
    "The Gemini key goes into the Konnect Config Store, and the plugin references it as {vault://…}.",
    "The data plane certificate and key are generated by Terraform, kept out of Git and loaded into a Kubernetes secret.",
])

# =====================================================================
h1("13. Developer Portal and Service Catalog")
h2("13.1 Private Developer Portal")
bullets([
    "Private portal with SkyLink Air branding. Visitors must sign in, and the airline approves new developers.",
    "Published APIs: Flight Search, Bookings, Check-in and Loyalty (mocked). The AI route is internal and not published.",
    "Interactive documentation with try-it, generated from the same OpenAPI specs as the gateway configuration.",
])
h2("13.2 Secure partner onboarding")
numbered([
    "The partner registers on the portal and the airline approves the account.",
    "The partner creates an application and requests access to the APIs it needs.",
    "After approval, a script calls the Keycloak admin API to create a client for the application, and the partner "
    "receives its credentials, linked to the travel-partner limits. (The Konnect portal cannot create Keycloak "
    "clients by itself, so this step is scripted.)",
    "The partner tests in the portal, then calls the gateway with its own token.",
])
h2("13.3 Service Catalog")
para("All five services are registered with an owner, a description, a link to their OpenAPI spec and their "
     "gateway service, so platform teams can see every API in one place.")

# =====================================================================
h1("14. Demo script")
table(["#", "Show", "Expected result"], [
    ["1", "Konnect: airline-poc control plane", "Two data plane nodes connected; services and routes created by the pipeline"],
    ["2", "Call /flights/search with no token", "401: no route works without a valid token"],
    ["3", "Get a JWT from Keycloak and call again", "200 with flights; repeat the call to get the cached copy (same generated_at, X-Cache-Status: Hit)"],
    ["4", "Loop requests as travel-partner", "429 after 100 requests in a minute; mobile-app is unaffected"],
    ["5", "Call GET /bookings/ABC123 twenty times", "About 2 responses carry X-Service-Version: v2 (the canary)"],
    ["6", "GET /bookings as travel-partner", "No passport_number or phone in the response"],
    ["7", "GET /loyalty/SL-1000234", "Mocked response with no backend running"],
    ["8", "Chat page: ABC123 'My flight is delayed, what are my options?'", "Gemini answer listing SL206; source llm"],
    ["9", "Chat page: prompt-injection button", "Blocked by AI Prompt Guard; the assistant falls back to facts"],
    ["10", "Ask the same question twice", "Second answer comes from the semantic cache, with no Gemini tokens used"],
    ["11", "Grafana dashboards", "Traffic, cache hits, canary split, AI tokens by consumer"],
    ["12", "Delete one Kong pod during a load test", "No failed requests; Kubernetes recreates the pod (HA)"],
    ["13", "Change an API, open a pull request, merge", "The pipeline shows a diff, then syncs Konnect and the portal automatically"],
], [0.7, 6.8, 9.5], size=8.5)

# =====================================================================
h1("15. Risks and mitigations")
table(["#", "Risk", "Impact", "Mitigation"], [
    ["R1", "The Konnect trial has expired or excludes Enterprise or AI plugins", "OIDC, canary, proxy-cache-advanced and AI plugins would be unavailable", "Ask the Kong bootcamp contact to extend the trial; check the plugin list in Konnect first"],
    ["R2", "Laptop memory (about 8 GB)", "Pods evicted or slow", "Memory limits on every pod; Gemini runs in the cloud; Keycloak in dev mode with a small heap; optional parts can be switched off"],
    ["R3", "Gemini free-tier limits", "429 errors from Gemini during the demo", "Kong token limits, semantic cache, assistant falls back to facts"],
    ["R4", "Local cluster cannot be reached from GitHub-hosted runners", "Deploy job cannot run", "Self-hosted runner on the laptop"],
    ["R5", "A secret leaks into Git or chat", "Account misuse", "Secrets only in environment variables, GitHub secrets and the Konnect Config Store; rotate if exposed"],
], [0.9, 4.6, 4.8, 6.7], size=8.5)

# =====================================================================
h1("16. Delivery plan and status")
table(["Phase", "Content", "Estimate", "Status"], [
    ["0", "Python services, chat page, tests, OpenAPI specs, Konnect control plane", "n/a", "Done"],
    ["1", "Kong data plane ×2, services, Redis and monitoring on Kubernetes (Terraform)", "1–2 h", "Cluster installing"],
    ["2", "Routes and plugins from OpenAPI (decK): OIDC, limits, cache, canary, transformers, mocking", "1–2 h", "Not started"],
    ["3", "AI Gateway: Gemini, guard, sanitizer, decorator, semantic cache, token limits, logging", "1–2 h", "Not started"],
    ["4", "GitHub repository, Actions workflows, self-hosted runner", "1–2 h", "Not started"],
    ["5", "Dev Portal, Service Catalog, Grafana dashboards, demo rehearsal", "1–2 h", "Not started"],
], [1.4, 9.6, 2.2, 3.8], size=9)

h1("Appendix A. Environment")
table(["Item", "Value"], [
    ["Konnect region", "US (us.api.konghq.com)"],
    ["Control plane", "airline-poc (hybrid, pinned client certificates); created by Terraform"],
    ["Kubernetes", "Docker Desktop, kubeadm, v1.36.1, single node; Docker memory limit 5.65 GB"],
    ["Tools", "Terraform 1.17, Helm 4.3, decK, kubectl, GitHub CLI 2.106, Python 3.12 in the images"],
    ["LLM", "Google Gemini (free tier), reached only through Kong AI Gateway"],
], [4.0, 13.0], size=9)

# Ask Word to refresh fields (the table of contents) when the document is opened.
upd = OxmlElement("w:updateFields")
upd.set(qn("w:val"), "true")
doc.settings.element.append(upd)

doc.save(OUT)
print("wrote", OUT)

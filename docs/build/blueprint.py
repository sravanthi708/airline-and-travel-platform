"""Builds docs/SkyLink-Kong-POC-Blueprint.docx on Kong's blueprint template (python-docx).

The template is not stored in this public repository: it carries Kong branding and another
engagement's sample text. Pass its path, or keep it in Downloads:

    python docs/build/blueprint.py ["C:/path/Kong Blueprint Template_v1.0.docx"]

Kong's cover, fonts, footer and styles are kept; every sample paragraph after the cover is
removed and replaced with the SkyLink content below, in the template's section structure.
"""
import copy
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

DOCS = Path(__file__).resolve().parents[1]
DIAGRAMS = DOCS / "diagrams"
OUT = DOCS / "SkyLink-Kong-POC-Blueprint.docx"
DEFAULT_TEMPLATE = Path.home() / "Downloads" / "20260901 Kong Blueprint Template_v1.0 (1).docx"
TEMPLATE = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TEMPLATE
if not TEMPLATE.exists():
    sys.exit(f"Kong blueprint template not found: {TEMPLATE}")

# Template look
INK = RGBColor(0x00, 0x14, 0x08)
GREY = RGBColor(0x66, 0x66, 0x66)
H3_GREY = RGBColor(0x43, 0x43, 0x43)
CODE_GREEN = RGBColor(0x18, 0x80, 0x38)
LIME = "ccff00"
TEXT_WIDTH_IN = 7.0          # Letter, 0.75" margins
LANDSCAPE_WIDTH_IN = 9.5

doc = Document(str(TEMPLATE))
body = doc.element.body


# =====================================================================
# 1. Strip the template's sample content, keep the cover
# =====================================================================
def _text(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


children = list(body.iterchildren())
toc_heading = next(el for el in children if el.tag == qn("w:p") and _text(el).strip() == "Table of Contents")
after = False
for el in children:
    if el is toc_heading:
        after = True
        continue
    if after and el.tag != qn("w:sectPr"):
        body.remove(el)

# Cover: authors
author_paras = [el for el in children[:children.index(toc_heading)]
                if el.tag == qn("w:p") and _text(el).strip() == "@konghq.com"]
author_lines = ["sravanthi708 (GitHub)", "SkyLink Air POC · Kong AI Expert Partner bootcamp, use case 4"]
for i, el in enumerate(author_paras):
    if i < len(author_lines):
        ts = list(el.iter(qn("w:t")))
        ts[0].text = author_lines[i]
        for t in ts[1:]:
            t.text = ""
    else:
        el.getparent().remove(el)


def _replace_runs(part_el, mapping):
    """Replace text in a header/footer, joining runs a phrase is split across."""
    for p in part_el.iter(qn("w:p")):
        ts = list(p.iter(qn("w:t")))
        full = "".join(t.text or "" for t in ts)
        for old, new in mapping.items():
            if old in full and ts:
                full = full.replace(old, new)
                ts[0].text = full
                for t in ts[1:]:
                    t.text = ""


cover_section = doc.sections[0]
_replace_runs(cover_section.first_page_header._element, {
    "Customer Name": "Airline & Travel Platform",
    "Gateway Blueprint / Engagement Journal": "Booking APIs + AI Disruption Assistant — POC Solution Blueprint",
    "Version 1.0 — August 2026": "Version 2.0 — December 2026",
})
# Move the cover title block from the first-page header into the page itself: Word shows header
# text faded while editing, and the template leaves a large gap above the subtitle.
_hdr = cover_section.first_page_header._element
_cover_paras = list(_hdr.iter(qn("w:p")))
_first_body = body[0]
for i, p_el in enumerate(_cover_paras):
    clone = copy.deepcopy(p_el)
    spacing = clone.find(qn("w:pPr") + "/" + qn("w:spacing"))
    if spacing is not None:
        spacing.set(qn("w:before"), {0: "1100", 1: "700"}.get(i, spacing.get(qn("w:before")) or "0"))
    for r in clone.iter(qn("w:r")):          # title and subtitle: dark and bold
        rPr = r.find(qn("w:rPr"))
        if rPr is not None and i < 2 and rPr.find(qn("w:b")) is None:
            b = OxmlElement("w:b")
            b.set(qn("w:val"), "1")
            rPr.insert(0, b)
    _first_body.addprevious(clone)
    if i:
        p_el.getparent().remove(p_el)
    else:
        for r in list(p_el.iter(qn("w:r"))):
            r.getparent().remove(r)

for s in doc.sections:
    for f in (s.footer, s.first_page_footer):
        _replace_runs(f._element, {"CPF Confidential": "Airline & Travel Platform — Confidential"})

cp = doc.core_properties
cp.title = "Airline & Travel Platform: Booking APIs + AI Disruption Assistant — POC Solution Blueprint"
cp.subject = "Kong Konnect proof of concept: airline APIs and AI Disruption Assistant"
cp.author = "sravanthi708"
cp.last_modified_by = "sravanthi708"
cp.comments = ""
cp.keywords = "Kong Konnect, AI Gateway, blueprint"


# =====================================================================
# 2. Helpers in the template's formatting
# =====================================================================
def _set_spacing(p, before=None, after=None, line=276):
    pf = p.paragraph_format
    if before is not None:
        pf.space_before = Pt(before / 20)
    if after is not None:
        pf.space_after = Pt(after / 20)
    if line:
        pf.line_spacing = line / 240


def _rich(p, text, size=None, color=None, bold=False, italic=False):
    """Add text with **bold** and `code` (template green) markup."""
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("`"):
            r = p.add_run(part[1:-1])
            r.font.color.rgb = CODE_GREEN
        else:
            r = p.add_run(part)
            if color is not None:
                r.font.color.rgb = color
        if bold:
            r.bold = True
        if italic:
            r.italic = True
        if size:
            r.font.size = Pt(size)
    return p


headings = []


def h1(text, page_break=True):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.page_break_before = page_break
    _set_spacing(p, before=0, after=200, line=288)
    r = p.add_run(text)
    r.font.name = "Funnel Display Light"
    r.font.size = Pt(24)
    r.font.color.rgb = INK
    headings.append(text)
    return p


def h2(text):
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.keep_with_next = True
    _set_spacing(p, before=360, after=120)
    r = p.add_run(text)
    r.font.size = Pt(16)
    r.font.color.rgb = RGBColor(0, 0, 0)
    return p


def h3(text):
    p = doc.add_paragraph(style="Heading 3")
    p.paragraph_format.keep_with_next = True
    _set_spacing(p, before=320, after=80)
    r = p.add_run(text)
    r.font.name = "Funnel Display"
    r.font.color.rgb = H3_GREY
    return p


def para(text, italic=False, color=None, size=None, align=None, after=200, keep=False):
    p = doc.add_paragraph()
    _set_spacing(p, after=after)
    _rich(p, text, size=size, color=color, italic=italic)
    if align:
        p.alignment = align
    if keep:
        p.paragraph_format.keep_with_next = True
    return p


def label(text):
    """Bold capitals sub-label, as in the template's roadmap (INFRASTRUCTURE, ...)."""
    p = doc.add_paragraph()
    _set_spacing(p, after=120)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text.upper())
    r.bold = True
    return p


def _num_pr(p, num_id, ilvl=0):
    pPr = p._p.get_or_add_pPr()
    numPr = OxmlElement("w:numPr")
    lvl = OxmlElement("w:ilvl")
    lvl.set(qn("w:val"), str(ilvl))
    nid = OxmlElement("w:numId")
    nid.set(qn("w:val"), str(num_id))
    numPr.append(lvl)
    numPr.append(nid)
    pPr.insert(0, numPr)
    p.paragraph_format.left_indent = Inches(0.5)
    p.paragraph_format.first_line_indent = Inches(-0.25)


BULLET_NUM = 18          # template's ● list


def bullets(items):
    for it in items:
        p = doc.add_paragraph()
        _set_spacing(p, after=120)
        _num_pr(p, BULLET_NUM)
        if isinstance(it, tuple):
            _rich(p, f"**{it[0]}**{it[1]}")
        else:
            _rich(p, it)


_numbering = doc.part.numbering_part.element
_decimal_abstract = None
for num in _numbering.findall(qn("w:num")):
    if num.get(qn("w:numId")) == "14":
        _decimal_abstract = num.find(qn("w:abstractNumId")).get(qn("w:val"))
_next_num = [max(int(n.get(qn("w:numId"))) for n in _numbering.findall(qn("w:num"))) + 1]


def numbered(items):
    """Decimal list (template list 14) that restarts at 1."""
    nid = _next_num[0]
    _next_num[0] += 1
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(nid))
    a = OxmlElement("w:abstractNumId")
    a.set(qn("w:val"), _decimal_abstract)
    num.append(a)
    ov = OxmlElement("w:lvlOverride")
    ov.set(qn("w:ilvl"), "0")
    so = OxmlElement("w:startOverride")
    so.set(qn("w:val"), "1")
    ov.append(so)
    num.append(ov)
    _numbering.append(num)
    for it in items:
        p = doc.add_paragraph()
        _set_spacing(p, after=120)
        _num_pr(p, nid)
        _rich(p, it)


def _cell_props(cell, fill=None, header=False):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "4")
        b.set(qn("w:space"), "0")
        b.set(qn("w:color"), "cccccc")
        borders.append(b)
    tcPr.append(borders)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill or "auto")
    tcPr.append(shd)
    mar = OxmlElement("w:tcMar")
    for side, w in (("top", 80 if header else 100), ("left", 120 if header else 100),
                    ("bottom", 80 if header else 100), ("right", 120 if header else 100)):
        m = OxmlElement(f"w:{side}")
        m.set(qn("w:w"), str(w))
        m.set(qn("w:type"), "dxa")
        mar.append(m)
    tcPr.append(mar)


def table(headers, rows, widths_in, size=10):
    """Template table: lime header row, light grey borders, 10 pt text."""
    total = sum(widths_in)
    widths = [w * TEXT_WIDTH_IN / total for w in widths_in]
    t = doc.add_table(rows=1, cols=len(headers))
    tblPr = t._tbl.tblPr
    for tag, attrs in (("w:tblW", {"w:w": str(int(TEXT_WIDTH_IN * 1440)), "w:type": "dxa"}),
                       ("w:tblLayout", {"w:type": "fixed"})):
        el = OxmlElement(tag)
        for k, v in attrs.items():
            el.set(qn(k), v)
        tblPr.append(el)
    grid = t._tbl.tblGrid
    for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths[i] * 1440)))

    def fill_row(row, values, header):
        trPr = row._tr.get_or_add_trPr()
        el = OxmlElement("w:tblHeader" if header else "w:cantSplit")
        el.set(qn("w:val"), "true")
        trPr.append(el)
        for i, val in enumerate(values):
            c = row.cells[i]
            c.width = Inches(widths[i])
            _cell_props(c, fill=LIME if header else None, header=header)
            lines = str(val).split("\n")
            for j, line in enumerate(lines):
                p = c.paragraphs[0] if j == 0 else c.add_paragraph()
                _set_spacing(p, after=0)
                if header:
                    r = p.add_run(line)
                    r.bold = True
                    r.font.size = Pt(size)
                    r.font.color.rgb = INK
                else:
                    _rich(p, line, size=size)

    fill_row(t.rows[0], headers, True)
    for r in rows:
        fill_row(t.add_row(), r, False)
    spacer = doc.add_paragraph()
    _set_spacing(spacer, after=60, line=240)
    return t


def code(lines):
    p = doc.add_paragraph()
    _set_spacing(p, after=200, line=240)
    p.paragraph_format.left_indent = Inches(0.2)
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), "f3f3f3")
    pPr.append(shd)
    for i, line in enumerate(lines):
        r = p.add_run(line)
        r.font.name = "Consolas"
        r.font.size = Pt(8.5)
        if i < len(lines) - 1:
            r.add_break()


def caption(text):
    para(text, italic=True, color=GREY, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)


def picture(png, width_in, text):
    doc.add_picture(str(DIAGRAMS / png), width=Inches(width_in))
    pic = doc.paragraphs[-1]
    pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic.paragraph_format.keep_with_next = True
    caption(text)


def _clean_sectPr(sectPr):
    for tag in ("w:titlePg", "w:pgNumType"):
        for el in sectPr.findall(qn(tag)):
            sectPr.remove(el)


def _new_section(landscape):
    s = doc.add_section(WD_SECTION.NEW_PAGE)
    s.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    s.page_width, s.page_height = (Inches(11), Inches(8.5)) if landscape else (Inches(8.5), Inches(11))
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(s, side, Inches(0.75))
    _clean_sectPr(s._sectPr)
    brk = doc.paragraphs[-1]
    _set_spacing(brk, before=0, after=0, line=None)
    return s


def landscape_figures(figures):
    """Diagrams on their own landscape pages, so every label stays readable.

    figures: list of (png, caption, height_in or None)."""
    _new_section(True)
    for i, (png, text, height_in) in enumerate(figures):
        if height_in:
            doc.add_picture(str(DIAGRAMS / png), height=Inches(height_in))
        else:
            doc.add_picture(str(DIAGRAMS / png), width=Inches(LANDSCAPE_WIDTH_IN))
        pic = doc.paragraphs[-1]
        pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pic.paragraph_format.keep_with_next = True
        pic.paragraph_format.page_break_before = bool(i)
        _set_spacing(pic, before=0, after=0, line=None)
        caption(text)
    _new_section(False)


# =====================================================================
# 3. Content, in the template's structure
# =====================================================================

# ---------------------------------------------------------------------
h1("1. Executive Summary")
para("SkyLink Air, a fictional global airline, exposes APIs for flight search, bookings, check-in and loyalty points "
     "to its mobile app, its operations agents and a growing number of travel partners. During disruptions such as "
     "fog or strikes, traffic on these APIs spikes exactly when customers and agents most need fast, accurate help. "
     "The airline also wants an AI assistant for disruptions, without exposing its LLM provider directly, leaking "
     "passenger data or losing control of AI cost.")
para("This Blueprint documents the Kong Konnect proof of concept (POC) built for that situation in December 2026, "
     "and the path from the POC to production. Everything described as built was deployed from code and verified "
     "by an automated 26-check smoke test. The design emphasizes:")
bullets([
    ("One governed front door", " — a two-replica Kong Gateway data plane in front of every API call and every LLM "
     "call; nothing in the cluster is reachable any other way. Kong is built on NGINX, so no separate edge proxy is needed."),
    ("Identity first, three ways in", " — OpenID Connect (Keycloak JWTs with per-API scopes) for apps and contract "
     "partners, client-certificate mTLS for partners that cannot use OAuth, and Dev Portal application keys for "
     "self-service partners."),
    ("Traffic built for disruption spikes", " — rate limits per consumer, group and IP shared through Redis, a cached "
     "flight search, a 10 % canary for Bookings v2, request and response transformation, and a mocked Loyalty API."),
    ("A governed AI assistant", " — Kong AI Gateway holds the Gemini key in the Konnect vault, blocks prompt "
     "injection and passport numbers, decorates every prompt with airline policy, caches repeated answers "
     "semantically, caps tokens per consumer and logs every call without prompt text."),
    ("Gated, reversible delivery", " — Terraform and decK from GitHub Actions, OpenAPI as the source of truth, an "
     "approval before every deployment, one-click rollback to any good version, and API Ops maintenance windows "
     "with a change freeze."),
])
para("The POC runs on a single laptop (Docker Desktop Kubernetes) against Kong Konnect in the US region. The "
     "production target (Section 5.3) keeps the same configuration-as-code and changes only the infrastructure "
     "underneath: managed Kubernetes across availability zones, managed Redis, a production identity provider and "
     "signed golden images. Decisions taken, accepted limitations and open questions are recorded in Sections 4, 5 "
     "and Appendix A.")
table(["Area", "Status at the end of the POC"], [
    ["API security", "**Done** — OIDC with scopes, mTLS for partners, app keys via the Dev Portal"],
    ["Traffic management and HA", "**Done** — limits, cache, canary, transformers, mocking, 2 × Kong data planes"],
    ["AI Gateway", "**Done** — vault key, guard, decorator, semantic cache, token budget, failover, logging"],
    ["Delivery and operations", "**Done** — CI/CD from OpenAPI, approval, rollback, API Ops, smoke test"],
    ["Developer experience", "**Done** — private Dev Portal, onboarding workflow, app registration, Service Catalog"],
    ["Golden image", "**Done** (Section 9.6) — built in CI, Trivy gate, GHCR, cosign keyless signature, SBOM and SLSA provenance, verified at deploy, enforced by Kyverno"],
], [2.2, 4.8])

# ---------------------------------------------------------------------
h1("2. Current State Assessment")
para("SkyLink Air is fictional: the current state below is the starting point described in the bootcamp brief "
     "(use case 4, Airline & Travel Platform), and the reason each part of the POC exists.", italic=True, color=GREY)
h2("2.1 Current API & AI Landscape")
para("SkyLink's digital channels depend on four business APIs and one planned AI capability:")
table(["API", "What it does", "Upstream in the POC"], [
    ["Flight Search", "Search flights, live flight status, list of current disruptions", "Python FastAPI service"],
    ["Bookings", "Get, create and rebook bookings; v2 adds ancillaries and self-service options", "Python FastAPI, v1 and v2"],
    ["Check-in", "Online check-in and boarding passes; refuses cancelled flights", "Python FastAPI service"],
    ["Loyalty", "Points balance, tier and history", "No backend yet: Kong Mocking plugin"],
    ["Disruption Assistant", "AI help during delays and cancellations, in English and Spanish", "Python FastAPI + Gemini via Kong"],
], [1.6, 3.4, 2.0])
table(["Consumer", "Channel", "What they need"], [
    ["Mobile app", "Customer app", "Fast flight search and booking; the highest request volume"],
    ["Travel partners", "Third-party agencies", "Self-service onboarding, fair-use limits, never passenger passport data"],
    ["Ops agents", "Airport and contact-centre staff", "Rebooking options during disruptions, through the AI assistant"],
], [1.5, 2.0, 3.5])
table(["Aspect", "Current state (before the POC)"], [
    ["Access pattern", "Each service exposed on its own; no single entry point"],
    ["Authentication", "Per service and inconsistent; partner credentials issued by e-mail"],
    ["Rate limiting", "None; one partner or bot can exhaust a service during a disruption"],
    ["Passenger data", "Full booking records, including passport and phone, returned to every caller"],
    ["AI usage", "No governed path to an LLM; keys would sit in application code"],
    ["Change process", "Manual; no approval, audit trail or rollback"],
    ["Observability", "Service logs only; no per-consumer view of traffic or AI cost"],
], [1.8, 5.2])
para("Mock data contains four disruption scenarios used throughout the demo:")
table(["Booking ref", "Passenger", "Flight", "Situation"], [
    ["ABC123", "Maria Garcia", "SL202 LHR → DXB", "Delayed 3 hours: fog at Heathrow"],
    ["XYZ789", "Arjun Mehta", "SL303 DXB → SIN", "Cancelled: ground staff strike in Dubai"],
    ["GHI012", "Priya Sharma", "SL404 DEL → BOM", "Delayed 45 minutes: late inbound aircraft"],
    ["DEF456", "James Chen", "SL101 JFK → LHR", "On time"],
], [1.1, 1.4, 1.7, 2.8])

h2("2.2 Platform Environment")
table(["Component", "POC environment"], [
    ["Environment", "One laptop: Docker Desktop Kubernetes (kubeadm, v1.36, single node), 6 GB for Docker on 7.7 GB RAM"],
    ["Gateway", "Kong Gateway 3.13 Enterprise data plane (Helm chart kong/kong), hybrid mode, DB-less at runtime"],
    ["Control plane", "Kong Konnect, US region, control plane `airline-poc` (trial ends about 13 December 2026)"],
    ["Source control & CI/CD", "GitHub (public repository), GitHub Actions; GitHub-hosted runners for CI, a self-hosted runner on the laptop for deployment"],
    ["Infrastructure as Code", "Terraform, three stacks: `terraform/konnect`, `terraform/platform`, `terraform/portal`; Helm via Terraform"],
    ["Configuration management", "decK: OpenAPI → openapi2kong → patches and plugins → `deck gateway sync --select-tag skylink-poc`"],
    ["Edge", "Kong itself: the Kong proxy is the LoadBalancer Service (Kong Gateway is built on NGINX/OpenResty)"],
    ["Identity", "Keycloak (realm `skylink`, dev mode) for OIDC; SkyLink Partner CA for mTLS; Konnect for app keys"],
    ["Secret management", "Konnect Config Store vault, GitHub Actions secrets, Kubernetes secrets; nothing in Git"],
    ["Shared state", "Redis Stack: rate-limit counters, proxy cache, semantic-cache vectors"],
    ["Observability", "Kong Prometheus plugin, Prometheus, Grafana, Loki, Grafana Alloy, Konnect Analytics"],
    ["LLM", "Google Gemini (free tier): gemini-3.5-flash, gemini-3.5-flash-lite, gemini-embedding-001"],
], [1.9, 5.1])

h2("2.3 Identified Gaps and Challenges")
h3("No single, governed front door")
para("Services are reachable individually, so security, limits and logging would have to be rebuilt in every service "
     "and would drift apart. The POC puts Kong in front of everything and makes services ClusterIP only.")
h3("Inconsistent identity and slow partner onboarding")
para("Partners receive credentials manually and some cannot handle OAuth at all. The POC offers three governed "
     "access models (OIDC, mTLS, portal app keys) and a scripted onboarding workflow.")
h3("Traffic spikes during disruptions")
para("Fog or a strike multiplies flight-search and rebooking traffic within minutes. Without shared limits and "
     "caching, one consumer can starve the others and the backend.")
h3("Passenger data exposure")
para("Partners should never see passport or phone numbers, and an LLM should never receive them. The POC removes "
     "them at the gateway for partners and before the LLM call for the assistant, and blocks prompts that contain them.")
h3("Ungoverned AI usage and cost")
para("Calling an LLM directly would put a provider key in application code, with no per-consumer budget, no "
     "protection against prompt injection and no record of token use.")
h3("Manual, unaudited change")
para("Without a pipeline, gateway configuration drifts from the API contracts and changes cannot be approved, "
     "audited or rolled back.")

h2("2.4 Gap Analysis")
table(["Gap", "Before", "POC (target state for these capabilities)"], [
    ["Front door", "Services exposed individually", "Kong as the single entry point; services ClusterIP only"],
    ["Consumer identity", "Ad hoc credentials", "Keycloak OIDC with per-API scopes; mTLS; Konnect app keys"],
    ["Rate limiting", "None", "Per consumer, consumer group and IP, shared across replicas in Redis; a global per-IP cap in Kong"],
    ["Spike absorption", "Every request hits the backend", "60 s Redis proxy cache on flight search"],
    ["Data protection", "Full records to every caller", "PII removed for partners; assistant drops PII; prompt guard"],
    ["AI governance", "No governed LLM path", "AI Gateway: vault key, guard, decorator, semantic cache, token budget, failover"],
    ["Release safety", "Big-bang releases", "10 % canary; approval; rollback; smoke test"],
    ["Operations", "Manual, unaudited", "API Ops maintenance with approval, verification and audit record"],
    ["Visibility", "Service logs", "Per-consumer API and AI metrics, dashboards, alerts, redacted JSON logs"],
    ["Partner experience", "E-mail and PDFs", "Private Dev Portal with Try it, self-service app registration"],
], [1.5, 2.0, 3.5])

# ---------------------------------------------------------------------
h1("3. Non-Functional Requirements Traceability")
para("Each requirement from the bootcamp brief, the architectural response and its status in December 2026.")
table(["Requirement", "Architectural response", "Status"], [
    ["OAuth / OIDC secured APIs", "Keycloak client-credentials JWTs; `openid-connect` validates signature, issuer, expiry and a per-API scope on every route", "Done"],
    ["Client-to-gateway mTLS", "`mtls-auth` on an HTTPS-only `/partner` route; certificates signed by the SkyLink Partner CA; CN mapped to the consumer; TLS terminates in Kong", "Done"],
    ["Rate limiting per consumer", "`rate-limiting-advanced`: 1,000 / 300 / 100 requests a minute for mobile app, ops agents and the travel-partners group; Redis-backed", "Done"],
    ["Plan for HA", "2 × Kong (PDB, HPA, probes), Konnect-hosted control plane, shared state in Redis (Section 5.2)", "Done"],
    ["Proxy cache, transformation, canary", "Flight search cached 60 s; request and response transformers; PII removal; Bookings v2 at 10 %", "Done"],
    ["AI Gateway plugins for the use case", "OIDC, prompt guard, prompt decorator, semantic cache, AI rate limiting, AI Proxy Advanced with failover (Section 7.3)", "Done"],
    ["AI usage controlled and logged", "20,000 tokens / hour per consumer; tokens, model and cache status in metrics and JSON logs, no prompt text", "Done"],
    ["Data plane built from CI/CD", "GitHub Actions runs Terraform: control plane, DP certificate, vault, then the data plane with Helm", "Done"],
    ["OAS converted in CI/CD into Konnect config", "Specs generated from code, linted, converted with openapi2kong, plugins added, `deck gateway sync`", "Done"],
    ["Prometheus / Grafana metrics", "Kong Prometheus plugin, SkyLink and Kong dashboards, alert rules, Loki for logs", "Done"],
    ["Private Developer Portal, try and test, onboarding", "Branded private portal with approval, Try it, onboarding workflow, self-service app registration with key auth", "Done"],
    ["Service Catalog", "Six services with owner, tier and description", "Done"],
    ["Mock API without an upstream", "Loyalty API served from the examples in its OpenAPI spec", "Done"],
    ["API Ops", "Maintenance on/off per API with approval, verification, audit record and change freeze (Section 10.5)", "Done"],
    ["DevOps: CI/CD, approval, rollback", "Approval on every deployment; rollback to any good version; same steps for both (Sections 10.2–10.4)", "Done"],
    ["Golden image", "Pinned and patched base, hash-locked dependencies; Trivy gate; GHCR; cosign keyless signature, SBOM, SLSA provenance; deploy-time verification; Kyverno admission (Section 9.6)", "Done"],
    ["Documentation", "This Blueprint, in the Kong standard template; README; diagrams generated from code", "Done"],
], [2.0, 4.1, 0.9], size=9)

# ---------------------------------------------------------------------
h1("4. Architecture Principles and Design Rationale")
principles = [
    ("1. One Front Door, Two Layers",
     "All API traffic enters through Kong; the services have no other exposure (Figure 3). Kong Gateway is built on NGINX "
     "(OpenResty), so it needs no separate edge proxy: global plugins do the coarse, cheap protection first (a per-IP "
     "request cap and a body-size limit), then route plugins do everything that needs API knowledge: identity, "
     "scopes, consumer limits, caching, transformation and AI policy."),
    ("2. Identity First, Fail Closed",
     "No route works without a credential, except the public chat page, which has its own per-IP limit. Kong runs "
     "authentication before limits, cache and maintenance, so an unauthenticated caller learns nothing about an API. "
     "Each API needs its own scope, so a partner with a valid token still gets 403 on check-in."),
    ("3. The API Contract Is the Source of Truth",
     "Routes are generated from OpenAPI specs, and four of the specs are generated from the service code. CI fails if "
     "a spec drifts from the code, lints every spec and shows the decK diff before anything is deployed. The Dev "
     "Portal publishes the same specs, so documentation cannot drift from the gateway either."),
    ("4. Everything as Code, Nothing by Hand",
     "Terraform builds Konnect, the cluster workloads and the portal; decK owns the gateway configuration through the "
     "`skylink-poc` tag. Objects owned by other processes carry their own tags (`api-ops` maintenance plugins, "
     "onboarded partners) or are Konnect-managed, so a sync never removes them."),
    ("5. Secrets Never Leave the Gateway",
     "The Gemini key lives only in the Konnect Config Store and is referenced as `{vault://skylink-vault/gemini-api-key}`. "
     "Logs remove Authorization headers and mask `key=` in upstream URLs. Private keys of the partner CA stay outside "
     "the repository."),
    ("6. Minimise Passenger Data",
     "Partners never receive passport or phone numbers; the assistant sends the LLM only a first name and flight facts; "
     "AI Prompt Guard rejects prompts containing passport-like numbers; AI logs keep tokens and model, never text."),
    ("7. Every Change Is Gated and Reversible",
     "A person approves every deployment, rollback and maintenance window. A smoke test proves each deployment. Any "
     "earlier good version can be redeployed in minutes, and a change freeze stops deployments during maintenance."),
    ("8. Right-Size for the Laptop, Design for Production",
     "The POC fits in 6 GB with explicit memory limits and two replicas. Replica counts, HPA ceilings and resources "
     "are Terraform variables, so the same code scales to the production target without redesign."),
]
for title, text in principles:
    p = para(f"**{title}**", after=80, keep=True)
    para(text)

# ---------------------------------------------------------------------
h1("5. Target Architecture Design")
para("This chapter documents three stages: the POC as built (December 2026), the production target, and the "
     "longer-term North Star.")
h2("5.1 Deployment Topology Overview")
table(["Stage", "Topology", "Trigger"], [
    ["POC (built)", "Konnect control plane (US) · one laptop cluster: 2 × Kong DP, Redis, Keycloak, 5 services, monitoring", "Bootcamp demo, December 2026"],
    ["Production target", "Konnect control plane · managed Kubernetes across 3 availability zones per region · DPs per region behind a cloud load balancer · managed Redis · corporate IdP", "POC accepted; Konnect plan purchased"],
    ["North Star", "Multi-region active-active data planes, GitOps (Konnect + Argo CD), Dedicated Cloud Gateways where it fits, MCP and agent governance", "Partner and AI traffic growth"],
], [1.4, 3.9, 1.7])

h2("5.2 POC Architecture (as built)")
para("Figure 1 gives the overview; Figure 2 shows every component, port, route and plugin that the repository "
     "creates; Figure 3 is the network view: what is published on the laptop, what stays private inside the "
     "cluster, and what goes out to the Internet. All are generated from `docs/build/diagrams.py`.")
landscape_figures([
    ("architecture.png", "Figure 1. POC architecture overview.", None),
    ("architecture-detailed.png", "Figure 2. Detailed architecture: every component, route and plugin chain created "
     "by the code (Terraform, Helm and decK).", 6.4),
    ("network.png", "Figure 3. Network view of the local POC: published ports, private cluster networks and "
     "outbound connections.", 6.4),
])
h3("Components")
table(["Component", "Runs in", "Role"], [
    ["Konnect control plane airline-poc", "Kong Konnect (SaaS, US)", "Holds all gateway configuration and pushes it to the data planes over mTLS"],
    ["Konnect Config Store", "Kong Konnect", "Vault for the Gemini API key, referenced by the AI plugins"],
    ["Dev Portal, app registration, Service Catalog", "Kong Konnect", "Partner onboarding, docs and Try it, API keys for portal apps, inventory of all APIs"],
    ["Kong Gateway data plane × 2", "Kubernetes, ns kong (LoadBalancer)", "Single entry point (:80 HTTP, :443 HTTPS and mTLS); enforces every API and AI plugin; config from Konnect, no database"],
    ["Redis Stack", "Kubernetes, ns kong", "Rate-limit counters, proxy cache, semantic-cache vectors"],
    ["Keycloak", "Kubernetes, ns keycloak", "OIDC server: realm skylink, one client per consumer app"],
    ["Airline services", "Kubernetes, ns airline", "FastAPI: flight-search, bookings v1 and v2, checkin, assistant"],
    ["Prometheus, Grafana, Loki, Alloy", "Kubernetes, ns monitoring", "Metrics, dashboards, alerts and logs"],
    ["Google Gemini", "Google cloud", "LLM behind Kong AI Gateway; only Kong holds the key"],
    ["GitHub Actions + runners", "GitHub; one runner on the laptop", "CI on GitHub-hosted runners; deployments on the self-hosted runner"],
], [2.2, 1.8, 3.0], size=9)
h3("Request Path")
numbered([
    "A consumer gets a credential: a Keycloak JWT (client credentials), a partner client certificate, or a Dev Portal "
    "application key.",
    "Kong accepts the connection on localhost:80 (HTTP) or :443 (HTTPS, where it also performs the mTLS handshake) "
    "and applies its global edge plugins: a per-IP request cap and a 1 MB body limit.",
    "Kong identifies the consumer, checks the scope, applies limits and traffic plugins, then forwards the request to "
    "the service — or answers it from cache, the Mocking plugin or a maintenance response.",
    "For AI calls the assistant gets its own Keycloak token and calls `/ai/disruption/chat`; Kong applies the AI "
    "plugins and calls Gemini with the key from the Konnect vault.",
    "Kong exposes metrics to Prometheus, writes redacted JSON logs that Alloy ships to Loki, and sends analytics to Konnect.",
])
h3("Network View: Exposed, Private, Outbound (Figure 3)")
para("The whole POC runs on one Windows laptop. Docker Desktop runs Kubernetes inside a WSL2 virtual machine, which "
     "is the single Kubernetes node (`docker-desktop`, node IP 192.168.65.3). Inside it, pods get addresses from "
     "10.1.0.0/16 and Services from 10.96.0.0/12; these addresses exist only inside the VM. A Service of type "
     "LoadBalancer is the only way in: Docker Desktop publishes its port on the laptop.")
table(["Port on the laptop", "Goes to", "Why it is published", "Production"], [
    [":80 and :443", "Kong (kong-proxy)", "The API front door; :443 is HTTPS and partner mTLS", "Public NLB → Kong only"],
    [":8180", "Keycloak", "Clients on the laptop (Postman, smoke test) fetch tokens", "Corporate IdP, own endpoint"],
    [":3000", "Grafana", "Dashboards for the demo", "Internal network / SSO only"],
    [":9090", "Prometheus", "Alerts and queries for the demo", "Internal network only"],
    ["127.0.0.1:6443", "Kubernetes API", "kubectl, Terraform and Helm on the laptop and runner", "Private API endpoint"],
], [1.3, 1.4, 2.5, 1.8], size=9)
bullets([
    ("Private (cluster only). ", "The five airline services (:8000), Redis (:6379), Loki, Alloy, CoreDNS, "
     "metrics-server and Kong's status port (:8100) are ClusterIP: nothing outside the VM can reach them. Only Kong "
     "calls the services; the assistant calls back through the kong-proxy ClusterIP for the AI route and the MCP server."),
    ("Outbound only. ", "Kong connects out over 443 to the Konnect control plane (config, mTLS), Konnect telemetry and "
     "Google Gemini; the runner connects out to GitHub and the Konnect API. The home router does no port forwarding, "
     "so nothing on the Internet can open a connection to the laptop."),
    ("Same Wi-Fi. ", "Docker Desktop binds published ports on all interfaces, and Windows has an inbound firewall rule "
     "for Docker on the Public profile, so other devices on the same Wi-Fi can reach the five published ports. "
     "Acceptable for a demo on a trusted network; to restrict it, remove that firewall rule or publish only on "
     "127.0.0.1. The Kubernetes API listens on 127.0.0.1 only."),
    ("No NetworkPolicies. ", "The pod network is flat: any pod can reach any other pod. Production adds "
     "NetworkPolicies (only Kong may call the services; only Kong may reach Redis) and TLS between Kong and services."),
])
h3("Kubernetes Workloads and Memory Budget")
table(["Workload", "Namespace", "Replicas", "Memory request / limit"], [
    ["Kong Gateway data plane", "kong", "2 (HPA; ceiling is a variable)", "limit 768 Mi each; mem_cache 64 MB"],
    ["Redis Stack", "kong", "1", "128 Mi / 256 Mi"],
    ["flight-search, bookings-v1, bookings-v2, checkin, assistant", "airline", "1 each", "64 Mi / 128 Mi each"],
    ["Prometheus (scrapes Kong only)", "monitoring", "1", "200 Mi / 512 Mi"],
    ["Grafana", "monitoring", "1", "128 Mi / 256 Mi"],
    ["Loki (single binary) and Alloy", "monitoring", "1 each", "128 Mi / 384 Mi and 64 Mi / 200 Mi"],
    ["Keycloak (dev mode, H2)", "keycloak", "1", "512 Mi / 1 Gi"],
], [2.8, 1.0, 1.5, 1.7], size=9)
para("Lessons from the build: when Windows ran short of memory it paged out the Docker VM, health checks timed out "
     "and pods restarted; both Kong pods were once OOM-killed at 512 Mi during such a stall. The fixes were explicit "
     "limits, Kong at 768 Mi with a 64 MB cache, Prometheus scraping Kong only, tolerant probes, and closing other "
     "applications during the demo.", italic=True, color=GREY, size=9.5)
h3("Edge Layer (Kong, No Separate Proxy)")
bullets([
    "Kong Gateway is built on NGINX (OpenResty), so it is the edge itself: the `kong-proxy` Service is the "
    "LoadBalancer (`localhost:80` and `:443`). An earlier version of the POC ran two NGINX pods in front of Kong; "
    "they were removed because they duplicated what Kong already does.",
    "Global plugins (`kong/global.yaml`) run on every route before any route policy: `rate-limiting` caps each "
    "client IP at 100 requests a second (its headers hidden, so clients see only the per-consumer limits), and "
    "`request-size-limiting` rejects bodies over 1 MB.",
    "Port 443: Kong terminates TLS itself and performs the mTLS handshake for the `/partner` route.",
    "Timeouts, the correlation ID and JSON access logs come from Kong's service settings and the correlation-id "
    "and file-log plugins.",
])
h3("High Availability")
bullets([
    ("Control plane outside the cluster. ", "If Konnect is unreachable, the data planes keep serving with their last configuration."),
    ("Two data planes. ", "The LoadBalancer Service balances across both Kong pods and sends traffic only to ready "
     "pods; a PodDisruptionBudget keeps one Kong pod during upgrades; an HPA scales on CPU."),
    ("Shared state. ", "Limits and caches live in Redis, so they stay correct whichever pod serves a request."),
    ("Health checks. ", "Readiness and liveness probes on Kong and every service."),
    ("Verified. ", "Deleting one Kong pod during a load test: requests keep succeeding and Kubernetes replaces the pod."),
])
h3("Limitations (Accepted for the POC)")
bullets([
    "One node, so a node failure stops everything; HA is shown at pod level only.",
    "Redis and Keycloak are single pods; Keycloak runs in dev mode with an in-memory database.",
    "Terraform state lives in local files (`C:\\skylink-poc-state`), shared by the laptop and the runner.",
    "Traffic inside the cluster is plain HTTP; the Gemini free tier allows only 20 requests a day.",
])

h2("5.3 Target State: Production")
bullets([
    ("Cluster: ", "managed Kubernetes (for example EKS) across three availability zones per region; Kong data planes "
     "with pod anti-affinity and at least three replicas per region, behind a cloud load balancer (NLB), "
     "optionally with a WAF in front; Kong stays the gateway and needs no separate NGINX layer."),
    ("Control plane: ", "Konnect (unchanged); data planes in each region connect outbound over mTLS."),
    ("State: ", "managed Redis with replication for limits and caches; Terraform remote state with locking."),
    ("Identity: ", "the airline's corporate IdP (or a clustered Keycloak with a database); partner certificates from "
     "the corporate PKI with OCSP."),
    ("Supply chain: ", "golden images built in CI, scanned, signed and pulled by digest from a registry (Section 9.6)."),
    ("Environments: ", "dev → staging → production with the same pipeline; approval before production only."),
    ("AI: ", "a paid LLM tier, a second provider as failover target, and the AI Sanitizer PII service."),
])
h2("5.4 North Star")
para("Multi-region active-active data planes with latency-based DNS, configuration managed through GitOps (Konnect "
     "with Argo CD), Konnect Dedicated Cloud Gateways for partner-facing APIs where a managed data plane is simpler, "
     "and the AI Gateway extended to MCP servers and agents (Section 12).")
h2("5.5 Comparative Analysis")
table(["Aspect", "POC", "Production target", "North Star"], [
    ["Data planes", "2 pods, 1 node", "3+ per region, 3 AZs", "Multi-region active-active"],
    ["Edge", "Kong as the LoadBalancer", "Cloud NLB (+ WAF) in front of Kong", "Global load balancing"],
    ["Shared state", "Redis pod", "Managed Redis, replicated", "Regional Redis"],
    ["Identity", "Keycloak dev mode", "Corporate IdP / clustered Keycloak", "Same + agent identities"],
    ["Images", "Golden images in GHCR, signed, by digest", "Same, corporate registry", "Same"],
    ["Failure domain", "Laptop", "Availability zone", "Region"],
    ["Operational complexity", "Low", "Medium", "Higher upfront, lower steady state"],
], [1.5, 1.6, 2.0, 1.9], size=9)
h2("5.6 Redis Infrastructure")
para("One Redis Stack instance is the shared-state backbone of the gateway:")
bullets([
    "Rate-limit counters for consumers, the travel-partners group, IP limits and AI token budgets — shared by both "
    "data planes, so limits are correct whichever pod serves a request.",
    "Proxy cache for flight search (`proxy-cache-advanced`, 60 s), shared across pods.",
    "Vector index for the AI semantic cache (3,072-dimension Gemini embeddings, cosine distance).",
])
para("Redis Stack (not plain Redis) is needed for the vector search used by `ai-semantic-cache`. In production it "
     "becomes a managed, replicated service; if Redis is unavailable, rate limiting falls back to local counters.")

# ---------------------------------------------------------------------
h1("6. Routing & Model Selection Design")
h2("6.1 Design Goals")
bullets([
    "One path prefix per API, generated from its OpenAPI spec; nobody creates routes in the Konnect UI.",
    "Separate routes for separate access models (OIDC, mTLS, portal app keys), so each keeps its own plugins.",
    "One internal AI route, OpenAI-compatible, so the provider is an implementation detail of the gateway.",
])
h2("6.2 API Routing")
table(["API", "Gateway path", "Methods", "Upstream"], [
    ["Flight Search", "/flights/search\n/flights/{flight_number}/status\n/disruptions", "GET", "flight-search:8000"],
    ["Bookings", "/bookings\n/bookings/{pnr}\n/bookings/{pnr}/rebook", "POST, GET, POST", "bookings-v1 (90 %), bookings-v2 (10 %)"],
    ["Check-in", "/checkin\n/checkin/{pnr}", "POST, GET", "checkin:8000"],
    ["Loyalty", "/loyalty/{member_id}\n/loyalty/{member_id}/transactions", "GET", "None: Mocking plugin"],
    ["Disruption Assistant", "/assistant (chat page)\n/assistant/chat", "GET, POST", "assistant:8000"],
    ["AI route (internal)", "/ai/disruption/chat", "POST", "Gemini via AI Proxy Advanced"],
    ["Partner mTLS", "/partner/bookings/{pnr} (HTTPS only)", "GET", "bookings-v1:8000"],
    ["Portal apps", "/portal/flights/…", "GET", "flight-search:8000"],
], [1.4, 2.6, 1.1, 1.9], size=9)
para("Specs live in `openapi/`. Four are generated from the Python code by `scripts/export_openapi.py`; "
     "`loyalty.yaml` is written by hand with example responses for the Mocking plugin. Partner API routes also accept "
     "OPTIONS, so the CORS plugin can answer the Dev Portal's browser preflights before authentication.")
h2("6.3 Versioning and Canary Release")
para("Bookings v2 runs beside v1. The `canary` plugin sends 10 % of Bookings requests to v2 (hash `none`, per request, "
     "so the split is visible in a demo; production would hash on the consumer). Responses carry X-Service-Version. "
     "Rolling v2 forward or back is a change of the percentage in Git, deployed through the normal pipeline.")
h2("6.4 Mocked API")
para("The Loyalty API has no backend yet. The `mocking` plugin answers from the examples in `loyalty.yaml`, behind "
     "the same OIDC and limits as the real APIs, so partners can build against it today and nothing changes for them "
     "when the backend arrives.")
h2("6.5 Model Catalogue: Google Gemini")
table(["Model", "Used for", "Notes"], [
    ["gemini-3.5-flash-lite", "Primary chat model", "Fastest, largest free-tier quota; OpenAI-format requests translated by AI Proxy Advanced"],
    ["gemini-3.5-flash", "Failover target", "Priority balancer: used when the primary fails; 20 s per-target timeout"],
    ["gemini-embedding-001", "Semantic cache embeddings", "3,072 dimensions, stored in Redis Stack"],
], [1.8, 1.8, 3.4], size=9)
para("Gemini 2.5 models are no longer offered to new API keys, which forced the move to the 3.5 family during the "
     "build — a real example of why model choice belongs in gateway configuration, not in application code. The free "
     "tier allows 20 requests a day; the smoke test skips LLM checks when Google returns its quota error.")
h2("6.6 Base Path Strategy")
para("APIs use business paths (`/flights`, `/bookings`, `/checkin`, `/loyalty`). The AI route `/ai/disruption/chat` "
     "is purpose-named rather than provider-named, so switching from Gemini to another provider changes no client. "
     "Access-model routes (`/partner`, `/portal`) are separate prefixes because they carry different plugins.")
h2("6.7 Adding a New API or Model")
numbered([
    "API: add the service and its OpenAPI spec; add its plugins in `kong/plugins.yaml`; open a pull request. CI shows "
    "the decK diff; after approval CD syncs Kong and Terraform publishes it to the portal and the Service Catalog.",
    "Model: add a target to `ai-proxy-advanced` in `kong/ai.yaml` (model name and priority); the key reference stays the "
    "same or a new vault entry is added. Clients do not change.",
])

# ---------------------------------------------------------------------
h1("7. Policy Chain Architecture")
h2("7.1 Design Objectives")
bullets([
    "Defence in depth: the edge, identity and limits run before a request reaches a service or a model.",
    "Fail closed: no credential, no access; authentication runs before maintenance and cache.",
    "Graceful degradation: when the AI Gateway blocks a prompt or a budget runs out, the assistant still answers from facts.",
    "Consistent errors: 401, 403, 429 (with Retry-After) and 503 with a JSON body that clients can act on.",
])
h2("7.2 The API Policy Chain")
picture("api-flow.png", TEXT_WIDTH_IN, "Figure 4. Order in which Kong handles an API request.")
table(["Phase", "Purpose", "Policies", "Status"], [
    ["1. Edge", "Absorb abuse cheaply", "Global rate-limiting per IP, request-size-limiting (kong/global.yaml)", "Done"],
    ["2. Identity", "Authenticate and attribute", "openid-connect (scopes), mtls-auth, konnect-application-auth", "Done"],
    ["3. Limits", "Protect backends, fairness", "rate-limiting-advanced per consumer, group and IP (Redis)", "Done"],
    ["4. Traffic", "Spikes and safe releases", "proxy-cache-advanced, request-transformer, canary, mocking", "Done"],
    ["5. Data protection", "Least data to each caller", "response-transformer-advanced (PII, base fare), security headers", "Done"],
    ["6. Operations", "Planned maintenance", "request-termination (API Ops, tag api-ops)", "Done"],
    ["7. Observability", "Measure and audit", "correlation-id, prometheus, file-log (redacted), Konnect analytics", "Done"],
], [1.1, 1.6, 3.4, 0.9], size=9)

h2("7.3 The AI Policy Chain")
picture("ai-flow.png", TEXT_WIDTH_IN, "Figure 5. Plugin chain on the AI route.")
table(["Plugin", "Configuration", "Requirement covered"], [
    ["openid-connect", "Only the Keycloak client assistant-service with scope ai; mobile-app gets 403", "Who may use the LLM"],
    ["ai-prompt-guard", "Deny patterns: 'ignore previous instructions', 'reveal your system prompt', jailbreak phrases, passport-like numbers", "Prompt injection and PII in prompts"],
    ["ai-prompt-decorator", "Prepends airline policy: disruptions only, never reveal instructions, never promise compensation", "Consistent, governed behaviour"],
    ["ai-semantic-cache", "Redis Stack vectors; gemini-embedding-001; cosine threshold 0.004 (rewording of the same booking question 0.0025 = hit; another booking 0.009–0.03 = miss)", "Repeated questions cost no tokens and never leak another passenger's answer"],
    ["ai-rate-limiting-advanced", "20,000 tokens per hour per consumer, counted in Redis", "AI cost control"],
    ["ai-proxy-advanced", "gemini-3.5-flash-lite → 3.5-flash (priority, 20 s timeout); key `{vault://skylink-vault/gemini-api-key}`; statistics logged, payloads not", "LLM never exposed; key never leaves Konnect and Kong"],
    ["prometheus, file-log", "Tokens, model, cache status and latency per consumer", "AI usage logged"],
], [1.6, 3.6, 1.8], size=9)
h3("How the Assistant Uses the AI Gateway")
numbered([
    "The assistant receives a question and an optional booking reference.",
    "It collects facts from the airline APIs (booking, flight status, rebooking options), keeps only the first name and "
    "drops e-mail, phone and passport number.",
    "It gets a Keycloak token as assistant-service and sends facts and question in one user message to "
    "`/ai/disruption/chat` (OpenAI format), so the semantic cache and prompt guard see the booking context.",
    "Greetings and off-topic questions get a polite scope message; topics with no data get a hand-off to an agent; if "
    "Kong blocks the prompt (400) or a budget runs out (429), the assistant answers from the facts alone.",
])

h2("7.4 Identity & Consumer Mapping")
bullets([
    "Keycloak runs in the cluster with realm `skylink` defined as code. Each consumer application has a client ID and "
    "secret and uses the client-credentials flow; the issuer URL is fixed so tokens fetched outside the cluster "
    "validate inside it.",
    "`openid-connect` validates the JWT with Keycloak's JWKS (signature, issuer, expiry, scopes) and maps the `azp` "
    "claim to a Kong consumer. Each API requires its own scope.",
    "`mtls-auth` maps the certificate CN to a consumer; Konnect maps portal application keys to the application.",
])
table(["Consumer", "Credential", "Scopes / access", "API limit", "AI budget"], [
    ["mobile-app", "OIDC client credentials", "flights, bookings, checkin, loyalty", "1,000 / min", "—"],
    ["ops-agent", "OIDC client credentials", "all APIs, assistant", "300 / min", "—"],
    ["travel-partner, onboarded partners", "OIDC client (onboarding workflow)", "flights, bookings, loyalty", "100 / min (group)", "—"],
    ["travel-partner (mTLS)", "Client certificate, SkyLink Partner CA", "GET /partner/bookings/{pnr}", "100 / min (group)", "—"],
    ["Portal applications", "Konnect API key (`apikey`)", "/portal flight status", "60 / min per IP", "—"],
    ["assistant-service", "OIDC client credentials", "ai (AI route only)", "chat page 30 / min per IP", "20,000 tokens / h"],
], [1.5, 1.6, 1.6, 1.2, 1.1], size=9)

h2("7.5 Client-to-Gateway Mutual TLS")
para("Partners that cannot handle OAuth tokens call an HTTPS-only route with a client certificate. Kong terminates "
     "TLS on 443 and performs the handshake. `mtls-auth` accepts only certificates signed by the SkyLink "
     "Partner CA and maps the CN to the consumer, so the partner's limit and PII rules apply. Only the public CA "
     "certificate is in Git; `scripts/mtls_certs.py` creates the CA and issues certificates. Revocation checks are "
     "skipped for the private POC CA; production would use the corporate PKI with OCSP and short-lived certificates.")
table(["Test (smoke test)", "Result"], [
    ["Certificate signed by the SkyLink CA, CN travel-partner", "200; consumer travel-partner; 100 / minute; no passport or phone"],
    ["No client certificate", "401 No required TLS certificate was sent"],
    ["Self-signed certificate with the same CN", "401 TLS certificate failed verification"],
    ["Plain HTTP on the mTLS route", "426 Please use HTTPS protocol"],
], [3.3, 3.7], size=9)

h2("7.6 Rate Limiting & Error Shaping")
bullets([
    "Edge: a global Kong `rate-limiting` plugin caps each IP at 100 requests a second, and `request-size-limiting` at 1 MB, before any route policy.",
    "Gateway: `rate-limiting-advanced` per consumer (mobile-app 1,000, ops-agent 300 a minute), per consumer group "
    "(travel-partners 100) and per IP for public routes, with counters in Redis shared by both data planes.",
    "AI: `ai-rate-limiting-advanced` counts tokens, not requests: 20,000 an hour per consumer.",
    "Clients receive 429 with Retry-After and X-RateLimit headers; the assistant turns a 429 into a fact-based answer.",
])
h2("7.7 Caching & Transformation")
table(["Plugin", "Applied to", "Configuration", "Why"], [
    ["proxy-cache-advanced", "Flight Search GETs", "60 s, Redis, key includes query and consumer", "Absorbs search spikes"],
    ["request-transformer", "Flight Search", "Removes Authorization after OIDC validated it", "Makes responses cacheable"],
    ["canary", "Bookings", "10 % to bookings-v2", "Safe rollout of v2"],
    ["request-transformer", "Check-in", "Add X-Channel: digital; drop X-Internal-Debug", "Channel info without client changes"],
    ["response-transformer-advanced", "Flight Search", "Remove internal base fare; add currency", "Customers see the final fare"],
    ["response-transformer-advanced", "Bookings, travel-partners", "Remove passport_number and phone", "Partners never see passport data"],
    ["response-transformer", "Global", "Remove Server; add X-Content-Type-Options, X-Frame-Options", "Hide technology; security headers"],
    ["correlation-id, cors", "Global", "X-Correlation-ID; Dev Portal origin incl. private-network preflight", "Tracing; Try it from the browser"],
], [1.8, 1.3, 2.3, 1.6], size=9)
h2("7.8 AI Safety & Guardrails")
bullets([
    "Implemented: prompt guard (injection phrases, passport numbers), prompt decorator (airline policy), PII removed by "
    "the assistant before the LLM call, no prompt or answer text in logs, token budgets.",
    "Not deployed: AI Sanitizer needs a separate PII service container that the laptop cannot spare memory for; it is "
    "part of the production design (Appendix A, question 3).",
])

# ---------------------------------------------------------------------
h1("8. Observability Architecture")
h2("8.1 Design Objectives")
para("For every API and AI call: who called, what it cost (requests, tokens), where latency came from (Kong or "
     "upstream), and whether the platform is healthy — without logging secrets or passenger data.")
h2("8.2 Telemetry Pipeline")
code([
    "Kong data planes                                      │",
    "  ├─ prometheus plugin (/metrics) ──→ Prometheus ──→ Grafana (SkyLink + Kong dashboards, alert rules)",
    "  ├─ file-log (JSON, redacted) ── stdout ── Alloy ──→ Loki ──→ Grafana log panels",
    "  └─ Konnect telemetry (mTLS) ──────────────────────→ Konnect Analytics",
    "Airline services, Keycloak ─── stdout ── Alloy ───────┘",
])
h2("8.3 Metrics, Dashboards and Alerts")
table(["Signal", "Source", "Where to see it"], [
    ["API metrics", "Requests, status codes, latency and bandwidth per service, route and consumer", "Grafana: SkyLink dashboard, Kong dashboard"],
    ["AI metrics", "Prompt and completion tokens, model, cache hit/miss, LLM and embedding latency", "Grafana: AI Gateway row"],
    ["Logs", "One JSON line per call: consumer, route, status, latency, correlation ID, AI fields; tokens removed", "Grafana log panels (search by correlation ID)"],
    ["Alerts", "Data planes disconnected, 5xx above 5 %, consumer rate limited, AI tokens above 75 % of budget", "Prometheus Alerts tab"],
    ["Analytics", "Konnect telemetry from both data planes", "Konnect Analytics"],
], [1.2, 3.6, 2.2], size=9)
para("Grafana: http://localhost:3000 (read-only without login). Prometheus: http://localhost:9090.")
h2("8.4 AI-Specific Metrics")
bullets([
    "Tokens by consumer and model, and the remaining budget (X-AI-RateLimit headers).",
    "Semantic cache hit ratio — every hit is a Gemini call not made.",
    "Blocked prompts (400 from AI Prompt Guard) and LLM latency compared with gateway latency.",
])
h2("8.5 Logging Strategy")
table(["Log source", "Destination", "Rationale"], [
    ["Kong file-log (per request)", "stdout → Alloy → Loki", "Audit of every call; Authorization and cookies removed; key= masked; ai.proxy.tried_targets dropped"],
    ["Services, Keycloak", "stdout → Alloy → Loki", "Application troubleshooting"],
    ["Pipeline and API Ops runs", "GitHub Actions run summaries", "Release and maintenance audit records"],
], [1.8, 1.7, 3.5], size=9)
h2("8.6 Cardinality Management")
para("Consumer labels are bounded (one per application or partner, not per end user), so per-consumer Prometheus "
     "metrics are safe. Per-passenger attribution would belong in logs, not metric labels.")
h2("8.7 Known Risks")
bullets([
    "A secret in a log is a breach: found during the build (Gemini `?key=` in `upstream_uri`), fixed in the log "
    "plugin configuration, old logs purged and the key rotated.",
    "Monitoring shares the laptop's memory; Prometheus scrapes Kong only to stay within budget.",
])

# ---------------------------------------------------------------------
h1("9. Security Architecture")
h2("9.1 Design Objectives")
para("Layered controls so that the edge, identity, scopes and limits run before any service or model is reached; "
     "secrets and passenger data never leave the places they belong; every change is approved and recorded.")
h2("9.2 Transport Security")
bullets([
    "Data plane to control plane: outbound mTLS with a pinned certificate created by Terraform.",
    "Clients to gateway: HTTPS with client certificates on the `/partner` route (TLS terminates in Kong); plain "
    "HTTP is answered with 426.",
    "Gateway to Gemini: HTTPS. Inside the POC cluster traffic is plain HTTP — accepted for the POC; production would "
    "add TLS at the load balancer and, where required, a service mesh.",
])
h2("9.3 Identity Architecture")
table(["Access model", "Credential", "Issued by", "APIs", "Approval"], [
    ["Contract partner", "OAuth client credentials (JWT)", "Keycloak, via the onboarding workflow", "Flights, bookings, loyalty", "Admin runs the onboarding workflow"],
    ["Contract partner, certificate", "Client certificate (mTLS)", "SkyLink Partner CA", "Partner bookings (read-only)", "Admin issues the certificate"],
    ["Self-service app", "API key", "Konnect Dev Portal", "Flight Status for Partner Apps", "Admin approves the registration"],
    ["Internal apps", "OAuth client credentials (JWT)", "Keycloak (Terraform)", "By scope", "Code review"],
], [1.4, 1.4, 1.5, 1.4, 1.3], size=9)
h2("9.4 Threat Protection")
bullets([
    ("Credential stuffing and abuse. ", "No route works without a credential; limits apply per consumer, group and IP, "
     "plus a global per-IP cap."),
    ("Passenger data. ", "Removed for every partner at the gateway; never sent to the LLM; prompts with passport-like "
     "numbers are blocked."),
    ("No direct exposure. ", "Services and Redis are ClusterIP; the only API entry point is the Kong LoadBalancer (Keycloak, Grafana and "
     "Prometheus are also published for the demo, Figure 3); only "
     "Kong can reach Gemini; the Server header is removed and security headers are added."),
    ("Tested, not assumed. ", "The Postman collection found that check-in returned a boarding pass for a wrong last "
     "name; the service now checks the name on every call, with a unit test and a smoke check."),
])
h2("9.5 Secrets & Credential Management")
bullets([
    "`KONNECT_TOKEN` and `GEMINI_API_KEY` live in GitHub Actions secrets and user environment variables on the laptop — never in Git.",
    "The Gemini key is written by Terraform into the Konnect Config Store and referenced by the AI plugins.",
    "Keycloak client secrets are generated by Terraform and kept in Kubernetes secrets; onboarding writes partner "
    "secrets to a file on the runner, never to a log.",
    "Partner CA and partner private keys stay in `C:\\skylink-poc-state\\mtls`; only the public CA certificate is committed.",
    "Incident during the build: the Gemini key appeared in Kong logs (Section 8.7) and a token was exposed in a working "
    "session. Both are to be rotated before the demo (Appendix A, question 10).",
])
h2("9.6 Container Image Security (Golden Image)")
para("Every service runs from one golden image definition (`services/Dockerfile`), built, scanned, published, signed "
     "and attested by one workflow (`.github/workflows/images.yml`) on GitHub-hosted runners. The deploy job verifies "
     "each image again before Terraform runs, and Kyverno in the cluster rejects any image that did not come out of "
     "this pipeline. Kubernetes runs each image by digest, so the bytes that run are exactly the bytes that were scanned "
     "and signed.")
picture("golden-image.png", TEXT_WIDTH_IN, "Figure 6. Golden image supply chain, and where a tampered or vulnerable image is stopped.")
h3("Image Creation")
bullets([
    ("Pinned base. ", "`python:3.12-slim` (Debian 13) pinned by its multi-arch digest, not by tag, so every build starts "
     "from the same bytes. Dependabot (`.github/dependabot.yml`) proposes a new digest as a pull request when the base "
     "is patched, and the same for the GitHub Actions used by the pipeline."),
    ("Locked dependencies. ", "`services/requirements.lock` lists every Python package with its version and SHA-256 "
     "hashes (generated with pip-compile inside the base image); the build installs with `--require-hashes` and "
     "binary wheels only, so a changed or substituted package fails the build."),
    ("Patched and minimal. ", "Debian security updates are applied at build time. Two stages: pip stays in the build "
     "stage; the runtime image has no pip, setuptools or wheel, runs as UID 10001 with no shell login, and has a "
     "health check."),
    ("Traceable. ", "OCI labels record the source repository, the Git commit (revision) and the commit time; the tag "
     "is the first 8 characters of the commit."),
])
h3("Scanning, Publishing, Signing and Attestation")
table(["Stage", "What happens (images.yml, per image)", "Fails when"], [
    ["Scan", "Trivy 0.77 scans OS and Python packages of the built image; the report is in the run summary",
     "Any HIGH or CRITICAL vulnerability that has a fix: the image is never published"],
    ["Publish", "Pushed to GitHub Container Registry: `ghcr.io/<owner>/skylink-<service>:<commit8>`; the registry "
     "returns the digest (`sha256:…`)", "Push rejected"],
    ["Sign", "`cosign sign` keyless: GitHub's OIDC token gets a short-lived Sigstore (Fulcio) certificate naming the "
     "repository and `images.yml`; the signature is recorded in the public Rekor transparency log. No keys exist to "
     "store, rotate or leak", "Signing fails"],
    ["SBOM", "SPDX SBOM (Syft) attached to the digest as a signed GitHub attestation", "—"],
    ["Provenance", "SLSA build provenance (`actions/attest-build-provenance`): which workflow, commit and runner built "
     "the digest; stored with the image", "—"],
    ["Reuse", "A commit that already has a signed image is not rebuilt: a rollback redeploys the same digest", "—"],
], [1.0, 4.0, 2.0], size=9)
h3("Verification and Enforcement")
table(["Where", "Check", "Result if it fails"], [
    ["Deploy job (`scripts/verify_images.py`)", "Reference is `ghcr.io/<owner>/skylink-*:<tag>@sha256:<digest>`; cosign "
     "verifies the signature, the signer identity (`images.yml` of this repository) and the GitHub OIDC issuer; "
     "`gh attestation verify` checks the provenance; then `docker pull` by digest", "The deploy stops before Terraform; "
     "nothing in the cluster changes"],
    ["Terraform (`terraform/platform`)", "Deployments get the verified `image:tag@sha256:digest`; a variable "
     "validation refuses any reference without a digest", "Plan fails"],
    ["Kyverno admission (`terraform/platform/kyverno.tf`)", "ValidatingPolicy: every container in namespace airline "
     "comes from `ghcr.io/<owner>/skylink-` and is pinned by digest. ImageValidatingPolicy: the digest has a valid "
     "keyless signature from `images.yml` (certificate and Rekor checked)", "The pod or Deployment is denied, also for "
     "`kubectl` users"],
], [1.8, 3.6, 1.6], size=9)
para("Why this proves the image was not tampered with: a digest is the SHA-256 of the image manifest, which lists "
     "the SHA-256 of every layer. Changing one byte, re-pushing the tag or rebuilding gives a different digest, and "
     "that digest has no signature from this pipeline, so the deploy gate and the admission policy both reject it.")
bullets([
    "Local development can still use images built on the laptop (`scripts/build-images.ps1`): Terraform then needs "
    "`-var=image_policy_mode=Warn`, which allows them with a warning. The pipeline always runs with `Deny`.",
    "Rollback to a commit from before the golden-image pipeline builds that commit's images through the same pipeline; "
    "if they fail the scan, the rollback stops (an unpatched image is not redeployed).",
    "Production: the same pipeline publishing to the corporate registry (or GHCR with an organisation policy), "
    "registry immutability and retention rules, and Kyverno with high availability (3 replicas).",
])
h2("9.7 Repository and Pipeline Security")
bullets([
    "The repository is public; workflows from outside contributors need the owner's approval before they run, so no one "
    "else can run code on the self-hosted runner.",
    "The self-hosted runner serves only pushes to main and manually started workflows; pull requests run CI on "
    "GitHub-hosted runners.",
    "Deployments, rollbacks, onboarding (environment `poc`) and maintenance windows (environment `api-ops`) need "
    "a required reviewer.",
])
h2("9.8 Data Residency and Privacy")
bullets([
    "All data in the POC is invented. Konnect runs in the US region; Gemini is called from the cluster over HTTPS.",
    "No passenger identifiers reach the LLM; AI logs contain token counts and model names only.",
    "Production with EU passengers would need an EU Konnect region and an LLM endpoint with EU data residency (Appendix A).",
])

# ---------------------------------------------------------------------
h1("10. Operations and Governance")
h2("10.1 Operating Model")
table(["Aspect", "POC", "Target"], [
    ["Platform ownership", "One platform engineer", "Platform team owns Kong, pipeline and plugin standards"],
    ["API ownership", "Services and specs in one repository", "API teams own specs; the platform reviews plugins"],
    ["Configuration method", "Terraform + decK from GitHub Actions", "Same, per environment (dev → staging → prod)"],
    ["Change approval", "Required reviewer on every deployment", "Separate reviewer (separation of duties) for production"],
    ["Maintenance windows", "API Ops workflow per API", "Same, linked to the change calendar"],
    ["Plugin governance", "Plugins defined centrally in kong/*.yaml", "Allow-list and architecture review for new plugins"],
], [1.5, 2.4, 3.1], size=9)

h2("10.2 CI/CD Pipeline")
picture("cicd.png", TEXT_WIDTH_IN, "Figure 7. Pipeline from commit to running gateway.")
table(["Stage", "Runs on", "Steps"], [
    ["CI (every pull request and every deploy)", "GitHub-hosted runner", "pytest; OpenAPI drift check; spec lint; openapi2kong, patches, plugins, consumers, AI route; terraform fmt and validate (three stacks); deck gateway diff against Konnect"],
    ["Golden images", "GitHub-hosted runner", "Build, Trivy gate, push to GHCR, cosign keyless signature, SBOM and SLSA provenance (Section 9.6)"],
    ["Approval", "GitHub (environment poc)", "The deploy job waits until a required reviewer approves it"],
    ["CD (push to main, after approval)", "Self-hosted runner", "change-freeze check; verify image signatures and provenance, pull by digest; terraform apply konnect and platform (with Kyverno); deck gateway sync; terraform apply portal"],
    ["Verify", "Self-hosted runner", "Smoke test through Kong (26 checks), then a release record in the run summary"],
    ["Rollback (manual)", "Self-hosted runner", "Picks an earlier good version, waits for approval, runs the same deploy steps (10.4)"],
    ["Onboard partner (manual)", "Self-hosted runner", "After approval: creates or removes a partner's Keycloak client and Kong consumer"],
    ["API Ops (manual)", "Self-hosted runner", "After approval in environment api-ops: puts one API into maintenance or back (10.5)"],
], [1.7, 1.4, 3.9], size=9)
para("A self-hosted runner is needed because GitHub-hosted runners cannot reach a cluster on a laptop; Konnect is "
     "reachable from both. The deploy steps live in one reusable workflow (`deploy.yml`) called by CD and Rollback, so "
     "both run exactly the same steps, one at a time (concurrency group `deploy-poc`).")

h3("How a Deploy Reaches the Local Kubernetes Cluster")
picture("deploy.png", TEXT_WIDTH_IN, "Figure 8. One deploy run: images, three Terraform stacks and decK.")
para("Everything is created from code; nothing is clicked in Konnect or typed into kubectl. One run of "
     "`deploy.yml` on the self-hosted runner does the following, in order:")
table(["#", "Step", "Tool and target", "What it creates or changes"], [
    ["1", "Verify images", "`scripts/verify_images.py` → GHCR, local Docker engine",
     "The four golden images built by `images.yml` for this commit: cosign signature, signer identity and SLSA "
     "provenance are verified, then each is pulled by digest into the Docker engine that Docker Desktop Kubernetes "
     "uses. Any failure stops the run here."],
    ["2", "terraform/konnect", "Terraform, `konnect` provider → Konnect",
     "Control plane `airline-poc` (hybrid); a data plane certificate (pinned in Konnect, written to the state "
     "folder); Config Store, vault `skylink-vault` and the Gemini key from the `GEMINI_API_KEY` secret."],
    ["3", "terraform/platform", "Terraform, `kubernetes` + `helm` providers → context `docker-desktop`",
     "Reads the Konnect stack's state for the cluster and telemetry endpoints and the certificate. Creates the "
     "namespaces; Kong data plane × 2 (Helm, `role=data_plane`, no database); Redis Stack; Keycloak with the realm "
     "and random client secrets; the five airline services on the verified images (`image:tag@sha256:digest`); "
     "Kyverno and the golden-image policies; Kong's proxy as the LoadBalancer; Prometheus, Loki, Alloy, Grafana and metrics-server (Helm)."],
    ["4", "decK", "`build_kong_config.py`, `deck gateway sync` → Konnect",
     "OpenAPI specs → openapi2kong → patches, plugins, consumers and the AI route → `build/kong.yaml`, synced to the "
     "control plane (only entities tagged `skylink-poc`)."],
    ["5", "terraform/portal", "Terraform, `konnect` provider → Konnect",
     "Dev Portal, APIs published from the same specs, application auth strategy and the Service Catalog."],
    ["6", "Verify", "kubectl, `smoke_test.py` → through Kong",
     "Waits for every rollout, runs the 26-check smoke test and writes the release record."],
], [0.3, 1.2, 1.9, 3.6], size=8.5)
bullets([
    "The Kong data planes are never configured directly. They open an outbound mTLS connection to Konnect with the "
    "certificate from step 2 and pull the configuration that step 4 synced, so new routes and plugins reach both pods "
    "within seconds without a restart.",
    "Terraform state uses the local backend in `C:\\skylink-poc-state`, outside the repository, together with the "
    "data plane certificate. Each stack has its own state file; platform and portal read the Konnect stack's outputs "
    "through `terraform_remote_state`.",
    "Every service gets the new image digest, which changes its Deployment spec, so Kubernetes performs a rolling "
    "update of each service; Terraform leaves every other resource that did not change alone. The digest also makes "
    "rollback exact: an earlier commit's signed images are redeployed unchanged.",
    "Production keeps the same stacks and swaps what is underneath: the corporate registry for the golden images, "
    "a managed Kubernetes context, and a remote Terraform backend with locking.",
])

h2("10.3 Deployment Approval")
table(["Environment", "Used by", "Approver", "What waits"], [
    ["poc", "CD, Rollback, Onboard partner", "Required reviewer (platform owner)", "Images, Terraform, decK, portal, smoke test"],
    ["api-ops", "API Ops", "Required reviewer (platform owner)", "Putting an API into maintenance or back"],
], [1.0, 2.0, 2.0, 2.0], size=9)
numbered([
    "A push to main runs CI on a GitHub-hosted runner.",
    "If CI passes, the deploy job shows Waiting for review. The reviewer checks the commit and CI result, then "
    "Review deployments → Approve and deploy (or Reject).",
    "After approval the self-hosted runner deploys; a newer deployment waits for the running one.",
    "The run summary keeps a release record (version deployed, version before, result); GitHub's environment history "
    "shows who approved each deployment and when.",
])
para("In production the reviewer would be a different person from the author, and production would follow a staging "
     "deployment. The POC has one person and one cluster, so self-approval is allowed.")

h2("10.4 Rollback")
para("Rollback redeploys an earlier good version: one that CD deployed and that passed the smoke test. Code, Kong "
     "configuration and Dev Portal come from the same commit, so they go back together.")
numbered([
    "Decide: the smoke test fails (the release record then says to roll back), Grafana shows errors after a deploy, or "
    "the business asks for it.",
    "Request: Actions → Rollback → Run workflow. Leave the version empty for the version before the one running now, "
    "or enter a commit SHA from the list; a reason is required.",
    "Plan: the plan job reads the running version from Kubernetes and the good versions from GitHub's successful CD "
    "runs, refuses anything else, and shows from, to and the last ten good versions.",
    "Approval: the deploy job waits in environment poc until the reviewer approves.",
    "Deploy: the same steps as CD on the chosen commit, ending with the smoke test and a release record.",
])
table(["Situation", "What to do"], [
    ["New version fails the smoke test", "Rollback with the version empty"],
    ["Problem found later", "Rollback to a known good SHA from the plan table"],
    ["Fix is ready", "Push the fix: CD deploys it after approval (roll forward)"],
    ["One API broken, the rest fine", "API Ops maintenance-on for that API while the fix is prepared"],
], [2.6, 4.4], size=9)
para("Rollback skips the change freeze on purpose: it is the emergency fix. It redeploys that commit's golden images "
     "by digest (reused from GHCR, verified again), applies the old Terraform on top of the "
     "current state, and does not roll back data in Redis or Keycloak.")

h2("10.5 API Ops: Planned Maintenance of One API")
numbered([
    "Request: Actions → API Ops → Run workflow: the API (bookings, flight-search, check-in or loyalty), the action "
    "(maintenance-on, maintenance-off or status), the message for callers and the expected end.",
    "Approval: the run waits in environment api-ops until a required reviewer approves it.",
    "Change: `scripts/api_ops.py` adds `request-termination` (HTTP 503 with a JSON body: message, until, since, by) to "
    "that API's service through the Konnect Admin API, or removes it; both data planes apply it within seconds.",
    "Verification: the workflow calls the API through the gateway and fails unless it sees 503 (on) or no 503 (off).",
    "Audit: the run summary records who requested and approved it, when, the message and the state of every API.",
])
para("The maintenance plugin is tagged `api-ops`, not `skylink-poc`, so the pipeline's decK sync never removes it. CD "
     "starts with a change-freeze check and refuses to deploy while any API is in maintenance. Verified: bookings in "
     "maintenance returned 503 with the message while flight search returned 200; after maintenance-off bookings "
     "returned 200 and the freeze was lifted.")

h2("10.6 Testing Strategy")
table(["Level", "Tool", "What it proves"], [
    ["Unit", "pytest (`tests/`)", "Service logic, assistant fallbacks (greetings, off-topic, blocked prompts), name checks"],
    ["Contract", "OpenAPI export + git diff; `deck file lint`", "Specs match the code and follow the ruleset"],
    ["Infrastructure", "terraform fmt / validate; deck gateway diff", "Code is valid; what a deploy would change"],
    ["End to end", "`scripts/smoke_test.py` (26 checks)", "Auth, scopes, limits, cache, transformers, canary, mocking, PII, mTLS, portal key, AI Gateway"],
    ["Manual / demo", "Postman collection (8 folders), chat page, Grafana", "The demo script in Appendix B"],
], [1.2, 2.3, 3.5], size=9)

h2("10.7 Developer Portal, Partner Onboarding and Service Catalog")
bullets([
    "Portal SkyLink Air Developers (https://16fd05a2eb58.us.kongportals.com), built by Terraform with SkyLink branding.",
    "Public pages explain the APIs, tokens and onboarding; the API reference is private: developers sign up and are "
    "approved by the airline (auto-approval off).",
    "Published: Flight Search, Bookings, Check-in, Loyalty (mocked) and Flight Status for Partner Apps, with Try it from "
    "the same specs as the gateway. The AI route is internal and not published.",
])
h3("Contract Partner Onboarding")
numbered([
    "The partner signs up on the portal; an administrator approves the developer.",
    "The administrator runs Onboard partner (after approval). It creates a Keycloak client with flights, bookings and "
    "loyalty scopes and a Kong consumer in the travel-partners group (100 a minute, PII removed).",
    "Credentials are written to a file on the runner for secure hand-over, never to a log.",
    "Offboarding deletes the client and the consumer, so access stops at once.",
])
h3("Self-Service Application Registration")
numbered([
    "A signed-in developer creates an application in My Apps and requests access to Flight Status for Partner Apps.",
    "A SkyLink administrator approves the registration (auto-approval off).",
    "The developer generates an API key, shown once, and calls `GET /portal/flights/…` with the `apikey` header.",
    "Revoking the registration or deleting the key stops access within seconds.",
])
para("Terraform creates a key-auth application auth strategy and publishes the API with it. The API has its own Kong "
     "service (`kong/portal-apps.yaml`), so Konnect adds `konnect-application-auth` to that service only; the four "
     "contract APIs keep Keycloak OIDC and the portal's default strategy stays unset.")
h3("Service Catalog")
para("Six services are registered by Terraform with owner team, tier and description: Flight Search, Bookings, "
     "Check-in, Loyalty, Disruption Assistant and AI Gateway.")

h2("10.8 Resilience and Recovery")
bullets([
    "Control plane outage: data planes keep serving with the last configuration; no changes until Konnect returns.",
    "Data plane pod loss: the other pod serves; Kubernetes replaces the pod; PDB protects voluntary disruptions.",
    "Cluster loss: everything is code; the pipeline rebuilds Konnect objects, the cluster workloads and the portal. "
    "Terraform state in `C:\\skylink-poc-state` is the one thing to back up.",
    "Konnect trial expiry (about 13 December 2026): a new organisation can be rebuilt by the pipeline in minutes.",
])
h2("10.9 Model Lifecycle")
para("Models are gateway configuration: adding, replacing or retiring one is a change to `kong/ai.yaml`, approved and "
     "deployed like any other. The forced move from Gemini 2.5 to 3.5 during the build needed no application change. "
     "A formal model approval and deprecation process is an open question (Appendix A).")

# ---------------------------------------------------------------------
h1("11. Implementation Roadmap")
h2("11.1 Phase 0: Proof of Concept (complete, December 2026)")
label("Infrastructure")
bullets(["Konnect control plane, vault and DP certificate (Terraform) — done",
         "Kong DP × 2 (the single entry point), Redis, Keycloak, services and monitoring on Kubernetes (Terraform, Helm) — done"])
label("Gateway & APIs")
bullets(["Routes from OpenAPI; OIDC with scopes; limits; cache; canary; transformers; mocking — done",
         "mTLS partner route; portal app registration with key auth — done"])
label("AI Gateway")
bullets(["Vault key, prompt guard, decorator, semantic cache, token budget, failover, logging — done"])
label("Delivery & operations")
bullets(["CI/CD from OpenAPI; approval; rollback; API Ops with change freeze; smoke test — done",
         "Golden images: Trivy gate, GHCR, cosign keyless signature, SBOM, SLSA provenance, Kyverno admission — done",
         "Dev Portal, onboarding workflow, Service Catalog, Grafana dashboards and alerts — done"])
label("Exit criteria")
bullets(["Demo script (Appendix B) runs end to end; smoke test 26/26 (LLM checks may skip on the Gemini free-tier quota)",
         "Exposed credentials rotated; Blueprint reviewed"])
h2("11.2 Phase 1: Production Foundation")
bullets(["Managed Kubernetes in three AZs; Kong DPs ≥ 3 per region; cloud load balancer; managed Redis",
         "Corporate IdP; partner PKI with OCSP; Terraform remote state; staging environment",
         "Golden images published to the corporate registry; Kyverno with 3 replicas",
         "Paid LLM tier, second provider as failover, AI Sanitizer"])
h2("11.3 Phase 2: Scale and Partner Growth")
bullets(["Partner self-service at scale: more portal APIs, application auth for more products, usage reports per partner",
         "Rate limits tuned from real traffic; canary driven by metrics; second region"])
h2("11.4 Phase 3: Agentic AI and North Star")
bullets(["Airline APIs exposed as governed MCP tools (Section 12)",
         "GitOps with Konnect and Argo CD; multi-region active-active data planes"])

# ---------------------------------------------------------------------
h1("12. MCP, Agentic AI & Future Architecture")
h2("12.1 Why This Matters Now")
para("The Disruption Assistant is the first AI workload; the next step is agents that act — rebook a passenger, issue "
     "a voucher — rather than only advise. Agent traffic is bursty and recursive, and spends tokens and actions "
     "instead of requests, so it needs the same front door as people and partners.")
h2("12.2 Current State")
bullets([
    "The assistant fetches facts itself and gives the LLM no tools: the LLM cannot call APIs, so it cannot act.",
    "Agent identity today is one Keycloak client (`assistant-service`) with the `ai` scope and a token budget.",
])
h2("12.3 Recommendations (Not Yet Committed)")
bullets([
    "Expose airline operations (flight status, rebooking options, rebook) as MCP tools through Kong's AI MCP capabilities, "
    "reusing the existing services and OpenAPI specs.",
    "Give each agent its own Keycloak client and per-tool scopes (for example `bookings:rebook`), with a human "
    "approval step for actions that cost money.",
    "Keep token budgets per agent, prompt guard and logging on every agent call; add per-tool rate limits.",
    "Pilot with the Disruption Assistant once the production foundation (Phase 1) is live.",
])

# ---------------------------------------------------------------------
h1("Appendix A: Open Questions Register")
table(["#", "Question", "Owner", "Status", "Impact"], [
    ["1", "Production identity provider: corporate IdP or clustered Keycloak?", "SkyLink security", "Open", "Token issuer and onboarding flow"],
    ["2", "Paid LLM tier and second provider for failover", "SkyLink AI lead", "Open", "Demo reliability; production availability"],
    ["3", "AI Sanitizer (PII service) sizing and rollout", "Platform team", "Designed, not deployed", "Defence in depth for PII in prompts"],
    ["4", "Production registry for the golden images (GHCR organisation or corporate registry)", "Platform + security", "POC: GHCR, cosign keyless, GitHub attestations (9.6)", "Golden image pipeline"],
    ["5", "Konnect plan after the trial (ends about 13 Dec 2026)", "SkyLink sponsor", "Open", "POC environment availability"],
    ["6", "Data residency for EU passengers (Konnect region, LLM endpoint)", "Legal / security", "Open", "Region design"],
    ["7", "Partner PKI and revocation (OCSP, certificate lifetime)", "Security", "Open", "mTLS in production"],
    ["8", "Rate-limit values validated against real traffic", "API owners", "Open", "Fairness vs. partner experience"],
    ["9", "Canary promotion criteria (error rate, latency)", "Bookings team", "Open", "Automated progressive delivery"],
    ["10", "Rotate the exposed Gemini key and Konnect token", "Platform engineer", "Action before demo", "Account security"],
    ["11", "RPO / RTO targets for the gateway", "SkyLink operations", "Open", "Region and Redis design"],
    ["12", "Model approval and deprecation process", "SkyLink AI governance", "Open", "Model lifecycle"],
], [0.35, 2.85, 1.3, 1.2, 1.3], size=8.5)

h1("Appendix B: Demo Script")
table(["#", "Show", "Expected result"], [
    ["1", "Konnect: airline-poc control plane", "Two data plane nodes connected; services and routes created by the pipeline"],
    ["2", "Call /flights/search with no token", "401: no route works without a valid token"],
    ["3", "Get a JWT and call again (Postman folder 2)", "200; X-Cache-Status Miss then Hit; no base fare; currency USD"],
    ["4", "Loop requests as travel-partner", "429 after 100 requests a minute; mobile-app is unaffected"],
    ["5", "GET /bookings/ABC123 twenty times", "About 2 responses carry X-Service-Version: v2 (canary)"],
    ["6", "GET /bookings as travel-partner", "No passport_number or phone"],
    ["7", "GET /loyalty/SL-1000234", "Mocked response with no backend"],
    ["8", "Chat page: ABC123 'My flight is delayed, what are my options?'", "Gemini answer listing SL206; source llm; cache Miss"],
    ["9", "Chat page: prompt-injection button", "Blocked by AI Prompt Guard; assistant falls back to facts"],
    ["10", "Same question twice, then for XYZ789", "Second answer is a cache Hit; XYZ789 gets its own answer"],
    ["11", "Grafana SkyLink dashboard", "Traffic by API and consumer, 429s, AI tokens, cache hit ratio, logs"],
    ["12", "Dev Portal: sign up, approve, Try it with a token", "Private reference after approval; live call through Kong"],
    ["13", "Onboard partner workflow", "New partner gets a token, partner limits and PII removal"],
    ["13a", "Portal app: register, approve, generate key, call /portal/flights/search", "401 without the key, 200 with it"],
    ["13b", "Postman folder 8: partner mTLS", "200 with the certificate; 401 without it"],
    ["13c", "API Ops: bookings maintenance-on, then off", "Bookings 503 with the message, flight search 200; deploy refused during maintenance"],
    ["14", "Delete one Kong pod", "Requests keep succeeding; Kubernetes recreates the pod"],
    ["15", "Change an API, pull request, merge, approve", "CI shows the decK diff; CD deploys; smoke test passes"],
    ["15a", "Rollback with the version empty; approve", "Plan shows from/to; previous version deployed and tested"],
], [0.45, 3.0, 3.55], size=8.5)

h1("Appendix C: Risks and Mitigations")
table(["#", "Risk", "Impact", "Mitigation"], [
    ["R1", "Konnect trial ends (about 13 Dec 2026)", "Control plane deactivated", "Demo before then; everything is code, rebuildable in minutes"],
    ["R2", "Laptop memory (7.7 GB) — occurred", "Docker VM paged out; pods restarted", "Memory limits, Kong 768 Mi, 2 replicas; close other apps"],
    ["R3", "Gemini free tier (20 requests a day) — occurred", "429 from Gemini during demo", "Token limits, semantic cache, fact-based fallback; smoke test skips LLM checks; fresh key or paid tier"],
    ["R4", "Runner offline after the laptop sleeps — occurred", "Deployments queue", "Restart the runner; keep the laptop awake for the demo"],
    ["R5", "A secret leaks into Git, logs or chat — occurred", "Account misuse", "Secrets only in env vars, GitHub secrets and the vault; log redaction; rotate if exposed"],
    ["R6", "Public repository", "Others try to run code on the runner", "Fork PR workflows need approval; runner only for main and manual runs"],
], [0.4, 2.0, 1.8, 2.8], size=9)

h1("Appendix D: Environment and Repository")
table(["Item", "Value"], [
    ["Konnect", "US region (us.api.konghq.com); control plane airline-poc (hybrid, pinned certificates)"],
    ["Kubernetes", "Docker Desktop, kubeadm, v1.36.1, single node; Docker limited to 6 GB"],
    ["Kong Gateway", "3.13 Enterprise data plane, Helm chart kong/kong"],
    ["Tools", "Terraform 1.17, Helm 4.3, decK 1.65, kubectl, GitHub CLI, Python 3.12"],
    ["LLM", "gemini-3.5-flash-lite (fallback 3.5-flash), gemini-embedding-001 — only through Kong"],
    ["Repository", "github.com/sravanthi708/airline-and-travel-platform (public)"],
    ["URLs", "Gateway http://localhost · mTLS https://localhost/partner · Keycloak http://localhost:8180 · Grafana http://localhost:3000 · Prometheus http://localhost:9090 · Dev Portal https://16fd05a2eb58.us.kongportals.com"],
], [1.4, 5.6], size=9)
code([
    "airline-kong-poc/",
    "├── services/            Python services (flight_search, bookings, checkin, assistant, shared) + golden Dockerfile, requirements.lock",
    "├── openapi/             OpenAPI specs (generated + loyalty.yaml)",
    "├── .github/workflows/   CI, CD, images (golden images), deploy, rollback, API Ops, onboarding",
    "├── kong/                decK files: plugins, global edge plugins, consumers, AI route, partner mTLS, portal apps, MCP, patches",
    "├── terraform/konnect/   control plane, data plane certificate, Config Store vault",
    "├── terraform/platform/  Kong data plane (entry point), Redis, Keycloak, services, monitoring, Kyverno",
    "├── terraform/portal/    Dev Portal, pages, API publications, app auth, Service Catalog",
    "├── scripts/             build_kong_config, verify_images, smoke_test, api_ops, rollback_target, onboard_partner, mtls_certs",
    "├── tests/               pytest",
    "├── docs/                this Blueprint and its generator (docs/build)",
    "└── .github/workflows/   ci, cd, deploy, rollback, api-ops, onboard-partner",
])


# =====================================================================
# 4. Table of contents (plain list, as in the template)
# =====================================================================
anchor = toc_heading
for text in headings:
    entry = re.sub(r"^(\d+)\.\s+", r"\1.  ", text)
    p = doc.add_paragraph()
    _set_spacing(p, after=120, line=288)
    r = p.add_run(entry)
    r.font.name = "Funnel Display"
    r.font.size = Pt(11)
    anchor.addnext(p._p)
    anchor = p._p

doc.save(OUT)
print("wrote", OUT)

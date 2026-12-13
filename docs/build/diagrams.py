"""Draws the blueprint diagrams as PNG files in docs/diagrams/."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).resolve().parents[1] / "diagrams"
OUT.mkdir(exist_ok=True)

INK = "#1b2430"
MUTED = "#5b6675"
KONG = "#0a6e5c"      # Kong / gateway
CLOUD = "#2f5fb3"     # SaaS services
APP = "#7a4fb5"       # airline workloads
OBS = "#b5651d"       # observability
EXT = "#8a8f98"       # external


def canvas(w, h, xmax, ymax):
    fig, ax = plt.subplots(figsize=(w, h), dpi=200)
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, ymax)
    ax.axis("off")
    return fig, ax


def zone(ax, x, y, w, h, title, color, dashed=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2",
                                fc=color + "10", ec=color, lw=1.4, ls="--" if dashed else "-"))
    if title:
        ax.text(x + 1, y + h - 1.2, title, color=color, fontsize=9.5, fontweight="bold", va="top")


def box(ax, x, y, w, h, title, sub="", color=INK, fill="white", size=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.8",
                                fc=fill, ec=color, lw=1.2))
    if sub:
        ax.text(x + w / 2, y + h * 0.62, title, ha="center", va="center", fontsize=size, color=INK, fontweight="bold")
        ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center", fontsize=size - 1.8, color=MUTED)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=size, color=INK, fontweight="bold")


def arrow(ax, a, b, label="", color=MUTED, both=False, rad=0.0, label_pos=0.5, dy=0.9):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="<|-|>" if both else "-|>", mutation_scale=10,
                                 color=color, lw=1.1, connectionstyle=f"arc3,rad={rad}"))
    if label:
        lx = a[0] + (b[0] - a[0]) * label_pos
        ly = a[1] + (b[1] - a[1]) * label_pos + dy
        ax.text(lx, ly, label, fontsize=6.6, color=color, ha="center", va="center",
                bbox=dict(fc="white", ec="none", pad=0.6))


def path(ax, pts, label="", color=MUTED, both=False, label_at=None):
    """Right-angled connector through the given points; arrowhead on the last segment."""
    xs, ys = zip(*pts)
    ax.plot(xs[:-1], ys[:-1], color=color, lw=1.1, solid_capstyle="round")
    arrow(ax, pts[-2], pts[-1], color=color)
    if both:
        arrow(ax, pts[1], pts[0], color=color)
    if label and label_at:
        ax.text(*label_at, label, fontsize=6.6, color=color, ha="center", va="center",
                bbox=dict(fc="white", ec="none", pad=0.6))


def architecture():
    fig, ax = canvas(13, 8.53, 100, 66)

    # Consumers
    zone(ax, 0.5, 14, 15, 36, "Consumers", EXT)
    box(ax, 2, 40, 12, 6, "Mobile app", "Keycloak client")
    box(ax, 2, 31, 12, 6, "Travel partner", "JWT or mTLS certificate")
    box(ax, 2, 22, 12, 6, "Ops / customer", "Assistant chat page")
    ax.text(8, 16.5, "Mock clients:\ncurl, Insomnia, browser", fontsize=6.8, color=MUTED, ha="center")

    # Konnect SaaS
    zone(ax, 19, 53, 62, 12, "Kong Konnect (SaaS, US region)", CLOUD)
    for i, (t, s) in enumerate([("Control plane", "airline-poc"), ("Config Store", "vault: Gemini key"),
                                ("Dev Portal", "partner onboarding"), ("Service Catalog", "6 services"),
                                ("Analytics", "API + AI usage")]):
        box(ax, 20.5 + i * 12, 54.5, 11, 6.5, t, s, color=CLOUD)

    # Kubernetes (title at the bottom so arrows to Konnect do not cross it)
    zone(ax, 19, 1, 62, 49, "", INK, dashed=True)
    ax.text(20, 1.9, "Docker Desktop Kubernetes (kubeadm, single node)", color=INK, fontsize=9.5,
            fontweight="bold", va="center")
    zone(ax, 20.5, 20, 26.5, 27, "namespace: kong (entry)", KONG)
    box(ax, 24, 35, 19.5, 7.5, "Kong DP #1", "API + AI Gateway + MCP\nglobal: per-IP cap, body ≤ 1 MB", color=KONG, fill="#e9f5f2", size=7.8)
    box(ax, 24, 25.5, 19.5, 7.5, "Kong DP #2", "same config\n(HA replica)", color=KONG, fill="#e9f5f2", size=7.8)
    ax.text(33.75, 34, "LoadBalancer :80 / :443 · PDB · HPA", fontsize=5.8, color=MUTED, ha="center", va="center")

    zone(ax, 21, 4, 26, 14, "namespaces: kong (state), keycloak", KONG)
    box(ax, 22.5, 5.5, 11.5, 7.5, "Redis Stack", "rate limits · proxy cache\nsemantic cache", color=KONG, size=7.6)
    box(ax, 35, 5.5, 10.5, 7.5, "Keycloak", "realm skylink\nissues JWTs", color=KONG, size=7.6)

    zone(ax, 52, 20, 27, 27, "namespace: airline (Python FastAPI)", APP)
    services = [("flight-search", "search · status · disruptions"), ("bookings-v1", "90% canary weight"),
                ("bookings-v2", "10% canary weight"), ("checkin", "boarding passes"),
                ("assistant", "AI disruption assistant")]
    for i, (t, s) in enumerate(services):
        box(ax, 54, 39.6 - i * 4.4, 23, 3.8, t, s, color=APP, size=7.8)

    zone(ax, 52, 4, 27, 14, "namespace: monitoring", OBS)
    box(ax, 53.5, 5.5, 7.5, 7.5, "Prometheus", "metrics", color=OBS, size=7.5)
    box(ax, 62, 5.5, 7.5, 7.5, "Grafana", "dashboards", color=OBS, size=7.5)
    box(ax, 70.5, 5.5, 7.5, 7.5, "Loki + Alloy", "logs", color=OBS, size=7.5)

    # External
    zone(ax, 84, 1, 15.5, 64, "External", EXT)
    box(ax, 85.5, 49, 12.5, 9, "Google Gemini", "LLM (free tier)", color=EXT, size=7.6)
    box(ax, 85.5, 30, 12.5, 9, "GitHub", "repo + Actions\n(hosted runner: CI)", color=EXT, size=7.6)
    box(ax, 85.5, 14, 12.5, 9, "Self-hosted\nrunner", "on the laptop\n(CD: terraform, decK)", color=EXT, size=7.6)

    # Flows
    arrow(ax, (14, 43), (24, 39), "HTTP + JWT", color=KONG)
    arrow(ax, (14, 34), (24, 36), color=KONG)
    arrow(ax, (14, 25), (24, 29), color=KONG)
    arrow(ax, (43.5, 33), (54, 33), "routes", color=APP)
    arrow(ax, (38.75, 42.5), (32.5, 54.5), "mTLS sync + telemetry", color=CLOUD, both=True, dy=0, label_pos=0.75)
    path(ax, [(43.5, 40), (49.5, 40), (49.5, 48.6), (82.5, 48.6), (82.5, 53.5), (85.5, 53.5)],
         "AI Proxy → Gemini (API key held by Kong)", color=KONG, label_at=(66, 48.6))
    arrow(ax, (33, 25.5), (33, 13), "state", color=KONG, both=True, dy=0, label_pos=0.45)
    arrow(ax, (40, 25.5), (40, 13), "JWKS", color=KONG, dy=0, label_pos=0.45)
    path(ax, [(8, 14), (8, 4.6), (40.25, 4.6), (40.25, 5.5)], "get JWT (client credentials)", color=EXT,
         label_at=(13, 4.6))
    path(ax, [(43.5, 27), (49, 27), (49, 18.9), (74.25, 18.9), (74.25, 13)],
         "metrics scrape · logs (Alloy)", color=OBS, both=True, label_at=(60, 18.9))
    path(ax, [(85.5, 36), (83.3, 36), (83.3, 60), (81, 60)],
         "decK\nsync", color=CLOUD, label_at=(83.3, 42))
    arrow(ax, (91.75, 30), (91.75, 23), color=EXT)
    arrow(ax, (85.5, 18.5), (79.2, 18.5), "terraform", color=EXT, dy=1.2)

    fig.savefig(OUT / "architecture.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def architecture_detailed():
    """Everything the repository builds, with the route and plugin chain from kong/*.yaml."""
    fig, ax = canvas(16.5, 11, 150, 100)
    F = 6.2   # small text

    # ---------------- Konnect ----------------
    zone(ax, 22, 85.5, 106.5, 14, "Kong Konnect (SaaS, US region) · built by terraform/konnect and terraform/portal", CLOUD)
    konnect = [
        ("Control plane", "airline-poc · hybrid\nDP certs pinned\n8 services · 16 routes"),
        ("Config Store", "vault skylink-vault\ngemini-api-key\n{vault://…}"),
        ("Dev Portal", "SkyLink Air Developers\nprivate · approval on\n5 APIs published"),
        ("App registration", "auth strategy key-auth\nheader apikey\n→ /portal service"),
        ("Service Catalog", "6 services\nowner · tier"),
        ("Analytics", "API + AI usage\nfrom both DPs"),
        ("Admin API", "decK sync · API Ops\n(request-termination\ntag api-ops)"),
    ]
    for i, (t, s) in enumerate(konnect):
        box(ax, 23.5 + i * 15, 87, 14, 8.6, t, s, color=CLOUD, size=7)

    # ---------------- Consumers ----------------
    zone(ax, 0.5, 6, 20, 78, "Consumers", EXT)
    consumers = [
        ("Mobile app", "client mobile-app · JWT\nflights bookings checkin\nloyalty · 1,000/min"),
        ("Ops agent", "client ops-agent · JWT\nall APIs · 300/min"),
        ("Travel partner", "JWT · group travel-partners\n100/min · no passport/phone\nno check-in (403)"),
        ("Partner (mTLS)", "client certificate\nCN = travel-partner\nhttps://…/partner"),
        ("Portal app", "Dev Portal application\napikey header\n/portal · 60/min per IP"),
        ("Customer / agent", "chat page /assistant\n30/min per IP"),
    ]
    for i, (t, s) in enumerate(consumers):
        box(ax, 2, 71.5 - i * 11.6, 17, 9.4, t, s, color=INK, size=7)
    ax.text(10.5, 7.6, "Postman · curl · browser", fontsize=F, color=MUTED, ha="center")

    # ---------------- Kubernetes ----------------
    zone(ax, 22, 0.5, 106.5, 83, "", INK, dashed=True)
    ax.text(23, 1.6, "Docker Desktop Kubernetes (kubeadm, 1 node, Docker 6 GB) · built by terraform/platform (Helm + kubernetes provider)",
            color=INK, fontsize=8.5, fontweight="bold", va="center")

    # entry: Kong's own proxy Service (Kong is built on NGINX: no separate edge proxy)
    zone(ax, 23.5, 30, 12.5, 51.5, "entry", KONG)
    box(ax, 24.5, 62, 10.5, 15, "kong-proxy", "LoadBalancer\n:80 → 8000 HTTP\n:443 → 8443\nHTTPS + mTLS\n(TLS ends in Kong)", color=KONG, fill="#e9f5f2", size=7.2)
    ax.text(29.75, 46, "global plugins\n(every route):\nrate-limiting\n100 r/s per IP\nrequest-size-\nlimiting 1 MB\n\nno separate NGINX:\nKong is built on\nNGINX / OpenResty",
            fontsize=5.9, color=MUTED, ha="center", va="center", linespacing=1.35)

    # kong
    zone(ax, 37.5, 30, 56, 51.5, "ns: kong · Kong Gateway 3.13 Enterprise (Helm)", KONG)
    box(ax, 39, 74.4, 9.5, 3.6, "Kong DP #1", "", color=KONG, fill="#e9f5f2", size=6.6)
    box(ax, 39, 70.5, 9.5, 3.6, "Kong DP #2", "", color=KONG, fill="#e9f5f2", size=6.6)
    # Plugins in use: identical on both pods (configuration pushed by Konnect)
    px, pw = 49.5, 43.3
    ax.add_patch(FancyBboxPatch((px, 70.5), pw, 7.5, boxstyle="round,pad=0,rounding_size=0.6",
                                fc="white", ec=KONG, lw=1.1))
    ax.text(px + 0.6, 77.25, "22 Kong plugins in use — identical on both pods", fontsize=5.6,
            fontweight="bold", color=KONG, va="center")
    groups = [
        ("Security", ["openid-connect", "mtls-auth", "konnect-app-auth", "rate-limiting (IP)", "req.-size-limiting"]),
        ("Traffic", ["rate-limiting-adv.", "proxy-cache-adv.", "canary", "mocking", "request-termination"]),
        ("Transform", ["request-transformer", "response-transformer", "response-transf.-adv.", "cors"]),
        ("AI", ["ai-proxy-advanced", "ai-prompt-guard", "ai-prompt-decorator", "ai-semantic-cache", "ai-rate-limiting-adv."]),
        ("Monitoring", ["prometheus", "file-log", "correlation-id"]),
    ]
    colw = [8.0, 8.4, 9.7, 9.5, 6.8]          # fitted to the longest name in each column
    for i, (g, names) in enumerate(groups):
        x = px + 0.6 + sum(colw[:i])
        ax.text(x, 76.05, g, fontsize=5.3, fontweight="bold", color=INK, va="center")
        for j, n in enumerate(names):
            ax.text(x, 75.0 - j * 0.98, n, fontsize=4.9, color=INK, va="center")
    ax.text(65.75, 69.4, "LoadBalancer :80/:443 · 768 Mi · PDB · HPA · config from Konnect, no DB",
            fontsize=5.6, color=MUTED, ha="center", va="center")

    rows = [
        ("Global", "rate-limiting 100/s per IP · body ≤ 1 MB · correlation-id · cors\nprometheus · file-log (no tokens, key= masked) · resp.-transformer", "all routes"),
        ("/flights/search\n/flights/{n}/status\n/disruptions", "openid-connect (scope flights) → request-transformer →\nproxy-cache-advanced 60 s (Redis) → RTA (no base fare)", "flight-search"),
        ("/bookings\n/bookings/{pnr}[/rebook]", "openid-connect (scope bookings) → canary 10 % to v2\ntravel-partners: RTA drops passport + phone", "bookings v1 / v2"),
        ("/checkin\n/checkin/{pnr}", "openid-connect (scope checkin) → request-transformer\n(add X-Channel, drop X-Internal-Debug)", "checkin"),
        ("/loyalty/{id}\n/loyalty/{id}/transactions", "openid-connect (scope loyalty) → mocking\n(examples from loyalty.yaml)", "no upstream"),
        ("/assistant\n/assistant/chat", "rate-limiting-advanced 30/min per IP (public chat page)", "assistant"),
        ("/ai/disruption/chat", "openid-connect (scope ai) → ai-prompt-guard → ai-prompt-decorator →\nai-semantic-cache → ai-rate-limiting 20k tok/h → ai-proxy-advanced", "Gemini"),
        ("/partner/bookings/{pnr}\nhttps only", "mtls-auth (SkyLink Partner CA, CN → consumer)\n→ RTA drops passport + phone", "bookings-v1"),
        ("/portal/flights/…", "konnect-application-auth (apikey, Dev Portal) →\nrate-limiting-advanced 60/min per IP → RTA (no base fare)", "flight-search"),
        ("Consumers", "rate-limiting-advanced per consumer / group (Redis), per minute:\nmobile-app 1,000 · ops-agent 300 · travel-partners 100", "Redis"),
        ("API Ops", "request-termination 503 + JSON message on one service\n(added and removed by the API Ops workflow)", "maintenance"),
    ]
    top, rh = 66.3, 3.25
    cx = (39, 52.3, 84.6, 93.3)
    ax.add_patch(FancyBboxPatch((cx[0], top - 0.2), cx[3] - cx[0], 2.4, boxstyle="square,pad=0", fc="#ccff00", ec="none"))
    for x, h in zip(cx, ("Route (from OpenAPI)", "Plugin chain, in execution order", "Upstream")):
        ax.text(x + 0.5, top + 1.0, h, fontsize=6.0, fontweight="bold", color=INK, va="center")
    for i, (r, p, u) in enumerate(rows):
        y = top - 0.2 - (i + 1) * rh
        if i % 2 == 0:
            ax.add_patch(FancyBboxPatch((cx[0], y), cx[3] - cx[0], rh, boxstyle="square,pad=0", fc="#eef5f3", ec="none"))
        ax.text(cx[0] + 0.5, y + rh / 2, r, fontsize=5.4, color=INK, va="center", fontweight="bold", linespacing=1.15)
        ax.text(cx[1] + 0.5, y + rh / 2, p, fontsize=5.4, color=INK, va="center", linespacing=1.15)
        ax.text(cx[2] + 0.5, y + rh / 2, u, fontsize=5.4, color=KONG, va="center", fontweight="bold")

    # state + identity
    zone(ax, 23.5, 3.5, 34, 24.5, "ns: kong (state)", KONG)
    box(ax, 25, 6, 31, 17, "Redis Stack (1 pod)", "rate-limit counters (both DPs)\nproxy cache for flight search\nsemantic-cache vectors (3,072 dims)\nAI token counters · 128 / 256 Mi",
        color=KONG, size=7.2)
    zone(ax, 59.5, 3.5, 34, 24.5, "ns: keycloak", KONG)
    box(ax, 61, 6, 31, 17, "Keycloak (dev mode)", "realm skylink · :8180 · issuer fixed\nclients: mobile-app, ops-agent,\ntravel-partner, assistant-service\n+ onboarded partners · scopes per API",
        color=KONG, size=7.2)

    # airline
    zone(ax, 95.5, 30, 32, 51.5, "ns: airline · Python FastAPI :8000", APP)
    svcs = [("flight-search", "search · status · disruptions"), ("bookings-v1", "canary 90 %"),
            ("bookings-v2", "canary 10 % · ancillaries"), ("checkin", "boarding passes · name check"),
            ("assistant", "chat page · facts → Kong AI route")]
    for i, (t, s) in enumerate(svcs):
        box(ax, 97, 70.6 - i * 8.2, 29, 6.8, t, s, color=APP, size=7.2)
    ax.text(111.5, 31.8, "image skylink/<svc>:<commit> · non-root · 64 / 128 Mi", fontsize=5.6, color=MUTED, ha="center")

    # monitoring
    zone(ax, 95.5, 3.5, 32, 24.5, "ns: monitoring", OBS)
    for i, (t, s) in enumerate([("Prometheus", "scrapes Kong\nalert rules"), ("Grafana :3000", "SkyLink + Kong\ndashboards"),
                                ("Loki", "log store"), ("Alloy", "ships logs: kong,\nairline, keycloak")]):
        box(ax, 97 + (i % 2) * 15, 15.5 - (i // 2) * 10.5, 14, 8.6, t, s, color=OBS, size=6.9)

    # ---------------- External ----------------
    zone(ax, 130, 0.5, 19.5, 99, "External", EXT)
    box(ax, 131.5, 82, 16.5, 11, "Google Gemini", "gemini-3.5-flash-lite\n→ 3.5-flash (failover)\ngemini-embedding-001", color=EXT, size=7)
    box(ax, 131.5, 49, 16.5, 25, "GitHub (public repo)", "workflows:\nCI · CD · Deploy\nRollback · API Ops\nOnboard partner\n\nenvironments poc, api-ops\n(required reviewer)\nsecrets: KONNECT_TOKEN,\nGEMINI_API_KEY", color=EXT, size=7)
    box(ax, 131.5, 20, 16.5, 22, "Self-hosted runner", "on the laptop\nterraform konnect,\nplatform, portal\ndeck gateway sync\nsmoke test (26 checks)\nstate C:\\skylink-poc-state", color=EXT, size=7)
    ax.text(139.75, 10, "GitHub-hosted runner:\nCI only (tests, lint,\nvalidate, deck diff)", fontsize=F, color=MUTED, ha="center")

    # ---------------- Flows ----------------
    for y in (76, 64.5, 53, 41.5):
        arrow(ax, (19, y), (24.5, 69.5 if y > 60 else 66), color=KONG)
    arrow(ax, (19, 30), (24.5, 63.5), color=KONG)
    arrow(ax, (19, 18.4), (24.5, 63), color=KONG)
    arrow(ax, (35, 72.5), (39, 76.2), color=KONG)
    arrow(ax, (35, 68.5), (39, 72.3), color=KONG)
    arrow(ax, (93.5, 60), (97, 60), "routes", color=APP, dy=1.4)
    path(ax, [(84, 78), (84, 84.4), (131.5, 84.4)],
         "AI Proxy → Gemini (key from the Konnect vault, never in the cluster)", color=KONG, label_at=(104, 84.4))
    arrow(ax, (43.75, 78), (38, 87), "outbound mTLS: config sync + telemetry", color=CLOUD, both=True, dy=0, label_pos=0.55)
    arrow(ax, (45, 30), (45, 23), color=KONG, both=True)
    ax.text(46, 29, "counters · cache", fontsize=5.6, color=KONG, va="center")
    arrow(ax, (80, 30), (80, 23), color=KONG)
    ax.text(73, 29, "JWKS · token check", fontsize=5.6, color=KONG, va="center")
    path(ax, [(6, 6), (6, 2.5), (76.5, 2.5), (76.5, 6)], "get JWT (client credentials)", color=EXT, label_at=(15, 2.5))
    arrow(ax, (97, 28), (91, 30), color=OBS, both=True)
    ax.text(89, 26.8, "scrape · logs", fontsize=5.6, color=OBS, ha="center", va="center")
    arrow(ax, (139.75, 49), (139.75, 42), color=EXT)
    arrow(ax, (131.5, 31), (128.5, 31), color=EXT)
    path(ax, [(131.5, 39), (129.3, 39), (129.3, 91), (127.5, 91)], color=CLOUD)
    ax.text(129.3, 62, "terraform · decK · API Ops", fontsize=5.6, color=CLOUD, ha="center", va="center", rotation=90,
            bbox=dict(fc="white", ec="none", pad=0.6))

    fig.savefig(OUT / "architecture-detailed.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def api_flow():
    """Order in which Kong handles an API request."""
    fig, ax = canvas(13, 4.0, 100, 30)
    steps = [
        ("1  Edge (global)", "rate-limiting per IP\nrequest-size-limiting\nbody ≤ 1 MB", KONG, "#e9f5f2"),
        ("2  Identify", "correlation-id · cors\n(preflight answered\nbefore auth)", KONG, "#e9f5f2"),
        ("3  Authenticate", "openid-connect (JWT +\nscope) · mtls-auth ·\napp key (portal)", KONG, "#e9f5f2"),
        ("4  Rate limit", "rate-limiting-advanced\nconsumer / group / IP\ncounters in Redis", KONG, "#e9f5f2"),
        ("5  Shape request", "request-transformer\nproxy-cache-advanced\n(hit → answer here)", KONG, "#e9f5f2"),
        ("6  Route", "canary 10 % · mocking\nrequest-termination\n(API Ops maintenance)", KONG, "#e9f5f2"),
        ("7  Upstream", "FastAPI service\nor Gemini via\nai-proxy-advanced", APP, "white"),
        ("8  Response", "response-transformer(-adv)\nPII + base fare removed\nsecurity headers", KONG, "#e9f5f2"),
        ("9  Record", "file-log (redacted)\nprometheus · Konnect\nanalytics", OBS, "white"),
    ]
    w, gap = 9.9, 1.1
    for i, (t, s, c, fill) in enumerate(steps):
        x = 0.5 + i * (w + gap)
        box(ax, x, 16, w, 13, t, s, color=c, fill=fill, size=6.6)
        if i:
            arrow(ax, (x - gap, 22.5), (x, 22.5), color=MUTED)
    outcomes = [(3, "401 no / bad token\nor certificate\n403 missing scope"), (4, "429 over\nthe limit\n(Retry-After)"),
                (6, "503 + JSON message\n(API Ops maintenance)")]
    for idx, text in outcomes:
        x = 0.5 + (idx - 1) * (w + gap) + w / 2
        arrow(ax, (x, 16), (x, 10.2), color="#b42318")
        ax.text(x, 7.6, text, fontsize=6.4, color="#b42318", ha="center", va="center")
    ax.text(0.5, 1.2, "Kong runs plugins by priority, not by configuration order: authentication always runs before limits, cache "
                      "and maintenance, so an unauthenticated caller never learns anything about the API.", fontsize=7, color=MUTED)
    fig.savefig(OUT / "api-flow.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def cicd():
    fig, ax = canvas(11, 3.6, 100, 32)
    stages = [
        ("Developer", "git push / PR", EXT),
        ("CI · GitHub-hosted", "pytest · OpenAPI drift\nlint · openapi2kong\nterraform validate\ndeck diff", CLOUD),
        ("Golden images", "GitHub-hosted · build\nTrivy gate · GHCR\ncosign sign · SBOM\nSLSA provenance", CLOUD),
        ("Approval", "environment poc\nrequired reviewer\nApprove / Reject", EXT),
        ("CD · self-hosted", "freeze check\nverify signatures\npull by digest\nterraform (+ Kyverno)", KONG),
        ("Config deploy", "deck gateway sync\n→ Konnect airline-poc\nterraform: portal\n+ catalog", KONG),
        ("Verify", "smoke test via Kong\n26 end-to-end checks\nrelease record", OBS),
    ]
    w, gap = 12.4, 1.9
    for i, (t, s, c) in enumerate(stages):
        x = 1 + i * (w + gap)
        box(ax, x, 12, w, 14, t, s, color=c, size=6.6)
        if i:
            arrow(ax, (x - gap, 19), (x, 19), color=MUTED)
    ax.text(1, 7.5, "Pull request: stages 1–2 only (shows what would change).   Merge to main: all stages.   "
                    "Rollback: an earlier good commit; its signed images are reused; stages 3–7.", fontsize=8, color=INK)
    ax.text(1, 3.5, "Secrets (KONNECT_TOKEN, GEMINI_API_KEY) live in GitHub Actions secrets and the Konnect Config Store; "
                    "never in the repo.", fontsize=8, color=MUTED)
    fig.savefig(OUT / "cicd.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def deploy():
    """How one deploy run takes the code to Konnect and the laptop's Kubernetes cluster."""
    fig, ax = canvas(11, 8.6, 100, 78)
    # Konnect (top)
    zone(ax, 21, 62, 78, 15, "Kong Konnect (SaaS, US region)", CLOUD)
    targets = [(22, "Control plane", "airline-poc · hybrid\nDP certificate pinned"),
               (40, "Config Store + vault", "gemini-api-key\n{vault://skylink-vault/…}"),
               (58.35, "Gateway config", "services · routes\nplugins · consumers"),
               (77.05, "Dev Portal + Catalog", "APIs published from\nthe OpenAPI specs")]
    for x, t, s in targets:
        box(ax, x, 63.5, 16, 9.5, t, s, color=CLOUD, size=7)
    # Runner (middle)
    zone(ax, 1, 36, 93.5, 22, "Self-hosted runner on the laptop · .github/workflows/deploy.yml (after approval)", KONG)
    steps = [("1  Verify images", "verify_images.py: cosign\n+ SLSA provenance\ndocker pull @sha256"),
             ("2  terraform/konnect", "provider: konnect\ncontrol plane, DP cert\nvault + Gemini key"),
             ("3  terraform/platform", "providers: kubernetes\n+ helm · docker-desktop\nimages by digest · Kyverno"),
             ("4  decK", "build_kong_config.py\nOpenAPI → kong.yaml\ndeck gateway sync"),
             ("5  terraform/portal", "provider: konnect\nDev Portal, APIs\nService Catalog")]
    w, gap = 16.5, 2.2
    for i, (t, s) in enumerate(steps):
        x = 2 + i * (w + gap)
        box(ax, x, 39, w, 14, t, s, color=KONG, fill="#e9f5f2", size=7)
        if i:
            arrow(ax, (x - gap, 46), (x, 46), color=KONG)
    box(ax, 2, 63.5, 16.5, 9.5, "6  Verify", "wait for rollout\nsmoke test via Kong (26)\nrelease record", color=OBS, size=7)
    # Konnect writes
    arrow(ax, (27, 53), (28, 63.5), color=CLOUD)
    arrow(ax, (33, 53), (46, 63.5), color=CLOUD)
    arrow(ax, (66.35, 53), (66.35, 63.5), color=CLOUD, label="sync", label_pos=0.5, dy=0)
    arrow(ax, (85.05, 53), (85.05, 63.5), color=CLOUD)
    # Bottom left: image store and state
    box(ax, 2, 17, 16.5, 11, "Local Docker engine", "golden images pulled\nfrom GHCR by digest\nshared with Kubernetes", color=EXT, size=7)
    arrow(ax, (10.25, 39), (10.25, 28), color=MUTED, label="docker pull", dy=0)
    box(ax, 20.7, 3, 16.5, 25, "Terraform state", "C:/skylink-poc-state\n(outside the repo)\n\nkonnect.tfstate\nplatform.tfstate\n"
        "portal.tfstate\nsecrets/tls.crt + key\n(DP certificate)", color=EXT, size=7)
    arrow(ax, (28.95, 39), (28.95, 28), color=MUTED, label="writes", dy=0)
    path(ax, [(37.2, 22), (41, 22), (41, 39)], color=MUTED, label="reads\nendpoints\n+ DP cert", label_at=(41, 30.5))
    # Kubernetes (bottom right)
    zone(ax, 44, 2, 51, 29, "Docker Desktop Kubernetes (context docker-desktop)", INK, dashed=True)
    ns = [(45, 16, "kong-proxy Service", "LoadBalancer :80 / :443\n(the only entry point)", KONG),
          (61.5, 16, "ns: keycloak", "Keycloak · realm skylink\nclient secrets (random)", KONG),
          (78, 16, "ns: kong", "Kong DP × 2 (Helm)\nRedis · DP cert secret", KONG),
          (45, 3.5, "ns: airline", "5 FastAPI services\ngolden images @sha256", APP),
          (61.5, 3.5, "ns: monitoring", "Prometheus · Loki\nAlloy · Grafana (Helm)", OBS),
          (78, 3.5, "kyverno · kube-system", "signed-image policy\nmetrics-server (HPA)", EXT)]
    for x, y, t, s, c in ns:
        box(ax, x, y, 15.5, 10, t, s, color=c, size=7)
    arrow(ax, (50, 39), (50, 31), color=MUTED)
    ax.text(51, 33.5, "helm + kubernetes resources", fontsize=6.6, color=MUTED, va="center")
    path(ax, [(10.25, 17), (10.25, 0.8), (52.75, 0.8), (52.75, 3.5)], color=MUTED,
         label="images used as-is (IfNotPresent)", label_at=(10.25, 9))
    # Data plane <-> Konnect
    ax.plot([93.5, 97, 97], [21, 21, 59], color=CLOUD, lw=1.1)
    arrow(ax, (97, 59), (97, 62), color=CLOUD)
    ax.text(98.3, 40, "Kong DPs pull config\n(outbound mTLS)", fontsize=6.6, color=CLOUD, rotation=90,
            ha="center", va="center")
    fig.savefig(OUT / "deploy.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def ai_flow():
    fig, ax = canvas(11, 4.3, 100, 38)
    box(ax, 1, 22, 12, 10, "Assistant", "facts from APIs\ndrops PII\nKeycloak token", color=APP)
    zone(ax, 16, 1.5, 66, 34.5, "Kong AI Gateway · route /ai/disruption/chat", KONG)
    chain = [("1  OpenID Connect", "assistant-service\nscope ai"), ("2  AI Prompt Guard", "injection, passport nos."),
             ("3  AI Prompt\nDecorator", "airline policy prompt"), ("4  AI Semantic Cache", "Redis vectors\nhit → no LLM call"),
             ("5  AI Rate Limiting", "20k tokens / h\nper consumer"), ("6  Log + metrics", "tokens, model, cache\nno prompt text"),
             ("7  Konnect vault", "Gemini key\n{vault://…}"), ("8  AI Proxy Advanced", "3.5 Flash, fails over\nto 3.5 Flash-Lite")]
    for i, (t, s) in enumerate(chain):
        col, row = i % 4, i // 4
        x, y = 18 + col * 16, 22 - row * 15
        box(ax, x, y, 14.5, 10, t, s, color=KONG, fill="#e9f5f2", size=6.8)
        if col:
            arrow(ax, (x - 1.5, y + 5), (x, y + 5), color=KONG)
    path(ax, [(73.25, 22), (73.25, 19.5), (25.25, 19.5), (25.25, 17)], color=KONG)
    box(ax, 86, 7, 13, 10, "Google Gemini", "gemini-3.5-flash-lite\n(free tier)", color=EXT)
    arrow(ax, (13, 27), (18, 27), color=APP)
    arrow(ax, (80.5, 12), (86, 12), color=KONG, both=True)
    ax.text(18, 3.6, "Blocked prompt → 400 · over budget → 429 · the assistant then answers from airline facts alone.",
            fontsize=7.6, color=MUTED)
    fig.savefig(OUT / "ai-flow.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def network():
    """Network view of the local POC: what is published on the laptop, what stays private, what goes out."""
    fig, ax = canvas(15, 10.6, 150, 100)
    PUB = "#d9f2e3"      # published on the laptop
    RED = "#b42318"

    # ---------------- Internet (outbound only) ----------------
    zone(ax, 22, 85, 127, 14, "Internet · the laptop only connects out (HTTPS 443); nothing comes in from the Internet", EXT)
    for x, w, t, sub, c in [(24, 22, "Konnect control plane", "1f52dd013f.us.cp.konghq.com:443\nconfig sync (mTLS)", CLOUD),
                            (48, 20, "Konnect telemetry", "1f52dd013f.us.tp.konghq.com:443\nanalytics (mTLS)", CLOUD),
                            (70, 24, "Google Gemini", "generativelanguage.googleapis.com\n:443 (key added by Kong)", EXT),
                            (100, 20, "Konnect API", "us.api.konghq.com:443\nTerraform · decK", CLOUD),
                            (124, 22, "GitHub", "github.com:443\nrunner long-polls for jobs", EXT)]:
        box(ax, x, 86.3, w, 9.2, t, sub, color=c, size=7.4)

    # ---------------- LAN + router ----------------
    zone(ax, 0.5, 46, 19.5, 36, "Same Wi-Fi (LAN)", RED)
    box(ax, 2, 64, 16.5, 10, "Other devices", "laptops, phones\non the same Wi-Fi", color=RED, size=7.4)
    ax.text(10.25, 55.5, "Windows network\nprofile: Public\nfirewall rule allows\ncom.docker.backend\ninbound", fontsize=6.2,
            color=RED, ha="center", va="center")
    box(ax, 2, 28, 16.5, 14, "Home router (NAT)", "no port forwarding:\nnot reachable\nfrom the Internet", color=EXT, size=7.4)

    # ---------------- Laptop ----------------
    zone(ax, 22, 1, 127, 81.5, "Windows laptop (host)", INK, dashed=True)
    box(ax, 34, 70, 30, 9, "Browser · Postman · curl", "http://localhost · https://localhost\nhttp://localhost:8180 (tokens)", size=7.6)
    box(ax, 108, 70, 38, 9, "Self-hosted GitHub runner", "terraform · decK · kubectl · docker build\nkubeconfig → https://127.0.0.1:6443", size=7.6)

    zone(ax, 26, 57, 121, 10.5, "", KONG)
    ax.text(27, 66.3, "Published on ALL interfaces [::] — the only way in",
            fontsize=6.6, color=KONG, fontweight="bold", va="center")
    chips = [(28, 13, ":80", "HTTP → Kong"), (43, 13, ":443", "HTTPS + mTLS → Kong"),
             (90.5, 13, ":8180", "→ Keycloak"), (106, 13, ":3000", "→ Grafana"), (120, 13, ":9090", "→ Prometheus")]
    for x, w, t, sub in chips:
        box(ax, x, 58.3, w, 6.2, t, sub, color=KONG, fill=PUB, size=7.4)
    box(ax, 134, 58.3, 12, 6.2, "127.0.0.1:6443", "K8s API · loopback only", color=INK, fill="#fff4d6", size=6.6)

    # ---------------- WSL2 VM / Kubernetes node ----------------
    zone(ax, 24, 2.5, 123, 52.5, "", INK)
    ax.text(25.2, 53.2, "WSL2 VM  =  Kubernetes node \"docker-desktop\"  ·  node IP 192.168.65.3", color=INK, fontsize=9.5,
            fontweight="bold", va="top", zorder=10, bbox=dict(fc="#eef0f2", ec="none", pad=0.4))
    ax.text(25.2, 49.6, "Service network 10.96.0.0/12 (ClusterIP, kube-proxy)  ·  Pod network 10.1.0.0/16  ·  one flat network, "
                        "no NetworkPolicies  ·  cluster DNS *.svc.cluster.local", fontsize=6.4, color=MUTED, va="center",
            zorder=10, bbox=dict(fc="#eef0f2", ec="none", pad=0.4))

    zone(ax, 26, 21, 32, 27, "ns: kong", KONG)
    box(ax, 28, 32, 28, 11.5, "Kong DP × 2  (kong-proxy)", "LoadBalancer :80 → 8000 · :443 → 8443\n:8100 status + metrics (private)\nglobal: per-IP cap · body ≤ 1 MB",
        color=KONG, fill=PUB, size=7.4)
    box(ax, 28, 23, 28, 7, "Redis :6379", "private · counters, caches, vectors", color=KONG, size=7.2)

    zone(ax, 60, 21, 28, 27, "ns: airline", APP)
    box(ax, 62, 23, 24, 20.5, "5 FastAPI services", "flight-search · checkin\nbookings-v1 · bookings-v2\nassistant\n\nClusterIP :8000 · private\nonly Kong calls them;\nassistant calls back via\nkong-proxy (AI + MCP)",
        color=APP, size=7.4)

    zone(ax, 90, 21, 14, 27, "ns: keycloak", KONG)
    box(ax, 91.5, 32, 11, 11.5, "Keycloak", ":8180\nrealm skylink\nissues JWTs", color=KONG, fill=PUB, size=7.2)

    zone(ax, 106, 21, 26, 27, "ns: monitoring", OBS)
    box(ax, 107.5, 34, 11, 9.5, "Grafana", ":3000", color=OBS, fill=PUB, size=7.2)
    box(ax, 120, 34, 11, 9.5, "Prometheus", ":9090\nscrapes :8100", color=OBS, fill=PUB, size=7.2)
    box(ax, 107.5, 23, 11, 8.5, "Loki", ":3100 private", color=OBS, size=7.2)
    box(ax, 120, 23, 11, 8.5, "Alloy", "private\nships pod logs", color=OBS, size=7.2)

    zone(ax, 26, 4, 119, 15, "ns: kube-system", EXT)
    for x, w, t, sub in [(28, 20, "CoreDNS", ":53 · private"), (50, 20, "kube-proxy", "routes ClusterIP traffic"),
                         (72, 22, "vpnkit-controller", "publishes LoadBalancers\non the laptop"),
                         (96, 18, "metrics-server", "private · for the HPA")]:
        box(ax, x, 5.5, w, 9.5, t, sub, color=EXT, size=7.2)
    box(ax, 128, 5.5, 15.5, 9.5, "kube-apiserver", ":6443 host network", color=INK, fill="#fff4d6", size=7.2)

    # ---------------- Flows ----------------
    arrow(ax, (40, 70), (34.5, 64.5), color=KONG)
    arrow(ax, (49, 70), (49.5, 64.5), color=KONG)
    arrow(ax, (64, 72), (95, 64.5), "get token", color=KONG, label_pos=0.55)
    for cx, ty in [(34.5, 43.5), (49.5, 43.5)]:
        arrow(ax, (cx, 58.3), (cx, ty), color=KONG)
    arrow(ax, (97, 58.3), (97, 43.5), color=KONG)
    arrow(ax, (112.5, 58.3), (113, 43.5), color=KONG)
    arrow(ax, (126.5, 58.3), (125.5, 43.5), color=KONG)
    arrow(ax, (140, 70), (140, 64.5), color=INK)
    arrow(ax, (140, 58.3), (140, 15), color=INK)
    # LAN exposure
    ax.add_patch(FancyArrowPatch((18.5, 69), (28, 61.4), arrowstyle="-|>", mutation_scale=10, color=RED, lw=1.3, ls="--"))
    ax.text(23.4, 72.5, "can reach :80 :443\n:8180 :3000 :9090", fontsize=6.2, color=RED, ha="center", va="center",
            bbox=dict(fc="white", ec="none", pad=0.5))
    # Inside the cluster
    arrow(ax, (56, 38), (62, 38), color=APP)
    ax.text(59, 40.2, ":8000", fontsize=6, color=APP, ha="center")
    arrow(ax, (62, 27), (56, 34), color=APP, rad=0.25)
    arrow(ax, (42, 32), (42, 30), color=KONG, both=True)
    # Egress
    path(ax, [(28, 38), (25, 38), (25, 83), (35, 83), (35, 86.3)], color=CLOUD)
    path(ax, [(35, 83), (58, 83), (58, 86.3)], color=CLOUD)
    path(ax, [(58, 83), (82, 83), (82, 86.3)], color=KONG)
    ax.text(46.5, 83, "Kong egress: outbound 443 only", fontsize=6.4, color=CLOUD, ha="center", va="center",
            bbox=dict(fc="white", ec="none", pad=0.5))
    arrow(ax, (115, 79), (110, 86.3), color=CLOUD)
    arrow(ax, (135, 79), (135, 86.3), color=EXT)

    # Legend
    ly = 20
    for i, (fc, ec, txt) in enumerate([(PUB, KONG, "published (laptop + LAN)"), ("white", MUTED, "private (cluster only)"),
                                       ("#fff4d6", INK, "laptop only (127.0.0.1)")]):
        ax.add_patch(FancyBboxPatch((1.5, ly - i * 4.2), 2.6, 2.4, boxstyle="round,pad=0,rounding_size=0.3", fc=fc, ec=ec, lw=1))
        ax.text(5, ly + 1.2 - i * 4.2, txt, fontsize=6.2, color=INK, va="center")
    ax.text(1.5, 5.5, "Traffic inside the cluster is\nplain HTTP (POC); TLS ends\nin Kong. Production: private\nsubnets, NLB, NetworkPolicies.",
            fontsize=6.0, color=MUTED, va="center")

    fig.savefig(OUT / "network.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def golden_image():
    """Golden image supply chain: from Dockerfile to a running pod, and where tampering is stopped."""
    fig, ax = canvas(13, 4.6, 100, 36)
    RED = "#b42318"
    steps = [
        ("1  Source", "pinned base digest\nrequirements.lock\n(--require-hashes)\nnon-root · no pip", INK, "white"),
        ("2  Build", "GitHub-hosted runner\nbuildx · OS patches\nOCI labels:\nsource, revision", CLOUD, "#eef3fb"),
        ("3  Scan", "Trivy: OS + Python\nfixable HIGH or\nCRITICAL = stop", CLOUD, "#eef3fb"),
        ("4  Publish", "GHCR\nskylink-<svc>:<sha8>\ndigest sha256:…", CLOUD, "#eef3fb"),
        ("5  Sign + attest", "cosign keyless\n(Fulcio cert, Rekor)\nSBOM (SPDX)\nSLSA provenance", CLOUD, "#eef3fb"),
        ("6  Verify (deploy)", "verify_images.py\nsignature + identity\nprovenance · pull\nby digest", KONG, "#e9f5f2"),
        ("7  Admit (cluster)", "Kyverno policies:\nghcr.io/<owner>/\nskylink-* @sha256\nvalid signature", KONG, "#e9f5f2"),
        ("8  Run", "pod in ns airline\nimage:tag@sha256\nexactly the bytes\nthat were scanned", APP, "white"),
    ]
    w, gap = 11.2, 1.3
    for i, (t, sub, c, fill) in enumerate(steps):
        x = 0.5 + i * (w + gap)
        box(ax, x, 18, w, 15, t, sub, color=c, fill=fill, size=6.8)
        if i:
            arrow(ax, (x - gap, 25.5), (x, 25.5), color=MUTED)
    stops = [(2, "dependency hash\nchanged → build fails"), (3, "vulnerable →\nnever published"),
             (6, "unsigned, other signer\nor modified → deploy\nstops before Terraform"),
             (7, "kubectl with a tag or\nunsigned image →\ndenied by admission")]
    for idx, text in stops:
        x = 0.5 + (idx - 1) * (w + gap) + w / 2
        arrow(ax, (x, 18), (x, 12.3), color=RED)
        ax.text(x, 9.3, text, fontsize=6.3, color=RED, ha="center", va="center")
    ax.text(0.5, 2.2, "Keyless: no signing keys to store or leak. The certificate names the repository and workflow "
                      "(.github/workflows/images.yml) that signed the digest; a rebuilt or altered image has another "
                      "digest and no valid signature.", fontsize=7, color=MUTED)
    fig.savefig(OUT / "golden-image.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    architecture_detailed()
    api_flow()
    cicd()
    deploy()
    ai_flow()
    network()
    golden_image()
    print("diagrams written to", OUT)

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
    box(ax, 2, 31, 12, 6, "Travel partner", "Dev Portal + onboarding")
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
    zone(ax, 21, 20, 26, 27, "namespace: kong", KONG)
    box(ax, 23, 35, 22, 7.5, "Kong Gateway DP #1", "Enterprise plugins · AI Gateway", color=KONG, fill="#e9f5f2")
    box(ax, 23, 25.5, 22, 7.5, "Kong Gateway DP #2", "Mocking plugin serves /loyalty", color=KONG, fill="#e9f5f2")
    ax.text(22.5, 22.3, "LoadBalancer → localhost:80/443\nPDB · HPA (2 pods on the laptop)", fontsize=6.4, color=MUTED, va="center")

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
    arrow(ax, (14, 43), (23, 38.5), "HTTP + JWT", color=KONG)
    arrow(ax, (14, 34), (23, 32), color=KONG)
    arrow(ax, (14, 25), (23, 28), color=KONG)
    arrow(ax, (45, 33), (54, 33), "routes", color=APP)
    arrow(ax, (36, 42.5), (28, 54.5), "mTLS sync + telemetry", color=CLOUD, both=True, dy=0, label_pos=0.75)
    path(ax, [(45, 40), (49.5, 40), (49.5, 48.6), (82.5, 48.6), (82.5, 53.5), (85.5, 53.5)],
         "AI Proxy → Gemini (API key held by Kong)", color=KONG, label_at=(66, 48.6))
    arrow(ax, (28, 25.5), (28, 13), "state", color=KONG, both=True, dy=0, label_pos=0.45)
    arrow(ax, (40, 25.5), (40, 13), "JWKS", color=KONG, dy=0, label_pos=0.45)
    path(ax, [(8, 14), (8, 4.6), (40.25, 4.6), (40.25, 5.5)], "get JWT (client credentials)", color=EXT,
         label_at=(13, 4.6))
    path(ax, [(45, 27), (49, 27), (49, 18.9), (74.25, 18.9), (74.25, 13)],
         "metrics scrape · logs (Alloy)", color=OBS, both=True, label_at=(60, 18.9))
    path(ax, [(85.5, 36), (83.3, 36), (83.3, 60), (81, 60)],
         "decK\nsync", color=CLOUD, label_at=(83.3, 42))
    arrow(ax, (91.75, 30), (91.75, 23), color=EXT)
    arrow(ax, (85.5, 18.5), (79.2, 18.5), "terraform", color=EXT, dy=1.2)

    fig.savefig(OUT / "architecture.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def cicd():
    fig, ax = canvas(11, 3.6, 100, 32)
    stages = [
        ("Developer", "git push / PR", EXT),
        ("CI · GitHub-hosted", "pytest · OpenAPI drift check\nlint · openapi2kong · plugins\nterraform validate · deck diff", CLOUD),
        ("CD · self-hosted runner", "docker build (tag = SHA)\nterraform: Konnect, vault,\nKong DP, workloads, monitoring", KONG),
        ("Config deploy", "deck gateway sync\n→ Konnect airline-poc\nterraform: portal + catalog", KONG),
        ("Verify", "smoke test via Kong\n22 end-to-end checks", OBS),
    ]
    w, gap = 17, 3
    for i, (t, s, c) in enumerate(stages):
        x = 1 + i * (w + gap)
        box(ax, x, 12, w, 14, t, s, color=c, size=7.4)
        if i:
            arrow(ax, (x - gap, 19), (x, 19), color=MUTED)
    ax.text(1, 7.5, "Pull request: stages 1–2 only (shows what would change).   Merge to main: all stages.",
            fontsize=8, color=INK)
    ax.text(1, 3.5, "Secrets (KONNECT_TOKEN, GEMINI_API_KEY) live in GitHub Actions secrets and the Konnect Config Store; "
                    "never in the repo.", fontsize=8, color=MUTED)
    fig.savefig(OUT / "cicd.png", bbox_inches="tight", facecolor="white")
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
    box(ax, 86, 7, 13, 10, "Google Gemini", "gemini-3.5-flash\n(free tier)", color=EXT)
    arrow(ax, (13, 27), (18, 27), color=APP)
    arrow(ax, (80.5, 12), (86, 12), color=KONG, both=True)
    ax.text(18, 3.6, "Blocked prompt → 400 · over budget → 429 · the assistant then answers from airline facts alone.",
            fontsize=7.6, color=MUTED)
    fig.savefig(OUT / "ai-flow.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    cicd()
    ai_flow()
    print("diagrams written to", OUT)

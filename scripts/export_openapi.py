"""Write the OpenAPI spec of each Python service to openapi/<name>.yaml.

The specs are generated from the code, so they never drift from it. The `servers`
URL is the in-cluster Kubernetes address, which decK's openapi2kong turns into the
Kong service upstream. Run from the repo root:  python scripts/export_openapi.py
"""
import importlib
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services"))

NAMESPACE = "airline"
SERVICES = {
    # module            : (spec file,          k8s service name)
    "flight_search.main": ("flight-search.yaml", "flight-search"),
    "bookings.main":      ("bookings.yaml",      "bookings-v1"),
    "checkin.main":       ("checkin.yaml",       "checkin"),
    "assistant.main":     ("assistant.yaml",     "assistant"),
}


def main() -> None:
    out = ROOT / "openapi"
    out.mkdir(exist_ok=True)
    for module, (filename, k8s_name) in SERVICES.items():
        app = importlib.import_module(module).app
        spec = app.openapi()
        spec["servers"] = [{"url": f"http://{k8s_name}.{NAMESPACE}.svc.cluster.local:8000"}]
        (out / filename).write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
        print(f"wrote openapi/{filename}")


if __name__ == "__main__":
    main()

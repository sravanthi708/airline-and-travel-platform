"""Build the Kong declarative config from the OpenAPI specs (the CI/CD step).

    openapi/*.yaml --openapi2kong--> services + routes
                   --patch--------> extra routes        (kong/patches.yaml)
                   --add-plugins--> plugins             (kong/plugins.yaml + mocking for loyalty)
                   --merge--------> consumers, AI Gateway, partner mTLS, portal apps (kong/consumers.yaml, ai.yaml,
                                    partner-mtls.yaml, portal-apps.yaml)
                   --add-tags-----> tag skylink-poc     -> build/kong.yaml

Then:  deck gateway diff|sync build/kong.yaml --select-tag skylink-poc --konnect-control-plane-name airline-poc
Run from the repo root:  python scripts/build_kong_config.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
TAG = "skylink-poc"


def deck(*args: str) -> None:
    cmd = ["deck", *args]
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


def plain_yaml(src: Path, dst: Path, extra: callable = None) -> Path:
    """Resolve YAML anchors and merge keys, so decK reads a plain file."""
    data = yaml.safe_load(src.read_text(encoding="utf-8"))
    for key in [k for k in data if k.startswith("x-")]:  # anchor-only blocks
        del data[key]
    if extra:
        extra(data)
    dst.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return dst


def add_mocking(plugins_doc: dict) -> None:
    spec = (ROOT / "openapi" / "loyalty.yaml").read_text(encoding="utf-8")
    plugins_doc["add-plugins"].append({
        "selectors": ["$..services[?(@.name=='skylink-loyalty-api')]"],
        "overwrite": False,
        "plugins": [{"name": "mocking", "config": {"api_specification": spec, "random_examples": False}}],
    })


def add_partner_ca(mtls_doc: dict) -> None:
    """The partner CA certificate (public) that mtls-auth trusts: scripts/mtls_certs.py ca."""
    mtls_doc["ca_certificates"][0]["cert"] = (ROOT / "kong" / "mtls" / "partner-ca.pem").read_text().strip() + "\n"


def main() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import export_openapi
    export_openapi.main()

    shutil.rmtree(BUILD, ignore_errors=True)
    (BUILD / "generated").mkdir(parents=True)

    generated = []
    for spec in sorted((ROOT / "openapi").glob("*.yaml")):
        out = BUILD / "generated" / spec.name
        deck("file", "openapi2kong", "-s", str(spec), "-o", str(out))
        generated.append(str(out))

    deck("file", "merge", *generated, "-o", str(BUILD / "1-services.yaml"))
    deck("file", "patch", "-s", str(BUILD / "1-services.yaml"), "-o", str(BUILD / "2-patched.yaml"),
         str(plain_yaml(ROOT / "kong" / "patches.yaml", BUILD / "patches.yaml")))
    plugins = plain_yaml(ROOT / "kong" / "plugins.yaml", BUILD / "plugins.yaml", add_mocking)
    deck("file", "add-plugins", "-s", str(BUILD / "2-patched.yaml"), "-o", str(BUILD / "3-plugins.yaml"), str(plugins))
    consumers = plain_yaml(ROOT / "kong" / "consumers.yaml", BUILD / "consumers.yaml")
    ai = plain_yaml(ROOT / "kong" / "ai.yaml", BUILD / "ai.yaml")
    mtls = plain_yaml(ROOT / "kong" / "partner-mtls.yaml", BUILD / "partner-mtls.yaml", add_partner_ca)
    portal_apps = plain_yaml(ROOT / "kong" / "portal-apps.yaml", BUILD / "portal-apps.yaml")
    deck("file", "merge", str(BUILD / "3-plugins.yaml"), str(consumers), str(ai), str(mtls), str(portal_apps),
         "-o", str(BUILD / "4-merged.yaml"))
    deck("file", "add-tags", "-s", str(BUILD / "4-merged.yaml"), "-o", str(BUILD / "kong.yaml"), TAG)
    deck("file", "validate", str(BUILD / "kong.yaml"))
    print("built", BUILD / "kong.yaml")


if __name__ == "__main__":
    main()

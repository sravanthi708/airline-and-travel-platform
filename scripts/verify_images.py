"""Deploy gate: verify the golden images before anything is deployed.

For every image reference (name:tag@sha256:digest) from the Images workflow:
  1. the reference is pinned by digest and comes from this repository's GHCR namespace
  2. cosign verifies the keyless signature: signed by .github/workflows/images.yml of this
     repository, certificate issued to a GitHub Actions OIDC token, entry in the Rekor log
  3. gh verifies the SLSA build provenance attestation (built by this repository)
  4. docker pulls it by digest into the local engine that Docker Desktop Kubernetes uses
Then it writes .deploy/images.tfvars.json for terraform/platform (var.image_refs).
Any failure stops the deploy: a tampered, unsigned or foreign image never reaches the cluster.

    IMAGES='{"flight-search": "ghcr.io/...@sha256:..."}' python scripts/verify_images.py
Needs cosign, gh (GH_TOKEN set) and docker on PATH.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = os.getenv("GITHUB_REPOSITORY", "sravanthi708/airline-and-travel-platform")
SERVER = os.getenv("GITHUB_SERVER_URL", "https://github.com")
IDENTITY = rf"^{re.escape(SERVER)}/{re.escape(REPO)}/\.github/workflows/images\.yml@"
ISSUER = "https://token.actions.githubusercontent.com"
EXPECTED = {"flight-search", "bookings", "checkin", "assistant"}
REF_RE = re.compile(rf"^ghcr\.io/{re.escape(REPO.split('/')[0].lower())}/skylink-[a-z-]+:[0-9a-f]{{8}}@sha256:[0-9a-f]{{64}}$")


def run(*cmd: str) -> tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def verify(name: str, ref: str) -> list[str]:
    problems = []
    if not REF_RE.match(ref):
        return [f"not a digest-pinned image from this repository's GHCR namespace: {ref}"]
    code, out = run("cosign", "verify", ref, "--certificate-identity-regexp", IDENTITY,
                    "--certificate-oidc-issuer", ISSUER, "--output", "json")
    if code:
        problems.append("signature: " + out.splitlines()[-1] if out else "signature check failed")
    code, out = run("gh", "attestation", "verify", f"oci://{ref}", "--repo", REPO,
                    "--signer-workflow", f"{REPO}/.github/workflows/images.yml")
    if code:
        problems.append("provenance: " + (out.splitlines()[-1] if out else "attestation check failed"))
    if not problems:
        code, out = run("docker", "pull", "--quiet", ref)
        if code:
            problems.append("pull: " + out)
    return problems


def main() -> None:
    images = json.loads(os.environ["IMAGES"])
    missing = EXPECTED - images.keys()
    if missing:
        sys.exit(f"Images missing from the build: {sorted(missing)}")

    rows, failed = [], False
    for name in sorted(images):
        problems = verify(name, images[name])
        failed |= bool(problems)
        status = "verified" if not problems else "REJECTED: " + "; ".join(problems)
        digest = images[name].partition("@")[2][:19] or "no digest"
        rows.append(f"| {name} | `{digest}` | {status} |")
        print(f"{name:14} {status}")

    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Image verification (signature + provenance)\n\n| Image | Digest | Result |\n|---|---|---|\n")
            f.write("\n".join(rows) + "\n")
    if failed:
        sys.exit("Image verification failed: nothing was deployed.")

    out = ROOT / ".deploy" / "images.tfvars.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"image_refs": images}, indent=2), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()

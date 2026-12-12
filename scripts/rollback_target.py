"""Pick the version a rollback goes back to.

Only versions that CD deployed successfully (smoke test passed) are allowed. With no
version given, it picks the last good version before the one running now.

    python scripts/rollback_target.py [--version d814a4a5]

Needs GITHUB_TOKEN and GITHUB_REPOSITORY (set in GitHub Actions; locally use
`$env:GITHUB_TOKEN = gh auth token`). Writes `sha` and `tag` to GITHUB_OUTPUT and a
table of good versions to GITHUB_STEP_SUMMARY when those are set.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request


def good_versions(repo, token):
    """Commits of successful CD runs on main, newest first, without duplicates."""
    url = (f"https://api.github.com/repos/{repo}/actions/workflows/cd.yml/runs"
           "?branch=main&status=success&per_page=50")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        runs = json.load(r)["workflow_runs"]
    seen, out = set(), []
    for run in runs:
        if run["head_sha"] not in seen:
            seen.add(run["head_sha"])
            out.append({"sha": run["head_sha"], "tag": run["head_sha"][:8],
                        "message": (run["head_commit"] or {}).get("message", "").splitlines()[0][:60],
                        "deployed": run["updated_at"].replace("T", " ")[:16] + " UTC",
                        "run": run["html_url"]})
    return out


def running_tag():
    try:
        img = subprocess.run(["kubectl", "get", "deploy", "flight-search", "-n", "airline", "-o",
                              "jsonpath={.spec.template.spec.containers[0].image}"],
                             capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""
    img = img.split("@", 1)[0]  # golden images: name:<commit8>@sha256:<digest>
    return img.rsplit(":", 1)[-1] if ":" in img else ""


def pick(versions, current, wanted):
    if wanted:
        wanted = wanted.strip().lower()
        if len(wanted) < 7:
            sys.exit("Give at least 7 characters of the commit SHA.")
        for v in versions:
            if v["sha"].startswith(wanted):
                return v
        sys.exit(f"{wanted} is not a version CD deployed successfully. Pick one from the table.")
    # No version given: the last good version older than the one running now.
    idx = next((i for i, v in enumerate(versions) if v["tag"] == current), None)
    candidates = versions[idx + 1:] if idx is not None else [v for v in versions if v["tag"] != current]
    if not candidates:
        sys.exit("No earlier good version to roll back to.")
    return candidates[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", default="", help="commit SHA (7+ characters); empty = previous good version")
    args = ap.parse_args()
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        sys.exit("GITHUB_TOKEN and GITHUB_REPOSITORY must be set")

    versions = good_versions(repo, token)
    current = running_tag()
    target = pick(versions, current, args.version)
    if target["tag"] == current:
        sys.exit(f"{current} is already running; nothing to roll back.")

    print(f"Running now : {current or 'unknown'}")
    print(f"Roll back to: {target['tag']}  {target['message']}  (deployed {target['deployed']})")

    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"sha={target['sha']}\ntag={target['tag']}\ncurrent={current}\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        rows = "\n".join(
            f"| {'**→**' if v is target else ('running' if v['tag'] == current else '')} | `{v['tag']}` "
            f"| {v['message']} | {v['deployed']} |" for v in versions[:10])
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"## Rollback plan\n\nRunning now: `{current or 'unknown'}`, rolling back to "
                    f"**`{target['tag']}`** ({target['message']}).\n\n"
                    "Approve the **deploy** job to go ahead.\n\n"
                    "| | Version | Commit | Deployed |\n|---|---|---|---|\n" + rows + "\n")


if __name__ == "__main__":
    main()

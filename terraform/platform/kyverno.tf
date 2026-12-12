# Admission control for golden images: Kyverno checks every pod in the airline namespace.
#   - ValidatingPolicy: image from ghcr.io/<owner>/skylink-* and pinned by digest
#   - ImageValidatingPolicy: cosign keyless signature from .github/workflows/images.yml
# So even a kubectl user cannot run an unsigned, modified or foreign image there. The deploy
# pipeline checks the same before Terraform runs (scripts/verify_images.py).
# Lean install for the laptop: admission controller only (no background, cleanup or reports).

locals {
  github_repository = "sravanthi708/airline-and-travel-platform"
  image_registry    = "ghcr.io/${lower(split("/", local.github_repository)[0])}/skylink-"
  # Certificate SAN of the signing workflow (a reusable workflow: its own path, any ref).
  image_signer = "^https://github\\.com/${replace(local.github_repository, ".", "\\.")}/\\.github/workflows/images\\.yml@.+$"
}

resource "helm_release" "kyverno" {
  name             = "kyverno"
  namespace        = "kyverno"
  create_namespace = true
  repository       = "https://kyverno.github.io/kyverno/"
  chart            = "kyverno"
  version          = "3.10.0" # Kyverno 1.20.0
  timeout          = 600

  values = [yamlencode({
    # The pre-install hook Job only looks for legacy kyverno.io policies (none here; Kyverno 1.20
    # no longer enforces them) and pulls a 300 MB CLI image that can outlast its deadline.
    upgrade = { legacyPolicyCheck = { enabled = false } }
    admissionController = {
      replicas  = 1
      container = { resources = { requests = { cpu = "50m", memory = "128Mi" }, limits = { memory = "384Mi" } } }
    }
    backgroundController = { enabled = false }
    cleanupController    = { enabled = false }
    reportsController    = { enabled = false }
    features = {
      admissionReports                 = { enabled = false }
      aggregateReports                 = { enabled = false }
      policyReports                    = { enabled = false }
      validatingAdmissionPolicyReports = { enabled = false }
      backgroundScan                   = { enabled = false }
    }
  })]
}

resource "helm_release" "image_policy" {
  name      = "image-policy"
  namespace = "kyverno"
  chart     = "${path.module}/charts/image-policy"

  values = [yamlencode({
    namespace            = "airline"
    mode                 = var.image_policy_mode
    registry             = local.image_registry
    signerIdentityRegExp = local.image_signer
  })]

  depends_on = [helm_release.kyverno]

  lifecycle {
    precondition {
      condition     = var.image_policy_mode != "Deny" || length(var.image_refs) > 0
      error_message = "image_policy_mode = Deny needs verified golden images (var.image_refs from scripts/verify_images.py). For local dev images use -var=image_policy_mode=Warn."
    }
  }
}

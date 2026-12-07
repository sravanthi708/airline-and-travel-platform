# Konnect side of the POC: the control plane and the data plane's client certificate.
# The Kubernetes side (Kong data plane, Keycloak, Ollama, monitoring) is in terraform/platform.
#
#   $env:TF_VAR_konnect_token = [Environment]::GetEnvironmentVariable("KONNECT_TOKEN","User")
#   terraform -chdir=terraform/konnect init
#   terraform -chdir=terraform/konnect apply

terraform {
  required_version = ">= 1.6"
  # State lives outside the repo so that local runs and the GitHub Actions runner share it:
  #   terraform init -backend-config="path=C:/skylink-poc-state/konnect.tfstate"
  backend "local" {}
  required_providers {
    konnect = { source = "kong/konnect", version = ">= 2.0" }
    tls     = { source = "hashicorp/tls", version = ">= 4.0" }
    local   = { source = "hashicorp/local", version = ">= 2.4" }
  }
}

variable "konnect_token" {
  description = "Konnect personal access token or system account token"
  type        = string
  sensitive   = true
}

variable "konnect_server_url" {
  description = "Konnect regional API (the US region for this org)"
  type        = string
  default     = "https://us.api.konghq.com"
}

variable "state_dir" {
  description = "Folder outside the repo for Terraform state and the data plane certificate"
  type        = string
  default     = "C:/skylink-poc-state"
}

variable "control_plane_name" {
  type    = string
  default = "airline-poc"
}

provider "konnect" {
  personal_access_token = var.konnect_token
  server_url            = var.konnect_server_url
}

resource "konnect_gateway_control_plane" "airline" {
  name         = var.control_plane_name
  description  = "SkyLink Air POC: booking APIs and AI disruption assistant. Managed by Terraform; API config by decK from CI/CD."
  cluster_type = "CLUSTER_TYPE_CONTROL_PLANE"
  auth_type    = "pinned_client_certs"
  labels = {
    env       = "poc"
    usecase   = "airline"
    managedby = "terraform"
  }
}

# Data planes prove who they are with this certificate (pinned mTLS).
resource "tls_private_key" "dp" {
  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_self_signed_cert" "dp" {
  private_key_pem       = tls_private_key.dp.private_key_pem
  validity_period_hours = 24 * 365
  allowed_uses          = ["digital_signature", "key_encipherment", "client_auth"]
  subject {
    common_name = "kong-dp-airline-poc"
  }
}

resource "konnect_gateway_data_plane_client_certificate" "dp" {
  control_plane_id = konnect_gateway_control_plane.airline.id
  cert             = tls_self_signed_cert.dp.cert_pem
}

# Written next to the state, for terraform/platform to load into a Kubernetes secret.
resource "local_sensitive_file" "dp_cert" {
  filename = "${var.state_dir}/secrets/tls.crt"
  content  = tls_self_signed_cert.dp.cert_pem
}

resource "local_sensitive_file" "dp_key" {
  filename = "${var.state_dir}/secrets/tls.key"
  content  = tls_private_key.dp.private_key_pem
}

output "control_plane_id" {
  value = konnect_gateway_control_plane.airline.id
}

output "control_plane_name" {
  value = konnect_gateway_control_plane.airline.name
}

output "cluster_endpoint" {
  description = "Data plane -> control plane (cluster_control_plane in Helm values)"
  value       = trimprefix(konnect_gateway_control_plane.airline.config.control_plane_endpoint, "https://")
}

output "telemetry_endpoint" {
  value = trimprefix(konnect_gateway_control_plane.airline.config.telemetry_endpoint, "https://")
}

# ---------- Secrets: Konnect Config Store + vault ----------
# The Gemini key lives only in Konnect. Kong plugins refer to it as
#   {vault://skylink-vault/gemini-api-key}
# so it never appears in decK files, Git or the data plane's config dumps.
#   $env:TF_VAR_gemini_api_key = [Environment]::GetEnvironmentVariable("GEMINI_API_KEY","User")
variable "gemini_api_key" {
  description = "Google Gemini API key used by the ai-proxy-advanced plugin"
  type        = string
  sensitive   = true
}

resource "konnect_gateway_config_store" "secrets" {
  control_plane_id = konnect_gateway_control_plane.airline.id
  name             = "skylink-secrets"
}

resource "konnect_gateway_config_store_secret" "gemini" {
  control_plane_id = konnect_gateway_control_plane.airline.id
  config_store_id  = konnect_gateway_config_store.secrets.id
  key              = "gemini-api-key"
  value            = var.gemini_api_key
}

resource "konnect_gateway_vault" "konnect" {
  control_plane_id = konnect_gateway_control_plane.airline.id
  name             = "konnect"
  prefix           = "skylink-vault"
  description      = "Konnect Config Store for SkyLink POC secrets (managed by Terraform)"
  config           = jsonencode({ config_store_id = konnect_gateway_config_store.secrets.id })
}

output "gemini_key_reference" {
  value = "{vault://${konnect_gateway_vault.konnect.prefix}/${konnect_gateway_config_store_secret.gemini.key}}"
}

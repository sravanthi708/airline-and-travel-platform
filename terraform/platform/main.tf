# Kubernetes side of the POC: Kong data plane, Redis, Keycloak and the airline services.
# Run terraform/konnect first: this stack reads its state and data plane certificate.
#
#   terraform -chdir=terraform/platform init -backend-config="path=C:/skylink-poc-state/platform.tfstate"
#   terraform -chdir=terraform/platform apply

terraform {
  required_version = ">= 1.6"
  #   terraform init -backend-config="path=C:/skylink-poc-state/platform.tfstate"
  backend "local" {}
  required_providers {
    kubernetes = { source = "hashicorp/kubernetes", version = ">= 2.30" }
    helm       = { source = "hashicorp/helm", version = ">= 3.0" }
    random     = { source = "hashicorp/random", version = ">= 3.6" }
  }
}

variable "state_dir" {
  description = "Folder outside the repo for Terraform state and the data plane certificate"
  type        = string
  default     = "C:/skylink-poc-state"
}

variable "kube_context" {
  type    = string
  default = "docker-desktop"
}

variable "image_tag" {
  description = "Tag of the skylink/* service images (scripts/build-images.ps1)"
  type        = string
  default     = "0.2.2"
}

variable "kong_max_replicas" {
  description = "HPA ceiling for Kong. 2 fits an 8 GB laptop; use 3+ on a bigger machine."
  type        = number
  default     = 2
}

variable "kong_image_tag" {
  type    = string
  default = "3.13"
}

provider "kubernetes" {
  config_path    = "~/.kube/config"
  config_context = var.kube_context
}

provider "helm" {
  kubernetes = {
    config_path    = "~/.kube/config"
    config_context = var.kube_context
  }
}

data "terraform_remote_state" "konnect" {
  backend = "local"
  config = {
    path = "${var.state_dir}/konnect.tfstate"
  }
}

locals {
  konnect = data.terraform_remote_state.konnect.outputs
}

resource "kubernetes_namespace_v1" "ns" {
  for_each = toset(["kong", "airline", "keycloak"])
  metadata {
    name   = each.key
    labels = { "app.kubernetes.io/part-of" = "skylink-poc" }
  }
}

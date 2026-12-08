# Developer experience in Konnect: private, branded Dev Portal with the airline APIs
# (docs + Try it), linked to their gateway services, plus the Service Catalog.
#
# Runs after decK (it links each API to the gateway service decK created):
#   python scripts/build_kong_config.py
#   terraform -chdir=terraform/portal init -backend-config="path=C:/skylink-poc-state/portal.tfstate"
#   terraform -chdir=terraform/portal apply

terraform {
  required_version = ">= 1.6"
  backend "local" {}
  required_providers {
    konnect = { source = "kong/konnect", version = ">= 3.0" }
  }
}

variable "konnect_token" {
  type      = string
  sensitive = true
}

variable "konnect_server_url" {
  type    = string
  default = "https://us.api.konghq.com"
}

variable "state_dir" {
  type    = string
  default = "C:/skylink-poc-state"
}

variable "gateway_url" {
  description = "Public URL of the Kong proxy, used by the portal's Try it console"
  type        = string
  default     = "http://localhost"
}

provider "konnect" {
  personal_access_token = var.konnect_token
  server_url            = var.konnect_server_url
}

data "terraform_remote_state" "konnect" {
  backend = "local"
  config  = { path = "${var.state_dir}/konnect.tfstate" }
}

locals {
  control_plane_id = data.terraform_remote_state.konnect.outputs.control_plane_id
  # decK output: service IDs are stable (derived from the service names by openapi2kong).
  kong_services = { for s in try(yamldecode(file("${path.module}/../../build/kong.yaml")).services, []) : s.name => s.id if try(s.id, null) != null }

  # APIs offered to partners. The AI Gateway route is internal and not published.
  apis = {
    flight-search = { file = "flight-search.yaml", service = "skylink-flight-search-api", owner = "network-planning", tier = "gold" }
    bookings      = { file = "bookings.yaml", service = "skylink-bookings-api", owner = "reservations", tier = "platinum" }
    checkin       = { file = "checkin.yaml", service = "skylink-check-in-api", owner = "airport-ops", tier = "gold" }
    loyalty       = { file = "loyalty.yaml", service = "skylink-loyalty-api", owner = "loyalty", tier = "silver" }
  }

  # Portal copy of each spec: servers = the public gateway, plus the bearer-token scheme
  # (Keycloak access token), so Try it calls Kong exactly like a partner app would.
  specs = { for k, a in local.apis : k => yamldecode(file("${path.module}/../../openapi/${a.file}")) }
  portal_specs = { for k, s in local.specs : k => merge(s, {
    servers  = [{ url = var.gateway_url, description = "SkyLink API gateway (Kong)" }]
    security = [{ keycloakToken = [] }]
    components = merge(try(s.components, {}), {
      securitySchemes = {
        keycloakToken = {
          type         = "http"
          scheme       = "bearer"
          bearerFormat = "JWT"
          description  = "Access token from the SkyLink Keycloak (client credentials). See Getting started."
        }
      }
    })
  }) }
}

# ---------------- Dev Portal ----------------

resource "konnect_portal" "skylink" {
  name                      = "skylink-developer-portal"
  display_name              = "SkyLink Air Developers"
  description               = "Flight, booking, check-in and loyalty APIs for SkyLink Air partners."
  authentication_enabled    = true
  auto_approve_developers   = false # an admin approves every partner sign-up
  auto_approve_applications = false
  default_api_visibility    = "private" # APIs only for approved, signed-in developers
  default_page_visibility   = "private"
  rbac_enabled              = false
  force_destroy             = "true"
  labels                    = { env = "poc", managedby = "terraform" }
}

# Branding: replaces Konnect's placeholder "Company" logo. The PNGs are in assets/.
resource "konnect_portal_logo" "skylink" {
  portal_id = konnect_portal.skylink.id
  data      = "data:image/png;base64,${filebase64("${path.module}/assets/skylink-logo.png")}"
}

resource "konnect_portal_favicon" "skylink" {
  portal_id = konnect_portal.skylink.id
  data      = "data:image/png;base64,${filebase64("${path.module}/assets/skylink-favicon.png")}"
}

# No application auth strategy (default_application_auth_strategy_id stays unset) on
# purpose: a strategy makes Konnect add konnect-application-auth to the published
# services, which would reject the Keycloak consumers (mobile-app, ops-agent, partners)
# that are not portal applications. Partner credentials come from Keycloak through
# scripts/onboard_partner.py instead.

resource "konnect_portal_customization" "skylink" {
  portal_id = konnect_portal.skylink.id
  theme = {
    name          = "ocean"
    mode          = "light"
    border_radius = "soft"
    colors        = { primary = "#0B3D91" }
  }
  spec_renderer = {
    try_it_ui                = true
    try_it_insomnia          = true
    allow_custom_server_urls = true
    show_schemas             = true
    infinite_scroll          = true
    hide_internal            = true
    hide_deprecated          = false
  }
  menu = {
    main = [
      { path = "/apis", title = "APIs", visibility = "public", external = false },
      { path = "/getting-started", title = "Getting started", visibility = "public", external = false },
      { path = "/partner-onboarding", title = "Partner onboarding", visibility = "public", external = false },
    ]
    footer_sections = []
    footer_bottom = [
      { path = "/getting-started", title = "Support", visibility = "public", external = false },
    ]
  }
}

locals {
  pages = {
    home                 = { slug = "/", title = "SkyLink Air for partners", file = "home.md" }
    apis                 = { slug = "/apis", title = "APIs", file = "apis.md" }
    "getting-started"    = { slug = "/getting-started", title = "Getting started", file = "getting-started.md" }
    "partner-onboarding" = { slug = "/partner-onboarding", title = "Partner onboarding", file = "partner-onboarding.md" }
  }
}

# Pages are public (anyone can read how to get access); the API reference is private.
resource "konnect_portal_page" "page" {
  for_each   = local.pages
  portal_id  = konnect_portal.skylink.id
  slug       = each.value.slug
  title      = each.value.title
  content    = replace(file("${path.module}/pages/${each.value.file}"), "\r", "") # same text from LF or CRLF checkouts
  visibility = "public"
  status     = "published"
}

resource "konnect_api" "api" {
  for_each     = local.apis
  name         = local.specs[each.key].info.title
  slug         = each.key
  version      = local.specs[each.key].info.version
  description  = local.specs[each.key].info.description
  spec_content = jsonencode(local.portal_specs[each.key])
  labels       = { owner = each.value.owner, tier = each.value.tier, managedby = "terraform" }
}

# Links the API to the Kong service that serves it (shown in the portal and in Konnect).
resource "konnect_api_implementation" "api" {
  for_each = local.apis
  api_id   = konnect_api.api[each.key].id
  service_reference = {
    service = {
      control_plane_id = local.control_plane_id
      id               = local.kong_services[each.value.service]
    }
  }
}

resource "konnect_api_publication" "api" {
  for_each   = local.apis
  portal_id  = konnect_portal.skylink.id
  api_id     = konnect_api.api[each.key].id
  visibility = "private"
  spec_renderer = {
    try_it_ui = true
  }
  depends_on = [konnect_api_implementation.api]
}

# ---------------- Self-service apps: API keys issued by the portal ----------------
#
# Developers create an application in the portal and request access to this API; a SkyLink
# admin approves the registration in Konnect (auto approval is off); the application then
# gets an API key from the portal. Konnect adds konnect-application-auth to the Kong service
# behind this API (kong/portal-apps.yaml, route /portal) and syncs the keys to the data planes.
#
# Only this API uses the strategy. The four OIDC APIs above keep Keycloak tokens: they are
# separate Kong services, and the portal default strategy stays unset.

resource "konnect_application_auth_strategy" "api_key" {
  key_auth = {
    name          = "skylink-portal-api-key"
    display_name  = "API key (header apikey)"
    strategy_type = "key_auth"
    configs = {
      key_auth = { key_names = ["apikey"] }
    }
    labels = { managedby = "terraform" }
  }
}

locals {
  app_spec = merge(local.specs["flight-search"], {
    info = merge(local.specs["flight-search"].info, {
      title       = "Flight Status for Partner Apps"
      description = "Flight search, live status and disruptions for applications registered in this portal. Create an application, request access, and call the API with your key in the apikey header."
    })
    servers  = [{ url = "${var.gateway_url}/portal", description = "SkyLink API gateway (Kong), self-service route" }]
    security = [{ portalApiKey = [] }]
    components = merge(try(local.specs["flight-search"].components, {}), {
      securitySchemes = {
        portalApiKey = {
          type        = "apiKey"
          in          = "header"
          name        = "apikey"
          description = "Key of your portal application (My Apps)."
        }
      }
    })
  })
}

resource "konnect_api" "flight_status_apps" {
  name         = local.app_spec.info.title
  slug         = "flight-status-apps"
  version      = local.app_spec.info.version
  description  = local.app_spec.info.description
  spec_content = jsonencode(local.app_spec)
  labels       = { owner = "network-planning", tier = "self-service", managedby = "terraform" }
}

resource "konnect_api_implementation" "flight_status_apps" {
  api_id = konnect_api.flight_status_apps.id
  service_reference = {
    service = {
      control_plane_id = local.control_plane_id
      # Fallback = the id pinned in kong/portal-apps.yaml (CI validates without build/kong.yaml).
      id = lookup(local.kong_services, "skylink-portal-flight-status", "39843188-f16c-4f56-8e33-571c3b8fcc0d")
    }
  }
}

resource "konnect_api_publication" "flight_status_apps" {
  portal_id                  = konnect_portal.skylink.id
  api_id                     = konnect_api.flight_status_apps.id
  visibility                 = "private"
  auth_strategy_ids          = [konnect_application_auth_strategy.api_key.id]
  auto_approve_registrations = false # an admin approves each application's access
  spec_renderer = {
    try_it_ui = true
  }
  depends_on = [konnect_api_implementation.flight_status_apps]
}

# ---------------- Service Catalog ----------------

locals {
  catalog = {
    "skylink-flight-search"        = { display = "Flight Search", owner = "network-planning", tier = "gold", desc = "Flight search, live status and current disruptions. Cached at the gateway (Redis)." }
    "skylink-bookings"             = { display = "Bookings", owner = "reservations", tier = "platinum", desc = "Get, create and rebook bookings. v1 stable, v2 in canary (10%)." }
    "skylink-check-in"             = { display = "Check-in", owner = "airport-ops", tier = "gold", desc = "Online check-in and boarding passes. Depends on Bookings." }
    "skylink-loyalty"              = { display = "Loyalty", owner = "loyalty", tier = "silver", desc = "Points balance and history. No backend yet: mocked by Kong from the OpenAPI spec." }
    "skylink-disruption-assistant" = { display = "Disruption Assistant", owner = "digital-care", tier = "gold", desc = "AI assistant for delays and cancellations. Calls Gemini only through Kong AI Gateway." }
    "skylink-ai-gateway"           = { display = "AI Gateway (Gemini)", owner = "platform", tier = "platinum", desc = "Governed LLM access: OIDC, prompt guard, semantic cache, token budgets, vault-stored key." }
  }
}

resource "konnect_catalog_service" "svc" {
  for_each     = local.catalog
  name         = each.key
  display_name = each.value.display
  description  = each.value.desc
  labels       = { owner = each.value.owner, tier = each.value.tier, env = "poc", domain = "airline" }
}

output "portal_url" {
  value = "https://${konnect_portal.skylink.default_domain}"
}

output "portal_id" {
  value = konnect_portal.skylink.id
}

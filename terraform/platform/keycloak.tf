# Keycloak: OAuth 2.0 / OIDC server for API consumers (client-credentials flow).
# Realm "skylink" is generated here and imported at start-up.

locals {
  keycloak_port = 8180
  # Fixed issuer: tokens fetched via localhost still carry this issuer, which Kong
  # can reach from inside the cluster for discovery and JWKS.
  keycloak_url = "http://keycloak.keycloak.svc.cluster.local:${local.keycloak_port}"

  api_scopes = ["flights", "bookings", "checkin", "loyalty", "assistant", "ai", "mcp"]

  keycloak_clients = {
    "mobile-app"     = { name = "SkyLink mobile app", scopes = ["flights", "bookings", "checkin", "loyalty"] }
    "travel-partner" = { name = "Sample travel partner", scopes = ["flights", "bookings", "loyalty"] }
    "ops-agent"      = { name = "Airport and contact-centre agents", scopes = ["flights", "bookings", "checkin", "loyalty", "assistant"] }
    # The disruption assistant itself: the only client allowed to call the AI Gateway routes.
    # As an agent it also uses the airline MCP server, whose tool calls go through the
    # flights and bookings routes.
    "assistant-service" = { name = "Disruption assistant (Kong AI Gateway + MCP tools)", scopes = ["ai", "mcp", "flights", "bookings"] }
    # An AI agent using the airline MCP server (kong/mcp.yaml). Its tool calls go back through
    # the flights and bookings routes, so it also needs those scopes.
    "airline-agent" = { name = "Airline AI agent (calls the Kong MCP server)", scopes = ["mcp", "flights", "bookings"] }
  }
}

resource "random_password" "client_secret" {
  for_each = local.keycloak_clients
  length   = 32
  special  = false
}

resource "random_password" "keycloak_admin" {
  length  = 20
  special = false
}

locals {
  realm = {
    realm               = "skylink"
    displayName         = "SkyLink Air (POC)"
    enabled             = true
    accessTokenLifespan = 300
    clientScopes = [for s in local.api_scopes : {
      name     = s
      protocol = "openid-connect"
      attributes = {
        "include.in.token.scope"    = "true"
        "display.on.consent.screen" = "false"
      }
    }]
    clients = [for id, c in local.keycloak_clients : {
      clientId                  = id
      name                      = c.name
      enabled                   = true
      protocol                  = "openid-connect"
      publicClient              = false
      clientAuthenticatorType   = "client-secret"
      secret                    = random_password.client_secret[id].result
      serviceAccountsEnabled    = true
      standardFlowEnabled       = false
      directAccessGrantsEnabled = false
      defaultClientScopes       = c.scopes
      optionalClientScopes      = []
    }]
  }
}

resource "kubernetes_secret_v1" "realm" {
  metadata {
    name      = "skylink-realm"
    namespace = kubernetes_namespace_v1.ns["keycloak"].metadata[0].name
  }
  data = { "skylink-realm.json" = jsonencode(local.realm) }
}

resource "kubernetes_secret_v1" "keycloak_admin" {
  metadata {
    name      = "keycloak-admin"
    namespace = kubernetes_namespace_v1.ns["keycloak"].metadata[0].name
  }
  data = {
    username = "admin"
    password = random_password.keycloak_admin.result
  }
}

resource "kubernetes_deployment_v1" "keycloak" {
  metadata {
    name      = "keycloak"
    namespace = kubernetes_namespace_v1.ns["keycloak"].metadata[0].name
    labels    = { app = "keycloak" }
  }
  spec {
    replicas = 1
    selector { match_labels = { app = "keycloak" } }
    template {
      metadata {
        labels = { app = "keycloak" }
        # Restart Keycloak when the realm changes, so it re-imports.
        annotations = { "skylink/realm-hash" = sha1(jsonencode(local.realm)) }
      }
      spec {
        container {
          name  = "keycloak"
          image = "quay.io/keycloak/keycloak:26.0"
          args  = ["start-dev", "--import-realm", "--http-port=8080"]

          env {
            name  = "KC_HOSTNAME"
            value = local.keycloak_url
          }
          env {
            name  = "KC_HOSTNAME_ADMIN"
            value = "http://localhost:${local.keycloak_port}"
          }
          env {
            name  = "KC_HEALTH_ENABLED"
            value = "true"
          }
          env {
            name = "JAVA_OPTS_KC_HEAP"
            # Heap ≈ 45% of the limit, leaving room for metaspace and threads (was OOMKilled at 60% of 768Mi).
            value = "-XX:MaxRAMPercentage=45 -XX:InitialRAMPercentage=20"
          }
          env {
            name = "KC_BOOTSTRAP_ADMIN_USERNAME"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.keycloak_admin.metadata[0].name
                key  = "username"
              }
            }
          }
          env {
            name = "KC_BOOTSTRAP_ADMIN_PASSWORD"
            value_from {
              secret_key_ref {
                name = kubernetes_secret_v1.keycloak_admin.metadata[0].name
                key  = "password"
              }
            }
          }

          port { container_port = 8080 }
          port { container_port = 9000 }

          volume_mount {
            name       = "realm"
            mount_path = "/opt/keycloak/data/import"
            read_only  = true
          }

          resources {
            requests = { cpu = "100m", memory = "512Mi" }
            limits   = { memory = "1Gi" }
          }
          readiness_probe {
            http_get {
              path = "/health/ready"
              port = 9000
            }
            initial_delay_seconds = 20
            period_seconds        = 10
            failure_threshold     = 30
          }
        }
        volume {
          name = "realm"
          secret { secret_name = kubernetes_secret_v1.realm.metadata[0].name }
        }
      }
    }
  }
}

# LoadBalancer on Docker Desktop = reachable at http://localhost:8180 from the laptop.
resource "kubernetes_service_v1" "keycloak" {
  metadata {
    name      = "keycloak"
    namespace = kubernetes_namespace_v1.ns["keycloak"].metadata[0].name
  }
  spec {
    type     = "LoadBalancer"
    selector = { app = "keycloak" }
    port {
      name        = "http"
      port        = local.keycloak_port
      target_port = 8080
    }
  }
}

output "keycloak_issuer" {
  value = "${local.keycloak_url}/realms/skylink"
}

output "keycloak_token_url_from_laptop" {
  value = "http://localhost:${local.keycloak_port}/realms/skylink/protocol/openid-connect/token"
}

output "keycloak_admin_password" {
  value     = random_password.keycloak_admin.result
  sensitive = true
}

output "client_secrets" {
  value     = { for id, _ in local.keycloak_clients : id => random_password.client_secret[id].result }
  sensitive = true
}

# The assistant's own client secret, in its namespace.
resource "kubernetes_secret_v1" "assistant_oidc" {
  metadata {
    name      = "assistant-oidc"
    namespace = kubernetes_namespace_v1.ns["airline"].metadata[0].name
  }
  data = { client_secret = random_password.client_secret["assistant-service"].result }
}

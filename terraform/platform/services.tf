# The airline services. ClusterIP only: the one way in from outside is Kong.

locals {
  airline_services = {
    "flight-search" = { image = "flight-search", env = {} }
    "bookings-v1"   = { image = "bookings", env = { SERVICE_VERSION = "v1" } }
    "bookings-v2"   = { image = "bookings", env = { SERVICE_VERSION = "v2" } }
    "checkin"       = { image = "checkin", env = { BOOKINGS_URL = "http://bookings-v1:8000" } }
    "assistant" = { image = "assistant", env = {
      FLIGHTS_URL    = "http://flight-search:8000"
      BOOKINGS_URL   = "http://bookings-v1:8000"
      AI_GATEWAY_URL = "http://kong-proxy.kong.svc.cluster.local/ai/disruption/chat"
      # Agent mode: LLM route without semantic cache, and the airline MCP server (both Kong).
      AI_AGENT_URL = "http://kong-proxy.kong.svc.cluster.local/ai/disruption/agent"
      MCP_URL      = "http://kong-proxy.kong.svc.cluster.local/mcp/airline"
      AI_TOKEN_URL = "${local.keycloak_url}/realms/skylink/protocol/openid-connect/token"
      AI_CLIENT_ID = "assistant-service"
    } }
  }
}

resource "kubernetes_deployment_v1" "svc" {
  for_each = local.airline_services

  metadata {
    name      = each.key
    namespace = kubernetes_namespace_v1.ns["airline"].metadata[0].name
    labels    = { app = each.key }
  }
  spec {
    replicas = 1
    selector { match_labels = { app = each.key } }
    template {
      metadata { labels = { app = each.key } }
      spec {
        container {
          name = each.key
          # Golden image pinned by digest when the pipeline verified one; local dev image otherwise.
          image             = lookup(var.image_refs, each.value.image, "skylink/${each.value.image}:${var.image_tag}")
          image_pull_policy = "IfNotPresent"
          port { container_port = 8000 }

          dynamic "env" {
            for_each = each.value.env
            content {
              name  = env.key
              value = env.value
            }
          }

          dynamic "env" {
            for_each = each.key == "assistant" ? [1] : []
            content {
              name = "AI_CLIENT_SECRET"
              value_from {
                secret_key_ref {
                  name = kubernetes_secret_v1.assistant_oidc.metadata[0].name
                  key  = "client_secret"
                }
              }
            }
          }

          resources {
            requests = { cpu = "20m", memory = "64Mi" }
            limits   = { memory = "128Mi" }
          }
          readiness_probe {
            http_get {
              path = "/health"
              port = 8000
            }
            period_seconds  = 10
            timeout_seconds = 3
          }
          liveness_probe {
            http_get {
              path = "/health"
              port = 8000
            }
            initial_delay_seconds = 10
            period_seconds        = 20
            timeout_seconds       = 5
            failure_threshold     = 5
          }
        }
      }
    }
  }
}

resource "kubernetes_service_v1" "svc" {
  for_each = local.airline_services

  metadata {
    name      = each.key
    namespace = kubernetes_namespace_v1.ns["airline"].metadata[0].name
  }
  spec {
    selector = { app = each.key }
    port {
      port        = 8000
      target_port = 8000
    }
  }
}

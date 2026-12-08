# Observability, all in the "monitoring" namespace:
#   Prometheus  scrapes Kong's prometheus plugin (status port 8100) on every Kong pod
#   Loki + Alloy  collect the pod logs (Kong JSON access/AI logs, airline services, Keycloak)
#   Grafana     dashboards: SkyLink overview (ours) + the official Kong dashboard
# Sized for a laptop: no node-exporter, no kube-state-metrics, no Alertmanager.

locals {
  mon_ns = "monitoring"
}

resource "kubernetes_namespace_v1" "monitoring" {
  metadata {
    name   = local.mon_ns
    labels = { "app.kubernetes.io/part-of" = "skylink-poc" }
  }
}

resource "helm_release" "prometheus" {
  name       = "prometheus"
  namespace  = kubernetes_namespace_v1.monitoring.metadata[0].name
  repository = "https://prometheus-community.github.io/helm-charts"
  chart      = "prometheus"
  version    = "31.0.2"
  timeout    = 600

  values = [yamlencode({
    alertmanager               = { enabled = false }
    "prometheus-pushgateway"   = { enabled = false }
    "prometheus-node-exporter" = { enabled = false }
    "kube-state-metrics"       = { enabled = false }
    configmapReload            = { prometheus = { enabled = false } }
    server = {
      global           = { scrape_interval = "15s", evaluation_interval = "15s" }
      retention        = "1d"
      persistentVolume = { enabled = false }
      service          = { type = "LoadBalancer", servicePort = 9090 }
      resources        = { requests = { cpu = "50m", memory = "200Mi" }, limits = { memory = "512Mi" } }
    }
    # Scrape only what the dashboards use: Kong's prometheus plugin on each Kong pod
    # (pods annotated prometheus.io/scrape in kong.tf). The chart's default Kubernetes
    # jobs (API server, kubelets, cAdvisor, ...) are off: they cost memory and CPU.
    scrapeConfigs = {
      "kubernetes-api-servers"            = { enabled = false }
      "kubernetes-nodes"                  = { enabled = false }
      "kubernetes-nodes-cadvisor"         = { enabled = false }
      "kubernetes-service-endpoints"      = { enabled = false }
      "kubernetes-service-endpoints-slow" = { enabled = false }
      "prometheus-pushgateway"            = { enabled = false }
      "kubernetes-services"               = { enabled = false }
      "kubernetes-pods"                   = { enabled = false }
      "kubernetes-pods-slow"              = { enabled = false }
      kong = {
        kubernetes_sd_configs = [{ role = "pod", namespaces = { names = ["kong"] } }]
        relabel_configs = [
          { source_labels = ["__meta_kubernetes_pod_annotation_prometheus_io_scrape"], action = "keep", regex = "true" },
          { source_labels = ["__meta_kubernetes_pod_container_port_number"], action = "keep", regex = "8100" },
          { source_labels = ["__meta_kubernetes_pod_name"], target_label = "pod" },
        ]
      }
    }
    # Rules show under Alerts in the Prometheus UI.
    serverFiles = {
      "alerting_rules.yml" = {
        groups = [{
          name = "skylink-kong"
          rules = [
            {
              alert       = "KongDataPlaneDisconnected"
              expr        = "sum(kong_control_plane_connected) < 2"
              for         = "2m"
              labels      = { severity = "critical" }
              annotations = { summary = "Fewer than 2 Kong data planes are connected to Konnect" }
            },
            {
              alert       = "KongHigh5xxRate"
              expr        = "sum(rate(kong_http_requests_total{code=~\"5..\"}[5m])) / clamp_min(sum(rate(kong_http_requests_total[5m])), 1e-9) > 0.05"
              for         = "5m"
              labels      = { severity = "warning" }
              annotations = { summary = "More than 5% of API calls fail with 5xx" }
            },
            {
              alert       = "ConsumerRateLimited"
              expr        = "sum by (consumer) (rate(kong_http_requests_total{code=\"429\"}[5m])) > 0"
              for         = "1m"
              labels      = { severity = "info" }
              annotations = { summary = "Consumer {{ $labels.consumer }} is being rate limited" }
            },
            {
              alert       = "AITokenUsageHigh"
              expr        = "sum by (consumer) (increase(kong_ai_llm_tokens_total{token_type=\"total_tokens\"}[1h])) > 15000"
              labels      = { severity = "warning" }
              annotations = { summary = "{{ $labels.consumer }} used over 75% of its hourly LLM token budget" }
            },
          ]
        }]
      }
    }
  })]
}

resource "helm_release" "loki" {
  name       = "loki"
  namespace  = kubernetes_namespace_v1.monitoring.metadata[0].name
  repository = "https://grafana.github.io/helm-charts"
  chart      = "loki"
  version    = "7.7.0"
  timeout    = 600

  values = [yamlencode({
    deploymentMode = "SingleBinary"
    loki = {
      auth_enabled = false
      commonConfig = { replication_factor = 1 }
      storage      = { type = "filesystem" }
      schemaConfig = {
        configs = [{
          from  = "2024-01-01", store = "tsdb", object_store = "filesystem", schema = "v13"
          index = { prefix = "loki_index_", period = "24h" }
        }]
      }
      limits_config = { retention_period = "72h", allow_structured_metadata = true }
      compactor     = { retention_enabled = true, delete_request_store = "filesystem" }
    }
    singleBinary = {
      replicas    = 1
      persistence = { enabled = true, size = "2Gi" }
      resources   = { requests = { cpu = "50m", memory = "128Mi" }, limits = { memory = "384Mi" } }
    }
    backend      = { replicas = 0 }
    read         = { replicas = 0 }
    write        = { replicas = 0 }
    chunksCache  = { enabled = false }
    resultsCache = { enabled = false }
    gateway      = { enabled = false }
    lokiCanary   = { enabled = false }
    test         = { enabled = false }
    minio        = { enabled = false }
  })]
}

# Alloy reads pod logs through the Kubernetes API (no host mounts needed on Docker Desktop).
resource "helm_release" "alloy" {
  name       = "alloy"
  namespace  = kubernetes_namespace_v1.monitoring.metadata[0].name
  repository = "https://grafana.github.io/helm-charts"
  chart      = "alloy"
  version    = "1.16.0"

  values = [yamlencode({
    controller = { type = "deployment", replicas = 1 }
    alloy = {
      mounts    = { varlog = false, dockercontainers = false }
      resources = { requests = { cpu = "20m", memory = "64Mi" }, limits = { memory = "200Mi" } }
      configMap = {
        content = replace(<<-EOT
          discovery.kubernetes "pods" {
            role = "pod"
            namespaces {
              names = ["edge", "kong", "airline", "keycloak"]
            }
          }

          discovery.relabel "pods" {
            targets = discovery.kubernetes.pods.targets
            rule {
              source_labels = ["__meta_kubernetes_namespace"]
              target_label  = "namespace"
            }
            rule {
              source_labels = ["__meta_kubernetes_pod_name"]
              target_label  = "pod"
            }
            rule {
              source_labels = ["__meta_kubernetes_pod_container_name"]
              target_label  = "container"
            }
            rule {
              source_labels = ["__meta_kubernetes_pod_label_app_kubernetes_io_name", "__meta_kubernetes_pod_label_app"]
              separator     = ""
              target_label  = "app"
            }
          }

          loki.source.kubernetes "pods" {
            targets    = discovery.relabel.pods.output
            forward_to = [loki.write.default.receiver]
          }

          loki.write "default" {
            endpoint {
              url = "http://loki.${local.mon_ns}.svc.cluster.local:3100/loki/api/v1/push"
            }
          }
        EOT
        , "\r", "") # same config whether git checked out LF or CRLF
      }
    }
  })]

  depends_on = [helm_release.loki]
}

resource "random_password" "grafana_admin" {
  length  = 20
  special = false
}

resource "kubernetes_config_map_v1" "grafana_dashboards" {
  metadata {
    name      = "skylink-dashboards"
    namespace = kubernetes_namespace_v1.monitoring.metadata[0].name
  }
  data = {
    "skylink-overview.json" = file("${path.module}/dashboards/skylink-overview.json")
  }
}

resource "helm_release" "grafana" {
  name       = "grafana"
  namespace  = kubernetes_namespace_v1.monitoring.metadata[0].name
  repository = "https://grafana.github.io/helm-charts"
  chart      = "grafana"
  version    = "10.5.15"
  timeout    = 600

  values = [yamlencode({
    adminUser     = "admin"
    adminPassword = random_password.grafana_admin.result
    service       = { type = "LoadBalancer", port = 3000 }
    resources     = { requests = { cpu = "50m", memory = "128Mi" }, limits = { memory = "256Mi" } }
    persistence   = { enabled = false }
    # First start runs database migrations, which is slow on a busy laptop.
    livenessProbe  = { httpGet = { path = "/api/health", port = 3000 }, initialDelaySeconds = 180, timeoutSeconds = 10, failureThreshold = 10 }
    readinessProbe = { httpGet = { path = "/api/health", port = 3000 }, timeoutSeconds = 5 }
    # Read-only access without a login, for the demo. Editing needs the admin login.
    "grafana.ini" = {
      "auth.anonymous" = { enabled = true, org_role = "Viewer" }
      dashboards       = { default_home_dashboard_path = "/var/lib/grafana/dashboards/skylink/skylink-overview.json" }
    }
    datasources = {
      "datasources.yaml" = {
        apiVersion = 1
        datasources = [
          { name = "Prometheus", uid = "prometheus", type = "prometheus", isDefault = true, access = "proxy",
          url = "http://prometheus-server.${local.mon_ns}.svc.cluster.local:9090" },
          { name = "Loki", uid = "loki", type = "loki", access = "proxy",
          url = "http://loki.${local.mon_ns}.svc.cluster.local:3100" },
        ]
      }
    }
    dashboardProviders = {
      "dashboardproviders.yaml" = {
        apiVersion = 1
        providers = [
          { name = "skylink", folder = "SkyLink", type = "file", options = { path = "/var/lib/grafana/dashboards/skylink" } },
          { name = "kong", folder = "Kong", type = "file", options = { path = "/var/lib/grafana/dashboards/kong" } },
        ]
      }
    }
    dashboardsConfigMaps = { skylink = kubernetes_config_map_v1.grafana_dashboards.metadata[0].name }
    dashboards = {
      # Kong's official dashboard from grafana.com
      kong = { kong-official = { gnetId = 7424, revision = 11, datasource = "Prometheus" } }
    }
  })]

  depends_on = [helm_release.prometheus, helm_release.loki]
}

output "grafana_url" {
  value = "http://localhost:3000  (anonymous read-only; admin password: terraform output -raw grafana_admin_password)"
}

output "grafana_admin_password" {
  value     = random_password.grafana_admin.result
  sensitive = true
}

output "prometheus_url" {
  value = "http://localhost:9090"
}

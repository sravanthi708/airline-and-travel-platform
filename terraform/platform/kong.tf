# Kong Gateway data plane (hybrid mode), connected to the Konnect control plane.

resource "kubernetes_secret_v1" "kong_cluster_cert" {
  metadata {
    name      = "kong-cluster-cert"
    namespace = kubernetes_namespace_v1.ns["kong"].metadata[0].name
  }
  type = "kubernetes.io/tls"
  data = {
    "tls.crt" = file("${var.state_dir}/secrets/tls.crt")
    "tls.key" = file("${var.state_dir}/secrets/tls.key")
  }
}

# Needed by the HorizontalPodAutoscaler. Docker Desktop's kubelet uses a self-signed cert.
resource "helm_release" "metrics_server" {
  name       = "metrics-server"
  namespace  = "kube-system"
  repository = "https://kubernetes-sigs.github.io/metrics-server/"
  chart      = "metrics-server"
  # Only the HPA needs it, so do not block the apply on a slow image download.
  wait = false
  values = [yamlencode({
    args      = ["--kubelet-insecure-tls"]
    resources = { requests = { cpu = "20m", memory = "48Mi" }, limits = { memory = "96Mi" } }
  })]
}

resource "helm_release" "kong" {
  name       = "kong"
  namespace  = kubernetes_namespace_v1.ns["kong"].metadata[0].name
  repository = "https://charts.konghq.com"
  chart      = "kong"
  timeout    = 900 # first install downloads the Kong image

  values = [yamlencode({
    fullnameOverride = "kong"
    image            = { repository = "kong/kong-gateway", tag = var.kong_image_tag }
    replicaCount     = 2

    secretVolumes = [kubernetes_secret_v1.kong_cluster_cert.metadata[0].name]

    env = {
      role                          = "data_plane"
      database                      = "off"
      konnect_mode                  = "on"
      vitals                        = "off"
      cluster_mtls                  = "pki"
      cluster_control_plane         = "${local.konnect.cluster_endpoint}:443"
      cluster_server_name           = local.konnect.cluster_endpoint
      cluster_telemetry_endpoint    = "${local.konnect.telemetry_endpoint}:443"
      cluster_telemetry_server_name = local.konnect.telemetry_endpoint
      cluster_cert                  = "/etc/secrets/kong-cluster-cert/tls.crt"
      cluster_cert_key              = "/etc/secrets/kong-cluster-cert/tls.key"
      lua_ssl_trusted_certificate   = "system"
      nginx_worker_processes        = "1"
      # Smaller entity cache (default 128m): this POC has a few dozen entities.
      mem_cache_size = "64m"
      # The prometheus plugin and readiness probes use the status listener.
      status_listen = "0.0.0.0:8100"
      # NGINX (nginx.tf) sits in front: take the client IP from X-Forwarded-For when the
      # request comes from inside the cluster, so IP limits and logs see the real caller.
      trusted_ips       = "10.0.0.0/8"
      real_ip_header    = "X-Forwarded-For"
      real_ip_recursive = "on"
    }

    admin             = { enabled = false }
    manager           = { enabled = false }
    ingressController = { enabled = false, installCRDs = false }

    # Inside the cluster only: NGINX (nginx.tf) is the public entry point on localhost:80.
    proxy = {
      type = "ClusterIP"
      http = { enabled = true, servicePort = 80, containerPort = 8000 }
      tls  = { enabled = true, servicePort = 443, containerPort = 8443 }
    }

    status = { enabled = true, http = { enabled = true, containerPort = 8100 } }

    # Tolerate short stalls (laptop under memory pressure) instead of restarting Kong.
    livenessProbe = {
      httpGet             = { path = "/status", port = "status", scheme = "HTTP" }
      initialDelaySeconds = 30
      periodSeconds       = 15
      timeoutSeconds      = 10
      failureThreshold    = 6
    }
    readinessProbe = {
      httpGet          = { path = "/status/ready", port = "status", scheme = "HTTP" }
      periodSeconds    = 10
      timeoutSeconds   = 5
      failureThreshold = 3
    }

    # Prometheus (terraform/platform/monitoring.tf) scrapes the prometheus plugin here.
    podAnnotations = {
      "prometheus.io/scrape" = "true"
      "prometheus.io/port"   = "8100"
      "prometheus.io/path"   = "/metrics"
    }

    resources = {
      requests = { cpu = "100m", memory = "256Mi" }
      # Headroom for config reloads and laptop memory stalls: both pods were OOMKilled at 512Mi.
      limits = { memory = "768Mi" }
    }

    podDisruptionBudget = { enabled = true, minAvailable = 1 }

    autoscaling = {
      enabled     = true
      minReplicas = 2
      maxReplicas = var.kong_max_replicas
      # Scale up only on sustained load, not on start-up spikes.
      behavior = {
        scaleUp = { stabilizationWindowSeconds = 180 }
      }
      metrics = [{
        type     = "Resource"
        resource = { name = "cpu", target = { type = "Utilization", averageUtilization = 70 } }
      }]
    }

    # Spread the replicas if the cluster ever has more than one node.
    affinity = {
      podAntiAffinity = {
        preferredDuringSchedulingIgnoredDuringExecution = [{
          weight = 100
          podAffinityTerm = {
            topologyKey   = "kubernetes.io/hostname"
            labelSelector = { matchLabels = { "app.kubernetes.io/instance" = "kong" } }
          }
        }]
      }
    }
  })]

  depends_on = [helm_release.metrics_server]
}

# Redis Stack: shared rate-limit counters and caches for both Kong replicas,
# plus vector search for the AI semantic cache.
resource "kubernetes_deployment_v1" "redis" {
  metadata {
    name      = "redis"
    namespace = kubernetes_namespace_v1.ns["kong"].metadata[0].name
    labels    = { app = "redis" }
  }
  spec {
    replicas = 1
    selector { match_labels = { app = "redis" } }
    template {
      metadata { labels = { app = "redis" } }
      spec {
        container {
          name  = "redis"
          image = "redis/redis-stack-server:7.4.0-v3"
          port { container_port = 6379 }
          resources {
            requests = { cpu = "50m", memory = "128Mi" }
            limits   = { memory = "256Mi" }
          }
          readiness_probe {
            exec { command = ["redis-cli", "ping"] }
            period_seconds = 10
          }
        }
      }
    }
  }
}

resource "kubernetes_service_v1" "redis" {
  metadata {
    name      = "redis"
    namespace = kubernetes_namespace_v1.ns["kong"].metadata[0].name
  }
  spec {
    selector = { app = "redis" }
    port {
      port        = 6379
      target_port = 6379
    }
  }
}

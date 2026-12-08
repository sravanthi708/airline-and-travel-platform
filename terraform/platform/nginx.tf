# Edge tier: NGINX reverse proxy in front of Kong.
#
#   client --> NGINX (namespace "edge", LoadBalancer http://localhost:80) --> Kong (ClusterIP) --> services
#
# NGINX is the only public entry point. It does the coarse, cheap work at the edge
# (connection and request-rate caps per client IP, body size limit, timeouts, edge
# access log); Kong keeps all API policy (OIDC, per-consumer limits, caching,
# transformations, canary, AI). NGINX forwards the client IP in X-Forwarded-For and
# Kong trusts it (trusted_ips / real_ip_header in kong.tf), so Kong's IP-based
# limits and logs still see the real client.

locals {
  edge_ns = "edge"
}

resource "kubernetes_namespace_v1" "edge" {
  metadata {
    name   = local.edge_ns
    labels = { "app.kubernetes.io/part-of" = "skylink-poc" }
  }
}

resource "kubernetes_config_map_v1" "nginx" {
  metadata {
    name      = "nginx-edge"
    namespace = kubernetes_namespace_v1.edge.metadata[0].name
  }
  data = {
    # replace(): identical config whether git checked the file out with LF or CRLF.
    "default.conf" = replace(<<-EOT
      # Coarse edge protection per client IP. Kong applies the real per-consumer limits.
      limit_req_zone  $binary_remote_addr zone=per_ip:10m rate=100r/s;
      limit_conn_zone $binary_remote_addr zone=conn_ip:10m;

      # Keep the caller's correlation id, or start one here so the NGINX and Kong log
      # lines of one request share the same id.
      map $http_x_correlation_id $correlation_id {
        ""      $request_id;
        default $http_x_correlation_id;
      }

      log_format edge_json escape=json '{"time":"$time_iso8601","edge":"nginx",'
        '"client_ip":"$remote_addr","method":"$request_method","uri":"$uri",'
        '"status":$status,"bytes":$body_bytes_sent,"request_time":$request_time,'
        '"upstream_time":"$upstream_response_time","correlation_id":"$correlation_id",'
        '"user_agent":"$http_user_agent"}';

      upstream kong {
        server kong-proxy.kong.svc.cluster.local:80;
        keepalive 16;
      }

      server {
        listen 8080;
        server_tokens off;
        access_log /dev/stdout edge_json;

        client_max_body_size 1m;
        limit_req  zone=per_ip burst=200 nodelay;
        limit_conn conn_ip 50;
        limit_req_status  429;
        limit_conn_status 429;

        # Probe for Kubernetes; never forwarded to Kong.
        location = /healthz {
          access_log off;
          return 200 "ok\n";
        }

        location / {
          proxy_pass http://kong;
          proxy_http_version 1.1;
          proxy_set_header Connection "";
          proxy_set_header Host              $host;
          proxy_set_header X-Real-IP         $remote_addr;
          proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
          proxy_set_header X-Forwarded-Proto $scheme;
          proxy_set_header X-Correlation-ID  $correlation_id;
          proxy_connect_timeout 5s;
          # The AI route waits for Gemini: allow more than the assistant's 60 s timeout.
          proxy_read_timeout 90s;
          proxy_send_timeout 30s;
          # Retry on the other Kong replica only if the connection could not be made.
          proxy_next_upstream error timeout;
          proxy_next_upstream_tries 2;
          add_header X-Edge "nginx" always;
        }
      }
    EOT
    , "\r", "")
  }
}

resource "kubernetes_deployment_v1" "nginx" {
  metadata {
    name      = "nginx-edge"
    namespace = kubernetes_namespace_v1.edge.metadata[0].name
    labels    = { app = "nginx-edge" }
  }
  spec {
    replicas = 2 # no single point of failure in front of the two Kong data planes
    selector {
      match_labels = { app = "nginx-edge" }
    }
    template {
      metadata {
        labels = { app = "nginx-edge" }
        # Restart NGINX when its configuration changes.
        annotations = { "checksum/config" = sha256(kubernetes_config_map_v1.nginx.data["default.conf"]) }
      }
      spec {
        container {
          name  = "nginx"
          image = "nginxinc/nginx-unprivileged:1.27-alpine"
          port {
            container_port = 8080
          }
          volume_mount {
            name       = "conf"
            mount_path = "/etc/nginx/conf.d"
          }
          readiness_probe {
            http_get {
              path = "/healthz"
              port = 8080
            }
            period_seconds  = 10
            timeout_seconds = 3
          }
          liveness_probe {
            http_get {
              path = "/healthz"
              port = 8080
            }
            initial_delay_seconds = 10
            period_seconds        = 15
            timeout_seconds       = 5
            failure_threshold     = 5
          }
          resources {
            requests = { cpu = "10m", memory = "16Mi" }
            limits   = { memory = "64Mi" }
          }
        }
        volume {
          name = "conf"
          config_map {
            name = kubernetes_config_map_v1.nginx.metadata[0].name
          }
        }
      }
    }
  }
  # NGINX resolves kong-proxy when it starts.
  depends_on = [helm_release.kong]
}

resource "kubernetes_service_v1" "nginx" {
  metadata {
    name      = "nginx-edge"
    namespace = kubernetes_namespace_v1.edge.metadata[0].name
  }
  spec {
    type     = "LoadBalancer" # Docker Desktop publishes it on http://localhost:80
    selector = { app = "nginx-edge" }
    port {
      name        = "http"
      port        = 80
      target_port = 8080
    }
  }
  # Kong must give up localhost:80 (proxy service now ClusterIP) before NGINX can take it.
  depends_on = [helm_release.kong]
}

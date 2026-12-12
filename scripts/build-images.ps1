# Local development only: build the service images into the local Docker engine, which
# Docker Desktop Kubernetes uses directly. Deployments use the signed golden images from
# GHCR instead (.github/workflows/images.yml); to run these unsigned local images, apply
# terraform/platform with -var=image_policy_mode=Warn.
#   powershell -File scripts\build-images.ps1 [-Tag 0.1.0]
param([string]$Tag = "0.1.0")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$services = @{ "flight-search" = "flight_search"; "bookings" = "bookings"; "checkin" = "checkin"; "assistant" = "assistant" }
foreach ($name in $services.Keys) {
    Write-Host "== skylink/${name}:$Tag"
    docker build --quiet --build-arg "SERVICE=$($services[$name])" -t "skylink/${name}:$Tag" (Join-Path $root "services")
    if ($LASTEXITCODE -ne 0) { throw "build failed: $name" }
}

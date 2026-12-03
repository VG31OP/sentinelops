# SentinelOps

**Cloud Infrastructure Monitoring & Automated Incident Response Platform**

SentinelOps is a production-grade infrastructure monitoring and incident automation platform. A lightweight Go agent runs on monitored Linux servers, collects host and service health metrics, exports OpenTelemetry metrics, sends heartbeats to the Control Plane, detects incidents via Prometheus and Alertmanager, dispatches notifications, and executes strictly allowlisted recovery actions with full audit logging.

## Architecture Overview

```text
+-------------------------------------------------------------------+
|                      Monitored Linux Server                       |
|  +-----------------------+       +-----------------------------+  |
|  |   SentinelOps Agent   | ----> |  OpenTelemetry Collector    |  |
|  |  (Go, /proc + systemd)|       |  (OTLP/HTTP -> Prometheus)  |  |
|  +-----------------------+       +-----------------------------+  |
+-------------|-----------------------------------|-----------------+
              | HTTPS (Heartbeats / Actions)      | OTLP / Scrape
              v                                   v
+-------------------------------------------------------------------+
|                   SentinelOps Control Plane                       |
|  +-----------------------+       +-----------------------------+  |
|  |   Caddy (TLS / Proxy) | ----> |  FastAPI Control Plane API  |  |
|  +-----------------------+       +--------------|--------------+  |
|                                                 |                 |
|  +-----------------------+       +--------------v--------------+  |
|  | Prometheus & Alertmgr | ----> |         PostgreSQL          |  |
|  +-----------------------+       +-----------------------------+  |
|  +-----------------------+       +-----------------------------+  |
|  |   Grafana + Loki      |       |   Next.js Web Dashboard     |  |
|  +-----------------------+       +-----------------------------+  |
+-------------------------------------------------------------------+
```

## Implemented Components

- **Go Agent (`agent/`)**:
  - Linux `/proc/stat`, `/proc/meminfo`, `/proc/loadavg`, `statfs`, and `systemctl is-active` collectors.
  - OTLP/HTTP metrics exporter (`sentinelops.host.*`).
  - Bootstrap-token registration, bearer-token heartbeats, and strictly allowlisted recovery executor (`restart_service`, `reload_service`, `clear_tmp_cache`) with idempotency guard.
- **FastAPI Control Plane (`backend/`)**:
  - SQLAlchemy ORM (PostgreSQL in Docker / SQLite for local dev & tests).
  - JWT + PBKDF2-HMAC-SHA256 authentication with RBAC (`admin`, `operator`, `viewer`), sliding-window rate limiting, and structured JSON access logs.
  - Alertmanager webhook ingestion (`/api/v1/alerts/webhook`), offline agent detection, policy-driven recovery queueing, Telegram/Email notifications, CI/CD deployment tracking, and immutable audit logs.
- **Next.js TypeScript Dashboard (`frontend/`)**:
  - Consumes only the FastAPI Control Plane API.
  - Fleet health & metrics table, incident timeline (acknowledge/resolve), manual allowlisted recovery trigger, deployment history, and audit logs.
- **Infrastructure, Observability & Security**:
  - Full `docker-compose.yml` stack (PostgreSQL, FastAPI, Next.js, Caddy, OTel Collector, Prometheus, Alertmanager, Loki, Grafana).
  - Terraform AWS single-VM provisioning (`infrastructure/terraform/`).
  - PostgreSQL backup/restore scripts (`infrastructure/scripts/`).
  - GitHub Actions CI (`go vet`, `go test -race`, `ruff`, `pytest`, `tsc --noEmit`, `next build`, Trivy, Semgrep).

## Documentation

- [Architecture](docs/architecture.md)
- [Agent-to-Server Protocol](docs/protocol.md)
- [Deployment Guide](docs/deployment.md)
- [Security Model](docs/security.md)
- [Benchmarks & Targets](docs/benchmarks.md)

## Quick Start

### Run All Tests Locally

```bash
# Go Agent
cd agent && go vet ./... && go test -v ./...

# FastAPI Backend
cd backend && ruff check . && pytest -v

# Next.js Dashboard
cd frontend && npm install && npm run lint && npm run build
```

### Deploy Control Plane with Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

# SentinelOps Architecture

## 1. Design Principles

1. **Infrastructure First:** Metrics collection, alerting, and safe recovery operate independently of the UI.
2. **API-Centric Control Plane:** The Next.js dashboard consumes the FastAPI Control Plane API only—never connecting directly to PostgreSQL, Prometheus, or Alertmanager.
3. **Standard Telemetry:** Use OpenTelemetry and Prometheus conventions instead of custom metric formats.
4. **Least-Privilege Automation:** Automated recovery executes only strictly allowlisted actions (e.g., `restart_service` for approved systemd units). Arbitrary remote shell execution is explicitly prohibited.

## 2. Monitoring Data Path

```text
Linux Host + Go Agent
   │
   ├──(OTLP / Metrics)──▶ OpenTelemetry Collector ──▶ Prometheus ──▶ Alertmanager
   │                                                                     │
   └──(HTTPS JSON)──────▶ Caddy ──▶ SentinelOps FastAPI ◀──(Webhook)─────┘
                                           │
                                           ├──▶ PostgreSQL (State, Incidents, Audit Logs)
                                           ├──▶ Notifications (Telegram / Email)
                                           └──▶ Recovery Queue (Allowlisted Actions)
```

### Component Responsibilities

- **SentinelOps Agent (Go):**
  - Collects CPU, memory, disk, network, and systemd/HTTP service health at a 15-second interval.
  - Registers with the Control Plane using a bootstrap token and receives a scoped agent token.
  - Sends periodic heartbeats and polls for allowlisted recovery actions.
  - Exports host metrics to the OpenTelemetry Collector (or Prometheus scrape endpoint).
- **OpenTelemetry Collector:**
  - Receives OTLP metrics from agents, normalizes resource attributes (`host.id`, `host.name`), and exposes/writes them to Prometheus.
- **Prometheus & Alertmanager:**
  - Evaluates infrastructure and uptime alert rules (target detection latency: <30s).
  - Routes firing/resolved alerts to the SentinelOps API webhook (`/api/v1/alerts/webhook`).
- **SentinelOps Backend (FastAPI + PostgreSQL):**
  - Manages server inventory, agent authentication, heartbeat tracking, and offline detection.
  - Correlates Alertmanager webhooks into persistent incidents with full timelines.
  - Evaluates recovery policies and queues allowlisted actions for the agent.
  - Records every state transition and automated action in an immutable audit log.
- **Caddy:**
  - Terminates TLS (HTTPS) and routes traffic to the FastAPI backend and Next.js frontend.

## 3. Incident Lifecycle

1. **Detection:** Prometheus rule fires (e.g., `ServiceDown` or `HighCPUUsage`) and sends a webhook to Alertmanager -> FastAPI.
2. **Incident Creation:** FastAPI creates or updates an `Incident` record in PostgreSQL and dispatches a notification (Telegram/Email).
3. **Policy Evaluation:** If an automated recovery policy is enabled for the host/service, FastAPI queues an allowlisted `RecoveryAction` (e.g., `restart_service` for `nginx`).
4. **Execution & Verification:** The agent picks up the action on its next poll/heartbeat, validates it against its local allowlist, executes it, re-checks service health, and reports the result back to FastAPI.
5. **Resolution:** Once Prometheus/agent health checks confirm recovery, Alertmanager sends a `resolved` webhook and the incident timeline is closed.

# Agent-to-Server Communication Protocol (v1)

This document defines the HTTP/JSON control protocol between the **SentinelOps Go Agent** and the **SentinelOps Control Plane API**.

## 1. Transport & Authentication

- **Transport:** HTTPS (TLS 1.2+) via Caddy reverse proxy.
- **Content-Type:** `application/json`
- **Protocol Version:** `v1` (prefixed at `/api/v1`)
- **Authentication:**
  - **Registration:** Uses a short-lived bootstrap token (`X-Bootstrap-Token: <token>`).
  - **Operational Requests:** Uses the per-agent bearer token returned during registration (`Authorization: Bearer <agent_token>`), alongside `X-Agent-ID: <uuid>`.

---

## 2. Endpoints

### 2.1 Register Agent

`POST /api/v1/agents/register`

Registers a new Linux host and issues an `agent_id` and `agent_token`.

**Request:**
```json
{
  "hostname": "prod-web-01",
  "ip_address": "10.0.1.15",
  "os": "linux",
  "arch": "amd64",
  "agent_version": "0.1.0",
  "capabilities": ["metrics", "systemd_restart"]
}
```

**Response (`201 Created`):**
```json
{
  "agent_id": "550e8400-e29b-41d4-a716-446655440000",
  "agent_token": "sops_live_...",
  "heartbeat_interval_seconds": 15,
  "allowed_actions": ["restart_service", "reload_service"]
}
```

---

### 2.2 Agent Heartbeat

`POST /api/v1/agents/heartbeat`

Sent every `heartbeat_interval_seconds` (default: 15s). Reports agent liveness, summary host metrics, and monitored service states.

**Request:**
```json
{
  "agent_id": "550e8400-e29b-41d4-a716-446655440000",
  "timestamp": "2026-12-16T15:30:00Z",
  "uptime_seconds": 86400,
  "metrics": {
    "cpu_percent": 14.2,
    "memory_percent": 48.7,
    "disk_percent": 31.5,
    "load_1m": 0.42
  },
  "services": [
    {
      "name": "nginx",
      "status": "active",
      "healthy": true
    }
  ]
}
```

**Response (`200 OK`):**
```json
{
  "status": "ok",
  "server_time": "2026-12-16T15:30:01Z",
  "pending_actions": [
    {
      "action_id": "act_9f8e7d6c",
      "action_type": "restart_service",
      "target": "nginx",
      "timeout_seconds": 30,
      "issued_at": "2026-12-16T15:29:55Z"
    }
  ]
}
```

---

### 2.3 Report Recovery Action Result

`POST /api/v1/agents/{agent_id}/actions/{action_id}/result`

Sent immediately after the agent executes (or rejects) an allowlisted recovery action.

**Request:**
```json
{
  "status": "succeeded",
  "exit_code": 0,
  "message": "systemctl restart nginx completed; health check passed",
  "executed_at": "2026-12-16T15:30:04Z",
  "duration_ms": 1420
}
```

**Allowed `status` values:** `succeeded`, `failed`, `rejected`

**Response (`200 OK`):**
```json
{
  "recorded": true,
  "action_id": "act_9f8e7d6c"
}
```

---

## 3. Safety & Validation Rules

1. **Strict Allowlist:** `action_type` MUST be one of the predefined enum values (`restart_service`, `reload_service`, `clear_tmp_cache`). Unknown actions are rejected by both the API schema and the agent.
2. **Target Sanitization:** `target` (e.g., systemd unit name) must match `^[a-zA-Z0-9._@-]+$` and must appear in the agent's local configured allowlist.
3. **No Arbitrary Shell:** Neither the API nor the agent ever accepts or executes raw shell commands.
4. **Idempotency:** Each `action_id` is executed at most once by the agent.

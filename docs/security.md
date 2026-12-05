# Security Model

## Core Controls
1. **Transport Security:** All external agent-to-server traffic uses HTTPS via Caddy.
2. **Scoped Agent Credentials:** Bootstrap tokens are used only for initial registration; ongoing heartbeats use per-agent bearer tokens.
3. **Allowlisted Recovery Only:** Agents never expose an arbitrary shell. Recovery actions are strictly enumerated (`restart_service`, `reload_service`, `clear_tmp_cache`) and validated against both the API schema and the agent's local service allowlist.
4. **Static & Container Scanning:** CI runs Trivy (container/filesystem) and Semgrep (SAST) on every push and pull request.
5. **Audit Logging:** Every registration, alert state change, and recovery action is recorded with actor, timestamp, and outcome.

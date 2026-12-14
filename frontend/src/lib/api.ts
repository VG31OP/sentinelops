export interface OverviewStats {
  total_agents: number;
  online_agents: number;
  offline_agents: number;
  active_incidents: number;
  total_recoveries: number;
  successful_recoveries: number;
}

export interface AgentItem {
  id: string;
  hostname: string;
  ip_address: string;
  os: string;
  arch: string;
  agent_version: string;
  status: "online" | "offline" | string;
  registered_at: string;
  last_heartbeat_at: string | null;
  last_metrics: {
    cpu_percent: number;
    memory_percent: number;
    disk_percent: number;
    load_1m: number;
  } | null;
  last_services: Array<{ name: string; status: string; healthy: boolean }>;
}

export interface IncidentItem {
  id: string;
  agent_id: string | null;
  alert_name: string;
  title: string;
  severity: string;
  status: string;
  details: string;
  started_at: string;
  resolved_at: string | null;
}

export interface RecoveryActionItem {
  id: string;
  agent_id: string;
  incident_id: string | null;
  action_type: string;
  target: string;
  status: string;
  exit_code: number | null;
  message: string;
  issued_at: string;
  executed_at: string | null;
  duration_ms: number | null;
}

export interface AuditLogItem {
  id: string;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string;
  details: string;
  created_at: string;
}

export interface DeploymentItem {
  id: string;
  service: string;
  version: string;
  environment: string;
  status: string;
  commit_sha: string;
  triggered_by: string;
  created_at: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function apiFetch<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed with ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function login(email: string, password: string) {
  return apiFetch<{ access_token: string; role: string; email: string }>(
    "/api/v1/auth/login",
    "",
    { method: "POST", body: JSON.stringify({ email, password }) }
  );
}

export async function register(email: string, password: string) {
  return apiFetch<{ id: string; email: string; role: string }>(
    "/api/v1/auth/register",
    "",
    { method: "POST", body: JSON.stringify({ email, password, role: "admin" }) }
  );
}

export const getOverview = (t: string) => apiFetch<OverviewStats>("/api/v1/overview", t);
export const getAgents = (t: string) => apiFetch<AgentItem[]>("/api/v1/agents", t);
export const getIncidents = (t: string) => apiFetch<IncidentItem[]>("/api/v1/incidents", t);
export const getActions = (t: string) => apiFetch<RecoveryActionItem[]>("/api/v1/actions", t);
export const getAuditLogs = (t: string) => apiFetch<AuditLogItem[]>("/api/v1/audit-logs", t);
export const getDeployments = (t: string) => apiFetch<DeploymentItem[]>("/api/v1/deployments", t);

export const acknowledgeIncident = (t: string, id: string) =>
  apiFetch<IncidentItem>(`/api/v1/incidents/${id}/acknowledge`, t, { method: "POST" });

export const resolveIncident = (t: string, id: string) =>
  apiFetch<IncidentItem>(`/api/v1/incidents/${id}/resolve`, t, { method: "POST" });

export const triggerAllowlistedAction = (
  t: string,
  payload: { agent_id: string; action_type: "restart_service" | "reload_service" | "clear_tmp_cache"; target: string }
) =>
  apiFetch<RecoveryActionItem>("/api/v1/actions", t, {
    method: "POST",
    body: JSON.stringify(payload),
  });

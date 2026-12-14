"use client";

import { useCallback, useEffect, useState } from "react";
import {
  acknowledgeIncident,
  AgentItem,
  AuditLogItem,
  DeploymentItem,
  getActions,
  getAgents,
  getAuditLogs,
  getDeployments,
  getIncidents,
  getOverview,
  IncidentItem,
  login,
  OverviewStats,
  RecoveryActionItem,
  register,
  resolveIncident,
  triggerAllowlistedAction,
} from "@/lib/api";

type TabKey = "fleet" | "incidents" | "recovery" | "deployments" | "audit";

export default function DashboardPage() {
  const [token, setToken] = useState<string>("");
  const [userEmail, setUserEmail] = useState<string>("");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [emailInput, setEmailInput] = useState("");
  const [passwordInput, setPasswordInput] = useState("");
  const [error, setError] = useState<string>("");

  const [tab, setTab] = useState<TabKey>("fleet");
  const [overview, setOverview] = useState<OverviewStats | null>(null);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [incidents, setIncidents] = useState<IncidentItem[]>([]);
  const [actions, setActions] = useState<RecoveryActionItem[]>([]);
  const [deployments, setDeployments] = useState<DeploymentItem[]>([]);
  const [audits, setAudits] = useState<AuditLogItem[]>([]);

  const [actionAgentId, setActionAgentId] = useState("");
  const [actionType, setActionType] = useState<"restart_service" | "reload_service" | "clear_tmp_cache">("restart_service");
  const [actionTarget, setActionTarget] = useState("nginx");

  const refreshAll = useCallback(async (authToken: string) => {
    try {
      const [ov, ag, inc, act, dep, aud] = await Promise.all([
        getOverview(authToken),
        getAgents(authToken),
        getIncidents(authToken),
        getActions(authToken),
        getDeployments(authToken),
        getAuditLogs(authToken),
      ]);
      setOverview(ov);
      setAgents(ag);
      setIncidents(inc);
      setActions(act);
      setDeployments(dep);
      setAudits(aud);
      if (ag.length > 0 && !actionAgentId) {
        setActionAgentId(ag[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load data");
    }
  }, [actionAgentId]);

  useEffect(() => {
    if (!token) return;
    refreshAll(token);
    const timer = setInterval(() => refreshAll(token), 15000);
    return () => clearInterval(timer);
  }, [token, refreshAll]);

  async function handleAuthSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (authMode === "register") {
        await register(emailInput, passwordInput);
      }
      const res = await login(emailInput, passwordInput);
      setToken(res.access_token);
      setUserEmail(`${res.email} (${res.role})`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    }
  }

  async function handleTriggerAction(e: React.FormEvent) {
    e.preventDefault();
    if (!actionAgentId) return;
    setError("");
    try {
      await triggerAllowlistedAction(token, {
        agent_id: actionAgentId,
        action_type: actionType,
        target: actionTarget,
      });
      await refreshAll(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to queue action");
    }
  }

  if (!token) {
    return (
      <main className="container">
        <div className="card auth-box">
          <h1 style={{ marginBottom: 8 }}>SentinelOps Control Plane</h1>
          <p style={{ color: "var(--muted)", marginBottom: 16, fontSize: 14 }}>
            Sign in to monitor Linux hosts, incidents, and allowlisted recovery actions.
          </p>
          {error && <p style={{ color: "var(--danger)", marginBottom: 12, fontSize: 13 }}>{error}</p>}
          <form onSubmit={handleAuthSubmit} className="form-stack">
            <input
              className="input"
              type="email"
              placeholder="admin@sentinelops.local"
              value={emailInput}
              onChange={(e) => setEmailInput(e.target.value)}
              required
            />
            <input
              className="input"
              type="password"
              placeholder="Password (min 8 chars)"
              value={passwordInput}
              onChange={(e) => setPasswordInput(e.target.value)}
              required
            />
            <button className="btn" type="submit">
              {authMode === "login" ? "Sign In" : "Create Account"}
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}
            >
              {authMode === "login" ? "Need an account? Register" : "Back to Sign In"}
            </button>
          </form>
        </div>
      </main>
    );
  }

  return (
    <main className="container">
      <header className="header">
        <div>
          <h1>SentinelOps</h1>
          <span style={{ color: "var(--muted)", fontSize: 13 }}>
            Infrastructure Monitoring & Automated Incident Response
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ fontSize: 13, color: "var(--muted)" }}>{userEmail}</span>
          <button className="btn btn-secondary" onClick={() => refreshAll(token)}>
            Refresh
          </button>
          <button className="btn btn-secondary" onClick={() => setToken("")}>
            Sign Out
          </button>
        </div>
      </header>

      {error && (
        <div className="card section" style={{ borderColor: "var(--danger)", color: "var(--danger)" }}>
          {error}
        </div>
      )}

      <section className="grid-kpi">
        <div className="card">
          <div className="card-title">Total Servers</div>
          <div className="card-value">{overview?.total_agents ?? 0}</div>
        </div>
        <div className="card">
          <div className="card-title">Online</div>
          <div className="card-value" style={{ color: "var(--ok)" }}>
            {overview?.online_agents ?? 0}
          </div>
        </div>
        <div className="card">
          <div className="card-title">Offline</div>
          <div className="card-value" style={{ color: "var(--danger)" }}>
            {overview?.offline_agents ?? 0}
          </div>
        </div>
        <div className="card">
          <div className="card-title">Active Incidents</div>
          <div className="card-value" style={{ color: "var(--warn)" }}>
            {overview?.active_incidents ?? 0}
          </div>
        </div>
        <div className="card">
          <div className="card-title">Recoveries Succeeded</div>
          <div className="card-value" style={{ color: "var(--accent)" }}>
            {overview?.successful_recoveries ?? 0} / {overview?.total_recoveries ?? 0}
          </div>
        </div>
      </section>

      <div className="tabs">
        {(["fleet", "incidents", "recovery", "deployments", "audit"] as TabKey[]).map((key) => (
          <button
            key={key}
            className={`btn ${tab === key ? "" : "btn-secondary"}`}
            onClick={() => setTab(key)}
          >
            {key.toUpperCase()}
          </button>
        ))}
      </div>

      {tab === "fleet" && (
        <section className="card section">
          <div className="section-header">
            <h2>Monitored Servers</h2>
          </div>
          <table>
            <thead>
              <tr>
                <th>Hostname</th>
                <th>IP</th>
                <th>Status</th>
                <th>CPU</th>
                <th>RAM</th>
                <th>Disk</th>
                <th>Load (1m)</th>
                <th>Services</th>
              </tr>
            </thead>
            <tbody>
              {agents.map((a) => (
                <tr key={a.id}>
                  <td>{a.hostname}</td>
                  <td>{a.ip_address}</td>
                  <td>
                    <span className={`badge ${a.status === "online" ? "badge-ok" : "badge-danger"}`}>
                      {a.status}
                    </span>
                  </td>
                  <td>{a.last_metrics ? `${a.last_metrics.cpu_percent.toFixed(1)}%` : "-"}</td>
                  <td>{a.last_metrics ? `${a.last_metrics.memory_percent.toFixed(1)}%` : "-"}</td>
                  <td>{a.last_metrics ? `${a.last_metrics.disk_percent.toFixed(1)}%` : "-"}</td>
                  <td>{a.last_metrics ? a.last_metrics.load_1m.toFixed(2) : "-"}</td>
                  <td>
                    {a.last_services?.map((s) => (
                      <span
                        key={s.name}
                        className={`badge ${s.healthy ? "badge-ok" : "badge-danger"}`}
                        style={{ marginRight: 4 }}
                      >
                        {s.name}: {s.status}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
              {agents.length === 0 && (
                <tr>
                  <td colSpan={8} style={{ color: "var(--muted)" }}>
                    No agents registered yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </section>
      )}

      {tab === "incidents" && (
        <section className="card section">
          <div className="section-header">
            <h2>Incident Timeline</h2>
          </div>
          <table>
            <thead>
              <tr>
                <th>Alert</th>
                <th>Title</th>
                <th>Severity</th>
                <th>Status</th>
                <th>Started</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {incidents.map((inc) => (
                <tr key={inc.id}>
                  <td>{inc.alert_name}</td>
                  <td>{inc.title}</td>
                  <td>
                    <span className={`badge ${inc.severity === "critical" ? "badge-danger" : "badge-warn"}`}>
                      {inc.severity}
                    </span>
                  </td>
                  <td>{inc.status}</td>
                  <td>{new Date(inc.started_at).toLocaleString()}</td>
                  <td>
                    {inc.status === "firing" && (
                      <button
                        className="btn btn-sm btn-secondary"
                        onClick={() => acknowledgeIncident(token, inc.id).then(() => refreshAll(token))}
                      >
                        Acknowledge
                      </button>
                    )}
                    {inc.status !== "resolved" && (
                      <button
                        className="btn btn-sm"
                        onClick={() => resolveIncident(token, inc.id).then(() => refreshAll(token))}
                      >
                        Resolve
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {incidents.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ color: "var(--muted)" }}>
                    No incidents recorded.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </section>
      )}

      {tab === "recovery" && (
        <section className="card section">
          <div className="section-header">
            <h2>Allowlisted Recovery Actions</h2>
          </div>
          <form onSubmit={handleTriggerAction} style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap" }}>
            <select value={actionAgentId} onChange={(e) => setActionAgentId(e.target.value)} required>
              <option value="">Select server...</option>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.hostname} ({a.status})
                </option>
              ))}
            </select>
            <select
              value={actionType}
              onChange={(e) =>
                setActionType(e.target.value as "restart_service" | "reload_service" | "clear_tmp_cache")
              }
            >
              <option value="restart_service">restart_service</option>
              <option value="reload_service">reload_service</option>
              <option value="clear_tmp_cache">clear_tmp_cache</option>
            </select>
            <input
              className="input"
              value={actionTarget}
              onChange={(e) => setActionTarget(e.target.value)}
              placeholder="Service name (e.g. nginx)"
              required
            />
            <button className="btn" type="submit">
              Queue Safe Action
            </button>
          </form>

          <table>
            <thead>
              <tr>
                <th>Action</th>
                <th>Target</th>
                <th>Status</th>
                <th>Message</th>
                <th>Duration</th>
              </tr>
            </thead>
            <tbody>
              {actions.map((act) => (
                <tr key={act.id}>
                  <td>{act.action_type}</td>
                  <td>{act.target}</td>
                  <td>
                    <span
                      className={`badge ${
                        act.status === "succeeded"
                          ? "badge-ok"
                          : act.status === "failed" || act.status === "rejected"
                          ? "badge-danger"
                          : "badge-warn"
                      }`}
                    >
                      {act.status}
                    </span>
                  </td>
                  <td>{act.message || "-"}</td>
                  <td>{act.duration_ms !== null ? `${act.duration_ms} ms` : "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {tab === "deployments" && (
        <section className="card section">
          <div className="section-header">
            <h2>Deployment History</h2>
          </div>
          <table>
            <thead>
              <tr>
                <th>Service</th>
                <th>Version</th>
                <th>Environment</th>
                <th>Status</th>
                <th>Commit</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {deployments.map((d) => (
                <tr key={d.id}>
                  <td>{d.service}</td>
                  <td>{d.version}</td>
                  <td>{d.environment}</td>
                  <td>
                    <span className={`badge ${d.status === "succeeded" ? "badge-ok" : "badge-danger"}`}>
                      {d.status}
                    </span>
                  </td>
                  <td>{d.commit_sha || "-"}</td>
                  <td>{new Date(d.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {tab === "audit" && (
        <section className="card section">
          <div className="section-header">
            <h2>Audit Logs</h2>
          </div>
          <table>
            <thead>
              <tr>
                <th>Actor</th>
                <th>Action</th>
                <th>Resource</th>
                <th>Details</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {audits.map((log) => (
                <tr key={log.id}>
                  <td>{log.actor}</td>
                  <td>{log.action}</td>
                  <td>
                    {log.resource_type}:{log.resource_id}
                  </td>
                  <td>{log.details || "-"}</td>
                  <td>{new Date(log.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  );
}

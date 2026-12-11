package protocol

import "time"

// ActionType enumerates strictly allowlisted recovery actions.
type ActionType string

const (
	ActionRestartService ActionType = "restart_service"
	ActionReloadService  ActionType = "reload_service"
	ActionClearTmpCache  ActionType = "clear_tmp_cache"
)

// ActionOutcomeStatus represents the result status of an executed action.
type ActionOutcomeStatus string

const (
	OutcomeSucceeded ActionOutcomeStatus = "succeeded"
	OutcomeFailed    ActionOutcomeStatus = "failed"
	OutcomeRejected  ActionOutcomeStatus = "rejected"
)

// RegisterRequest is sent during initial agent registration.
type RegisterRequest struct {
	Hostname     string   `json:"hostname"`
	IPAddress    string   `json:"ip_address"`
	OS           string   `json:"os"`
	Arch         string   `json:"arch"`
	AgentVersion string   `json:"agent_version"`
	Capabilities []string `json:"capabilities"`
}

// RegisterResponse contains issued credentials and server configuration.
type RegisterResponse struct {
	AgentID                  string       `json:"agent_id"`
	AgentToken               string       `json:"agent_token"`
	HeartbeatIntervalSeconds int          `json:"heartbeat_interval_seconds"`
	AllowedActions           []ActionType `json:"allowed_actions"`
}

// HostMetricsSummary carries summary host metrics on each heartbeat.
type HostMetricsSummary struct {
	CPUPercent    float64 `json:"cpu_percent"`
	MemoryPercent float64 `json:"memory_percent"`
	DiskPercent   float64 `json:"disk_percent"`
	Load1m        float64 `json:"load_1m"`
}

// ServiceHealthItem reports the health of a single monitored service.
type ServiceHealthItem struct {
	Name    string `json:"name"`
	Status  string `json:"status"`
	Healthy bool   `json:"healthy"`
}

// HeartbeatRequest is sent periodically by the agent.
type HeartbeatRequest struct {
	AgentID       string              `json:"agent_id"`
	Timestamp     time.Time           `json:"timestamp"`
	UptimeSeconds int64               `json:"uptime_seconds"`
	Metrics       HostMetricsSummary  `json:"metrics"`
	Services      []ServiceHealthItem `json:"services"`
}

// PendingAction represents an allowlisted recovery action queued by the Control Plane.
type PendingAction struct {
	ActionID       string     `json:"action_id"`
	ActionType     ActionType `json:"action_type"`
	Target         string     `json:"target"`
	TimeoutSeconds int        `json:"timeout_seconds"`
	IssuedAt       time.Time  `json:"issued_at"`
}

// HeartbeatResponse acknowledges the heartbeat and delivers any pending actions.
type HeartbeatResponse struct {
	Status         string          `json:"status"`
	ServerTime     time.Time       `json:"server_time"`
	PendingActions []PendingAction `json:"pending_actions"`
}

// ActionResultRequest reports the execution outcome of a recovery action.
type ActionResultRequest struct {
	Status     ActionOutcomeStatus `json:"status"`
	ExitCode   int                 `json:"exit_code"`
	Message    string              `json:"message"`
	ExecutedAt time.Time           `json:"executed_at"`
	DurationMs int64               `json:"duration_ms"`
}

// ActionResultResponse acknowledges that the result was recorded.
type ActionResultResponse struct {
	Recorded bool   `json:"recorded"`
	ActionID string `json:"action_id"`
}

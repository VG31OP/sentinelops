package tests

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/sentinelops/agent/internal/client"
	"github.com/sentinelops/agent/internal/collector"
	"github.com/sentinelops/agent/internal/executor"
	"github.com/sentinelops/agent/internal/protocol"
	"github.com/sentinelops/agent/internal/telemetry"
)

func TestValidateAction(t *testing.T) {
	allowed := map[string]bool{
		"nginx":      true,
		"postgresql": true,
	}

	valid := protocol.PendingAction{
		ActionID:   "act_1",
		ActionType: protocol.ActionRestartService,
		Target:     "nginx",
	}
	if err := protocol.ValidateAction(valid, allowed); err != nil {
		t.Fatalf("expected valid action to pass, got %v", err)
	}

	shellInjection := protocol.PendingAction{
		ActionID:   "act_2",
		ActionType: protocol.ActionRestartService,
		Target:     "nginx; rm -rf /",
	}
	if err := protocol.ValidateAction(shellInjection, allowed); err == nil {
		t.Fatal("expected shell injection target to be rejected")
	}

	unknownAction := protocol.PendingAction{
		ActionID:   "act_3",
		ActionType: protocol.ActionType("exec_shell"),
		Target:     "nginx",
	}
	if err := protocol.ValidateAction(unknownAction, allowed); err == nil {
		t.Fatal("expected non-allowlisted action type to be rejected")
	}

	unlistedService := protocol.PendingAction{
		ActionID:   "act_4",
		ActionType: protocol.ActionRestartService,
		Target:     "sshd",
	}
	if err := protocol.ValidateAction(unlistedService, allowed); err == nil {
		t.Fatal("expected unlisted service to be rejected")
	}
}

func TestExecutorAllowlistAndIdempotency(t *testing.T) {
	var calls []string
	mockRunner := func(_ context.Context, name string, args ...string) error {
		calls = append(calls, name+" "+args[0]+" "+args[1])
		return nil
	}

	exec := executor.NewRecoveryExecutor([]string{"nginx"}, mockRunner)
	act := protocol.PendingAction{
		ActionID:       "act_100",
		ActionType:     protocol.ActionRestartService,
		Target:         "nginx",
		TimeoutSeconds: 10,
	}

	res1 := exec.Execute(context.Background(), act)
	if res1.Status != protocol.OutcomeSucceeded || res1.ExitCode != 0 {
		t.Fatalf("expected succeeded, got %+v", res1)
	}
	if len(calls) != 1 || calls[0] != "systemctl restart nginx" {
		t.Fatalf("unexpected runner calls: %+v", calls)
	}

	// Duplicate action_id must be rejected by idempotency guard
	res2 := exec.Execute(context.Background(), act)
	if res2.Status != protocol.OutcomeRejected {
		t.Fatalf("expected duplicate action to be rejected, got %+v", res2)
	}

	// Disallowed service must be rejected without invoking runner
	bad := protocol.PendingAction{
		ActionID:   "act_101",
		ActionType: protocol.ActionRestartService,
		Target:     "docker",
	}
	res3 := exec.Execute(context.Background(), bad)
	if res3.Status != protocol.OutcomeRejected {
		t.Fatalf("expected unlisted service to be rejected, got %+v", res3)
	}
}

func TestOTLPExportAndCollector(t *testing.T) {
	var received bool
	otelSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/v1/metrics" && r.Method == http.MethodPost {
			received = true
			w.WriteHeader(http.StatusOK)
			return
		}
		w.WriteHeader(http.StatusNotFound)
	}))
	defer otelSrv.Close()

	c := collector.NewSystemCollector([]string{"nginx"})
	metrics, services := c.Collect(context.Background())
	if len(services) != 1 || services[0].Name != "nginx" {
		t.Fatalf("unexpected services: %+v", services)
	}

	exp := telemetry.NewOTLPExporter(otelSrv.URL, "test-host", "agent-001")
	if err := exp.Export(context.Background(), metrics); err != nil {
		t.Fatalf("otel export failed: %v", err)
	}
	if !received {
		t.Fatal("expected OTLP server to receive metrics")
	}
}

func TestClientRegisterHeartbeatAndResult(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/v1/agents/register":
			if r.Header.Get("X-Bootstrap-Token") != "boot-123" {
				w.WriteHeader(http.StatusUnauthorized)
				return
			}
			w.WriteHeader(http.StatusCreated)
			_ = json.NewEncoder(w).Encode(protocol.RegisterResponse{
				AgentID:                  "agent-001",
				AgentToken:               "tok-abc",
				HeartbeatIntervalSeconds: 15,
				AllowedActions:           []protocol.ActionType{protocol.ActionRestartService},
			})
		case "/api/v1/agents/heartbeat":
			if r.Header.Get("Authorization") != "Bearer tok-abc" || r.Header.Get("X-Agent-ID") != "agent-001" {
				w.WriteHeader(http.StatusUnauthorized)
				return
			}
			_ = json.NewEncoder(w).Encode(protocol.HeartbeatResponse{
				Status:     "ok",
				ServerTime: time.Now().UTC(),
			})
		case "/api/v1/agents/agent-001/actions/act-1/result":
			_ = json.NewEncoder(w).Encode(protocol.ActionResultResponse{
				Recorded: true,
				ActionID: "act-1",
			})
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer srv.Close()

	c := client.New(srv.URL, 2*time.Second)
	reg, err := c.Register(context.Background(), "boot-123", protocol.RegisterRequest{
		Hostname:     "test-node",
		IPAddress:    "10.0.0.5",
		OS:           "linux",
		Arch:         "amd64",
		AgentVersion: "1.0.0",
	})
	if err != nil {
		t.Fatalf("register failed: %v", err)
	}
	if reg.AgentID != "agent-001" {
		t.Fatalf("unexpected agent_id: %s", reg.AgentID)
	}

	hb, err := c.Heartbeat(context.Background(), protocol.HeartbeatRequest{
		AgentID:       reg.AgentID,
		Timestamp:     time.Now().UTC(),
		UptimeSeconds: 42,
		Metrics: protocol.HostMetricsSummary{
			CPUPercent:    10.5,
			MemoryPercent: 30.2,
			DiskPercent:   18.0,
			Load1m:        0.15,
		},
	})
	if err != nil || hb.Status != "ok" {
		t.Fatalf("heartbeat failed: %v", err)
	}

	res, err := c.ReportActionResult(context.Background(), "act-1", protocol.ActionResultRequest{
		Status:     protocol.OutcomeSucceeded,
		ExitCode:   0,
		Message:    "ok",
		ExecutedAt: time.Now().UTC(),
		DurationMs: 120,
	})
	if err != nil || !res.Recorded {
		t.Fatalf("report action result failed: %v", err)
	}
}

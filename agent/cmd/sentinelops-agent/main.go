package main

import (
	"context"
	"flag"
	"log"
	"os"
	"os/signal"
	"runtime"
	"strings"
	"syscall"
	"time"

	"github.com/sentinelops/agent/internal/client"
	"github.com/sentinelops/agent/internal/collector"
	"github.com/sentinelops/agent/internal/executor"
	"github.com/sentinelops/agent/internal/protocol"
	"github.com/sentinelops/agent/internal/telemetry"
)

const agentVersion = "1.0.0"

func splitCSV(raw string) []string {
	if strings.TrimSpace(raw) == "" {
		return nil
	}
	parts := strings.Split(raw, ",")
	out := make([]string, 0, len(parts))
	for _, p := range parts {
		if trimmed := strings.TrimSpace(p); trimmed != "" {
			out = append(out, trimmed)
		}
	}
	return out
}

func main() {
	serverURL := flag.String("server", "http://localhost:8000", "SentinelOps Control Plane URL")
	otelEndpoint := flag.String("otel-endpoint", os.Getenv("SENTINEL_OTEL_ENDPOINT"), "OTLP/HTTP collector endpoint (optional)")
	bootstrapToken := flag.String("bootstrap-token", os.Getenv("SENTINEL_BOOTSTRAP_TOKEN"), "Bootstrap registration token")
	servicesCSV := flag.String("services", "nginx,postgresql", "Comma-separated allowlisted systemd services to monitor")
	flag.Parse()

	if *bootstrapToken == "" {
		log.Fatal("bootstrap token is required via -bootstrap-token or SENTINEL_BOOTSTRAP_TOKEN")
	}

	hostname, err := os.Hostname()
	if err != nil {
		hostname = "unknown-host"
	}

	services := splitCSV(*servicesCSV)
	apiClient := client.New(*serverURL, 10*time.Second)
	sysCollector := collector.NewSystemCollector(services)
	recoveryExec := executor.NewRecoveryExecutor(services, nil)

	ctx, cancel := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer cancel()

	reg, err := apiClient.Register(ctx, *bootstrapToken, protocol.RegisterRequest{
		Hostname:     hostname,
		IPAddress:    "127.0.0.1",
		OS:           runtime.GOOS,
		Arch:         runtime.GOARCH,
		AgentVersion: agentVersion,
		Capabilities: []string{"metrics", "heartbeat", "systemd_restart"},
	})
	if err != nil {
		log.Fatalf("agent registration failed: %v", err)
	}

	otelExporter := telemetry.NewOTLPExporter(*otelEndpoint, hostname, reg.AgentID)
	log.Printf("registered agent_id=%s interval=%ds", reg.AgentID, reg.HeartbeatIntervalSeconds)

	interval := time.Duration(reg.HeartbeatIntervalSeconds) * time.Second
	if interval <= 0 {
		interval = 15 * time.Second
	}

	ticker := time.NewTicker(interval)
	defer ticker.Stop()
	startedAt := time.Now()

	for {
		select {
		case <-ctx.Done():
			log.Println("shutting down sentinelops agent")
			return
		case <-ticker.C:
			metrics, svcItems := sysCollector.Collect(ctx)
			if err := otelExporter.Export(ctx, metrics); err != nil {
				log.Printf("otel export warning: %v", err)
			}

			hbResp, err := apiClient.Heartbeat(ctx, protocol.HeartbeatRequest{
				AgentID:       reg.AgentID,
				Timestamp:     time.Now().UTC(),
				UptimeSeconds: int64(time.Since(startedAt).Seconds()),
				Metrics:       metrics,
				Services:      svcItems,
			})
			if err != nil {
				log.Printf("heartbeat error: %v", err)
				continue
			}

			for _, action := range hbResp.PendingActions {
				result := recoveryExec.Execute(ctx, action)
				if _, err := apiClient.ReportActionResult(ctx, action.ActionID, result); err != nil {
					log.Printf("failed to report action %s: %v", action.ActionID, err)
				}
			}
		}
	}
}

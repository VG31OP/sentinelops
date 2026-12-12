package telemetry

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"

	"github.com/sentinelops/agent/internal/protocol"
)

// OTLPExporter exports host metrics to an OpenTelemetry Collector over OTLP/HTTP JSON.
type OTLPExporter struct {
	endpoint   string
	httpClient *http.Client
	hostname   string
	agentID    string
}

// NewOTLPExporter creates an OTLP/HTTP metrics exporter.
func NewOTLPExporter(endpoint, hostname, agentID string) *OTLPExporter {
	return &OTLPExporter{
		endpoint:   strings.TrimRight(endpoint, "/"),
		httpClient: &http.Client{Timeout: 5 * time.Second},
		hostname:   hostname,
		agentID:    agentID,
	}
}

// Export sends a HostMetricsSummary as OTLP/HTTP JSON gauge data points.
func (e *OTLPExporter) Export(ctx context.Context, m protocol.HostMetricsSummary) error {
	if e.endpoint == "" {
		return nil
	}
	nowNano := fmt.Sprintf("%d", time.Now().UTC().UnixNano())
	payload := BuildOTLPPayload(e.hostname, e.agentID, nowNano, m)
	raw, err := json.Marshal(payload)
	if err != nil {
		return err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, e.endpoint+"/v1/metrics", bytes.NewReader(raw))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := e.httpClient.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode >= 300 {
		return fmt.Errorf("otlp export failed with status %d", resp.StatusCode)
	}
	return nil
}

// BuildOTLPPayload constructs a standard OTLP/HTTP ExportMetricsServiceRequest JSON structure.
func BuildOTLPPayload(hostname, agentID, timeNano string, m protocol.HostMetricsSummary) map[string]any {
	gauge := func(name string, val float64) map[string]any {
		return map[string]any{
			"name": name,
			"gauge": map[string]any{
				"dataPoints": []map[string]any{
					{
						"timeUnixNano": timeNano,
						"asDouble":     val,
					},
				},
			},
		}
	}
	return map[string]any{
		"resourceMetrics": []map[string]any{
			{
				"resource": map[string]any{
					"attributes": []map[string]any{
						{"key": "host.name", "value": map[string]any{"stringValue": hostname}},
						{"key": "host.id", "value": map[string]any{"stringValue": agentID}},
					},
				},
				"scopeMetrics": []map[string]any{
					{
						"scope": map[string]any{"name": "sentinelops.agent"},
						"metrics": []map[string]any{
							gauge("sentinelops.host.cpu.percent", m.CPUPercent),
							gauge("sentinelops.host.memory.percent", m.MemoryPercent),
							gauge("sentinelops.host.disk.percent", m.DiskPercent),
							gauge("sentinelops.host.load_1m", m.Load1m),
						},
					},
				},
			},
		},
	}
}

package client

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

// Client communicates with the SentinelOps Control Plane over HTTP/HTTPS.
type Client struct {
	baseURL    string
	httpClient *http.Client
	agentID    string
	agentToken string
}

// New creates a new Control Plane API client.
func New(baseURL string, timeout time.Duration) *Client {
	return &Client{
		baseURL: strings.TrimRight(baseURL, "/"),
		httpClient: &http.Client{
			Timeout: timeout,
		},
	}
}

// SetCredentials configures the agent ID and bearer token for authenticated calls.
func (c *Client) SetCredentials(agentID, agentToken string) {
	c.agentID = agentID
	c.agentToken = agentToken
}

// Register registers the agent using a bootstrap token.
func (c *Client) Register(ctx context.Context, bootstrapToken string, req protocol.RegisterRequest) (*protocol.RegisterResponse, error) {
	var resp protocol.RegisterResponse
	headers := map[string]string{
		"X-Bootstrap-Token": bootstrapToken,
	}
	if err := c.doJSON(ctx, http.MethodPost, "/api/v1/agents/register", headers, req, &resp); err != nil {
		return nil, err
	}
	c.SetCredentials(resp.AgentID, resp.AgentToken)
	return &resp, nil
}

// Heartbeat sends a heartbeat and retrieves any pending allowlisted actions.
func (c *Client) Heartbeat(ctx context.Context, req protocol.HeartbeatRequest) (*protocol.HeartbeatResponse, error) {
	var resp protocol.HeartbeatResponse
	headers := c.authHeaders()
	if err := c.doJSON(ctx, http.MethodPost, "/api/v1/agents/heartbeat", headers, req, &resp); err != nil {
		return nil, err
	}
	return &resp, nil
}

// ReportActionResult reports the outcome of an executed recovery action.
func (c *Client) ReportActionResult(ctx context.Context, actionID string, req protocol.ActionResultRequest) (*protocol.ActionResultResponse, error) {
	var resp protocol.ActionResultResponse
	path := fmt.Sprintf("/api/v1/agents/%s/actions/%s/result", c.agentID, actionID)
	if err := c.doJSON(ctx, http.MethodPost, path, c.authHeaders(), req, &resp); err != nil {
		return nil, err
	}
	return &resp, nil
}

func (c *Client) authHeaders() map[string]string {
	return map[string]string{
		"Authorization": "Bearer " + c.agentToken,
		"X-Agent-ID":    c.agentID,
	}
}

func (c *Client) doJSON(ctx context.Context, method, path string, headers map[string]string, body any, out any) error {
	payload, err := json.Marshal(body)
	if err != nil {
		return fmt.Errorf("marshal request: %w", err)
	}

	req, err := http.NewRequestWithContext(ctx, method, c.baseURL+path, bytes.NewReader(payload))
	if err != nil {
		return fmt.Errorf("create request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")
	for k, v := range headers {
		req.Header.Set(k, v)
	}

	res, err := c.httpClient.Do(req)
	if err != nil {
		return fmt.Errorf("execute request: %w", err)
	}
	defer res.Body.Close()

	if res.StatusCode < 200 || res.StatusCode >= 300 {
		return fmt.Errorf("unexpected status code %d", res.StatusCode)
	}

	if out != nil {
		if err := json.NewDecoder(res.Body).Decode(out); err != nil {
			return fmt.Errorf("decode response: %w", err)
		}
	}
	return nil
}

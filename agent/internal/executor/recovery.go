package executor

import (
	"context"
	"fmt"
	"os/exec"
	"sync"
	"time"

	"github.com/sentinelops/agent/internal/protocol"
)

// Runner abstracts command execution so unit tests can mock systemctl safely.
type Runner func(ctx context.Context, name string, args ...string) error

func defaultRunner(ctx context.Context, name string, args ...string) error {
	return exec.CommandContext(ctx, name, args...).Run()
}

// RecoveryExecutor executes strictly allowlisted recovery actions with idempotency.
type RecoveryExecutor struct {
	allowedServices map[string]bool
	runner          Runner
	mu              sync.Mutex
	executed        map[string]bool
}

// NewRecoveryExecutor creates an executor for the given allowlisted systemd services.
func NewRecoveryExecutor(allowedServices []string, runner Runner) *RecoveryExecutor {
	allowMap := make(map[string]bool, len(allowedServices))
	for _, svc := range allowedServices {
		allowMap[svc] = true
	}
	if runner == nil {
		runner = defaultRunner
	}
	return &RecoveryExecutor{
		allowedServices: allowMap,
		runner:          runner,
		executed:        make(map[string]bool),
	}
}

// Execute validates and runs a single allowlisted recovery action at most once per ActionID.
func (e *RecoveryExecutor) Execute(ctx context.Context, action protocol.PendingAction) protocol.ActionResultRequest {
	start := time.Now()
	now := start.UTC()

	e.mu.Lock()
	if e.executed[action.ActionID] {
		e.mu.Unlock()
		return protocol.ActionResultRequest{
			Status:     protocol.OutcomeRejected,
			ExitCode:   1,
			Message:    "duplicate action_id rejected by idempotency guard",
			ExecutedAt: now,
			DurationMs: 0,
		}
	}
	e.executed[action.ActionID] = true
	e.mu.Unlock()

	if err := protocol.ValidateAction(action, e.allowedServices); err != nil {
		return protocol.ActionResultRequest{
			Status:     protocol.OutcomeRejected,
			ExitCode:   1,
			Message:    err.Error(),
			ExecutedAt: now,
			DurationMs: time.Since(start).Milliseconds(),
		}
	}

	timeout := time.Duration(action.TimeoutSeconds) * time.Second
	if timeout <= 0 {
		timeout = 30 * time.Second
	}
	cctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()

	var err error
	switch action.ActionType {
	case protocol.ActionRestartService:
		err = e.runner(cctx, "systemctl", "restart", action.Target)
	case protocol.ActionReloadService:
		err = e.runner(cctx, "systemctl", "reload", action.Target)
	case protocol.ActionClearTmpCache:
		err = e.runner(cctx, "systemd-tmpfiles", "--clean")
	default:
		err = fmt.Errorf("unsupported action: %s", action.ActionType)
	}

	duration := time.Since(start).Milliseconds()
	if err != nil {
		return protocol.ActionResultRequest{
			Status:     protocol.OutcomeFailed,
			ExitCode:   1,
			Message:    fmt.Sprintf("%s failed: %v", action.ActionType, err),
			ExecutedAt: time.Now().UTC(),
			DurationMs: duration,
		}
	}

	return protocol.ActionResultRequest{
		Status:     protocol.OutcomeSucceeded,
		ExitCode:   0,
		Message:    fmt.Sprintf("%s on %s completed", action.ActionType, action.Target),
		ExecutedAt: time.Now().UTC(),
		DurationMs: duration,
	}
}

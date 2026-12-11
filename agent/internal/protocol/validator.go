package protocol

import (
	"errors"
	"fmt"
	"regexp"
)

var safeTargetPattern = regexp.MustCompile(`^[a-zA-Z0-9._@-]+$`)

// ValidateAction enforces the strict allowlist and target sanitization rules.
func ValidateAction(action PendingAction, allowedServices map[string]bool) error {
	switch action.ActionType {
	case ActionRestartService, ActionReloadService, ActionClearTmpCache:
	default:
		return fmt.Errorf("action type %q is not allowlisted", action.ActionType)
	}

	if !safeTargetPattern.MatchString(action.Target) {
		return errors.New("target contains disallowed characters")
	}

	if action.ActionType == ActionRestartService || action.ActionType == ActionReloadService {
		if !allowedServices[action.Target] {
			return fmt.Errorf("service %q is not in local allowlist", action.Target)
		}
	}

	return nil
}

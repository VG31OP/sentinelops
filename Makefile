.PHONY: test-agent test-backend build-agent test

test-agent:
	cd agent && go test -v ./...

build-agent:
	cd agent && go build -o bin/sentinelops-agent ./cmd/sentinelops-agent

test-backend:
	cd backend && pytest -v

test: test-agent test-backend

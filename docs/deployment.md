# Deployment Guide

## Control Plane (Ubuntu VM + Docker Compose)

> Note: Avoid running the full observability stack on low-RAM local laptops; use GitHub Actions for CI and a small Linux VM for integration testing.

### Prerequisites
- Ubuntu 22.04+ VM
- Docker & Docker Compose v2
- Terraform (optional, for cloud VM provisioning in `infrastructure/terraform/`)

### Steps
1. Copy `.env.example` to `.env` and set strong secrets (`POSTGRES_PASSWORD`, `SENTINEL_BOOTSTRAP_TOKEN`).
2. Start the stack:
   ```bash
   docker compose up -d
   ```
3. Verify health:
   ```bash
   curl -fsS http://localhost:8000/health
   ```

#!/usr/bin/env bash
set -euo pipefail
: "${TRACE_DB:?Configure a disposable PostgreSQL instance}"
test "${TRACE_AUTH:-oidc}" = "demo" || { echo 'Tests require explicit demo mode'; exit 2; }
export TRACE_PROVIDER=extractive
mkdir -p runtime
ruff format --check .
ruff check .
python -m tracepilot openapi >runtime/openapi.json
diff -u docs/openapi.json runtime/openapi.json
python -m tracepilot fetch
python -m tracepilot migrate
python -m tracepilot seed
python -m pytest -q -m prompts
python -m pytest -q --cov=tracepilot --cov-fail-under=78 --cov-report=term-missing --junitxml=runtime/junit.xml
python scripts/check_mcp.py
python -m tracepilot evaluate >runtime/metrics.json
python -m tracepilot offline

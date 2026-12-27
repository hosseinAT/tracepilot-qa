#!/usr/bin/env bash
set -euo pipefail
helm lint deploy/tracepilot -f deploy/ci-values.yaml --strict
helm template check deploy/tracepilot -f deploy/ci-values.yaml >/dev/null
terraform -chdir=infra/azure fmt -check
terraform -chdir=infra/azure init -input=false -backend=false -no-color
terraform -chdir=infra/azure validate -no-color

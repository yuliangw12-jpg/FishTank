#!/usr/bin/env bash
# Deploy FishTank Cloud Relay + Admin Console to an Alibaba Cloud ECS instance via workbench CLI.
set -euo pipefail

INSTANCE_ID="${1:-}"
REGION="${2:-}"
REMOTE_DIR="${3:-/opt/fishtank-server}"

if [[ -z "${INSTANCE_ID}" ]]; then
  echo "Usage: bash deploy/deploy_via_workbench.sh <INSTANCE_ID> [REGION] [REMOTE_DIR]"
  exit 1
fi

WORKBENCH_BIN="$(command -v workbench || echo "${HOME}/.local/bin/workbench")"
if [[ ! -x "${WORKBENCH_BIN}" ]]; then
  echo "workbench CLI not found at ${WORKBENCH_BIN}"
  exit 1
fi

if [[ ! -f "${HOME}/.workbench/config.json" ]]; then
  echo "Missing ${HOME}/.workbench/config.json; configure Alibaba Cloud AccessKey credentials first."
  exit 1
fi
chmod 600 "${HOME}/.workbench/config.json"

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARCHIVE_BASE="$(mktemp "${TMPDIR:-/tmp}/fishtank-server.XXXXXX")"
ARCHIVE_PATH="${ARCHIVE_BASE}.tar.gz"
trap 'rm -f "${ARCHIVE_BASE}" "${ARCHIVE_PATH}"' EXIT

COPYFILE_DISABLE=1 tar -czf "${ARCHIVE_PATH}" \
  -C "${PROJECT_ROOT}" \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '.DS_Store' \
  pyproject.toml \
  $( [[ -f "${PROJECT_ROOT}/uv.lock" ]] && echo "uv.lock" ) \
  server \
  deploy

REGION_ARGS=()
if [[ -n "${REGION}" ]]; then
  REGION_ARGS=(--region "${REGION}")
fi

echo "=== [1/3] Checking remote path on ${INSTANCE_ID} ==="
"${WORKBENCH_BIN}" exec --instance-id "${INSTANCE_ID}" ${REGION_ARGS[@]+"${REGION_ARGS[@]}"} \
  --command "mkdir -p ${REMOTE_DIR} && ls -la /tmp/fishtank-server.tar.gz 2>/dev/null || echo READY"

echo "=== [2/3] Uploading clean server bundle via Workbench OSS relay ==="
"${WORKBENCH_BIN}" upload "${ARCHIVE_PATH}" "/tmp/fishtank-server.tar.gz" \
  --instance-id "${INSTANCE_ID}" ${REGION_ARGS[@]+"${REGION_ARGS[@]}"}

echo "=== [3/3] Extracting & running install_ubuntu.sh remotely ==="
"${WORKBENCH_BIN}" exec --instance-id "${INSTANCE_ID}" ${REGION_ARGS[@]+"${REGION_ARGS[@]}"} --timeout 600 \
  --command "mkdir -p ${REMOTE_DIR} && tar -xzf /tmp/fishtank-server.tar.gz -C ${REMOTE_DIR} && rm -f /tmp/fishtank-server.tar.gz && cd ${REMOTE_DIR} && sudo bash deploy/install_ubuntu.sh"

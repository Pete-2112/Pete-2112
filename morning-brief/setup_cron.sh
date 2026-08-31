#!/usr/bin/env bash
# Sets up (or removes) the 7 AM daily cron job for the Morning Brief.
# Usage:
#   ./setup_cron.sh install   — install the cron job
#   ./setup_cron.sh remove    — remove the cron job
#   ./setup_cron.sh status    — show current cron entry (if any)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GENERATOR="${SCRIPT_DIR}/generate_brief.py"
LOG_FILE="${SCRIPT_DIR}/output/brief.log"
PYTHON="$(command -v python3)"
# Cron expression: 7:00 AM every day in the system's local time
CRON_EXPR="0 7 * * *"
CRON_CMD="${PYTHON} ${GENERATOR} >> ${LOG_FILE} 2>&1"
CRON_LINE="${CRON_EXPR} ${CRON_CMD}"
MARKER="# morning-brief"

usage() {
  echo "Usage: $0 {install|remove|status|run}"
  exit 1
}

cmd="${1:-}"
case "${cmd}" in
  install)
    mkdir -p "${SCRIPT_DIR}/output"
    # Remove any existing entry, then append fresh
    ( crontab -l 2>/dev/null | grep -v "${MARKER}" ; echo "${CRON_LINE}  ${MARKER}" ) | crontab -
    echo "Cron job installed:"
    echo "  ${CRON_LINE}  ${MARKER}"
    echo ""
    echo "The brief will regenerate every morning at 7:00 AM."
    echo "Open output/brief.html in your browser to read it."
    ;;

  remove)
    crontab -l 2>/dev/null | grep -v "${MARKER}" | crontab -
    echo "Cron job removed."
    ;;

  status)
    entry="$(crontab -l 2>/dev/null | grep "${MARKER}" || true)"
    if [[ -n "${entry}" ]]; then
      echo "Active cron entry:"
      echo "  ${entry}"
    else
      echo "No morning-brief cron job found."
    fi
    ;;

  run)
    # Immediately generate the brief (useful for testing)
    echo "Running brief generator now …"
    "${PYTHON}" "${GENERATOR}"
    ;;

  *)
    usage
    ;;
esac

#!/usr/bin/env bash
set -euo pipefail

RUN_ID="${RUN_ID:-$(date +%Y%m%d)-final-sanitized-clean-$(date +%H%M%S)}"
SESSION="${SESSION:-final_sanitized_clean_$(date +%H%M%S)}"
PYTHON_BIN="${PYTHON:-python3}"
SELECTED_SOURCE="${FINAL_EVAL_OFFICIAL_SCRIPT:-analysis_scripts/evaluate_interaction_test.py}"
export FINAL_EVAL_OFFICIAL_SCRIPT="${SELECTED_SOURCE}"

"${PYTHON_BIN}" -u experiments/gpt55_frame_service_runner/run_official_final.py \
  --start-tmux \
  --run-id "${RUN_ID}" \
  --session "${SESSION}" \
  --python "${PYTHON_BIN}" \
  --prompt-variant sanitized

echo "Started sanitized clean run."
echo "RUN_ID=${RUN_ID}"
echo "SESSION=${SESSION}"
echo "SELECTED_SOURCE=${SELECTED_SOURCE}"

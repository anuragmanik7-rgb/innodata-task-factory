#!/usr/bin/env bash
# Run the task factory inside its container (Linux, macOS, WSL, Git Bash).
#
#   scripts/docker-run.sh all [run options]   prepare + run --count 5 [run options] + report, at the pinned click commit
#   scripts/docker-run.sh <tfactory args...>  anything else is passed straight to the tfactory command
#
# Environment: CLICK_SRC (path of the click clone, default ../click-src), ANTHROPIC_API_KEY (or a .env file in the
# repository), TFACTORY_LLM_MODE=replay to reuse the recorded model responses without a key.
set -euo pipefail
# Git Bash on Windows would otherwise rewrite the /c/... paths and the volume specs before docker sees them;
# Docker Desktop reads /c/Users/... as the Windows path, and the same string is the path inside the container.
export MSYS_NO_PATHCONV=1

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLICK="$(cd "${CLICK_SRC:-$REPO/../click-src}" && pwd)"
COMMIT="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"   # pallets/click 8.5.1

# Relative build context: with path conversion off, Git Bash would hand docker build a /c/... path it cannot open.
(cd "$REPO" && docker build -q -t tfactory .) > /dev/null

# Same absolute paths inside and outside: Harbor passes them to the host's Docker daemon as mount sources.
run() {
  docker run --rm \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v "$REPO:$REPO" -v "$CLICK:$CLICK" -w "$REPO" \
    -e PYTHONPATH="$REPO" -e ANTHROPIC_API_KEY -e TFACTORY_LLM_MODE -e TFACTORY_BUDGET_USD -e TFACTORY_MODEL \
    tfactory "$@"
}

if [ "${1:-}" = "all" ]; then
  run prepare --repo "$CLICK" --commit "$COMMIT"
  run run --repo "$CLICK" --count 5 "${@:2}"   # e.g. --exclude ID, passed to tfactory run
  run report
else
  run "$@"
fi

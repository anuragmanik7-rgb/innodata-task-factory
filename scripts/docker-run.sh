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
CLICK_IN="${CLICK_SRC:-$REPO/../click-src}"
CLICK="$(cd "$CLICK_IN" 2>/dev/null && pwd)" || {
  echo "docker-run: click clone not found at $CLICK_IN (set CLICK_SRC; python3 scripts/preflight.py --mode docker lists what is missing)" >&2
  exit 2
}
case "$REPO$CLICK" in *:*)
  echo "docker-run: a path contains ':', which docker -v cannot mount: $REPO / $CLICK" >&2; exit 2 ;;
esac
# The daemon socket mounted into the container, where the pipeline's docker CLI expects /var/run/docker.sock.
# Docker Engine and Docker Desktop: the default. Rootless Docker, Podman or Colima: TFACTORY_DOCKER_SOCK=<socket path>.
SOCK="${TFACTORY_DOCKER_SOCK:-/var/run/docker.sock}"
docker version >/dev/null 2>&1 || {
  echo "docker-run: the Docker daemon does not answer (not running, or this user may not use it); see docs/PORTABILITY.md" >&2
  exit 2
}
COMMIT="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"   # pallets/click 8.5.1

# Relative build context: with path conversion off, Git Bash would hand docker build a /c/... path it cannot open.
(cd "$REPO" && docker build -q -t tfactory .) > /dev/null

# Same absolute paths inside and outside: Harbor passes them to the host's Docker daemon as mount sources.
run() {
  docker run --rm \
    -v "$SOCK:/var/run/docker.sock" \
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

#!/usr/bin/env bash
# One-command repeatability check (bash: Linux, macOS, WSL, Git Bash).
#
# Clones this repository (its committed HEAD) into a new folder, uses the click clone where it is, and re-runs the whole
# pipeline (prepare + run --count 5 + report) in STRICT replay mode: no API key, every model request must match a recorded
# request exactly. It then checks that
#   1. five tasks were built and the task folders under tasks/ are byte-identical to the committed ones,
#   2. no model call was live and no request needed the step-label fallback (0 fallbacks),
#   3. the sequence of model requests is the same as in the recorded run (evidence/stages/llm-requests.json),
# and prints PASS or FAIL. Docker and Git must be available; Python 3.11+ for the native mode.
#
#   scripts/verify-fresh-clone.sh                 native: a venv in the clone
#   scripts/verify-fresh-clone.sh --docker        the pipeline in its container (scripts/docker-run.sh all)
#   CLICK_SRC=/path/to/click scripts/verify-fresh-clone.sh      click clone elsewhere (default: ../click-src)
#   VERIFY_WORK=/some/dir scripts/verify-fresh-clone.sh         where to clone (default: a new mktemp directory)
#   EVIDENCE_DIR=evidence/replay-check scripts/verify-fresh-clone.sh   also copy the log and result there
#
# With --docker, Harbor inside the container hands the clone's path to the host's Docker daemon, so VERIFY_WORK must be
# a directory the daemon sees under the same path (on a Linux host any local directory is fine).
set -uo pipefail

MODE=native
[ "${1:-}" = "--docker" ] && MODE=docker
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLICK_IN="${CLICK_SRC:-$REPO/../click-src}"
CLICK="$(cd "$CLICK_IN" 2>/dev/null && pwd)" || CLICK="$CLICK_IN"   # a missing clone is reported by the preflight
WORK="${VERIFY_WORK:-$(mktemp -d "${TMPDIR:-/tmp}/tfactory-verify-XXXXXX")}"
mkdir -p "$WORK"
CLONE="$WORK/tf"
LOG="$WORK/verify.log"
PY="${PYTHON:-python3}"
COMMIT="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
START=$(date +%s)

say() { echo "[verify] $*" | tee -a "$LOG"; }

# Preflight first (scripts/preflight.py): Python, git checkout, click clone and its pinned origin/main, Docker daemon,
# compose plugin, socket, paths, disk. A missing piece is reported in seconds, not after a 40-minute run.
# TFACTORY_SKIP_PREFLIGHT=1 skips it.
if ! command -v "$PY" >/dev/null 2>&1; then
  say "$PY not found; set PYTHON to a Python 3.11+ interpreter (e.g. PYTHON=python3.12, or PYTHON=python in Git Bash)"; exit 2
fi
if [ "${TFACTORY_SKIP_PREFLIGHT:-}" != 1 ]; then
  PYTHONUTF8=1 "$PY" "$REPO/scripts/preflight.py" --mode "$MODE" --repo "$REPO" --click "$CLICK" --work "$WORK" 2>&1 | tee -a "$LOG"
  PRE=${PIPESTATUS[0]}
  [ "$PRE" = 0 ] || { say "preflight failed (exit $PRE): fix the FAIL lines above, then run again"; exit 2; }
fi

say "repository: $REPO (HEAD $(git -C "$REPO" rev-parse HEAD))"
git clone -q "$REPO" "$CLONE" || { say "git clone failed"; exit 2; }
LINKED="$CLICK"   # used in place (Git Bash's ln -s would copy it)
say "fresh clone: $CLONE; click clone: $CLICK (HEAD $(git -C "$CLICK" rev-parse HEAD))"

# Strict replay, and no key anywhere: the clone has no .env, and the variable is removed for the child processes.
export TFACTORY_LLM_MODE=replay PYTHONUTF8=1 PYTHONIOENCODING=utf-8
unset TFACTORY_REPLAY_FALLBACK ANTHROPIC_API_KEY

cd "$CLONE"
# The committed run's own options (evidence/run-summary.json, "options"), so the replay repeats the same command.
git show HEAD:evidence/run-summary.json > "$WORK/committed-summary.json"
RUN_OPTS=()
while IFS= read -r opt; do [ -n "$opt" ] && RUN_OPTS+=("$opt"); done < <("$PY" -c '
import json, sys
s = json.load(open(sys.argv[1], encoding="utf-8"))
for x in (s.get("options") or {}).get("exclude") or []:
    print("--exclude"); print(x)
for x in (s.get("options") or {}).get("issue_style") or []:
    print("--issue-style"); print(x)
' "$WORK/committed-summary.json" | tr -d '\r')
say "run options of the committed run: ${RUN_OPTS[*]:-none}"
if [ "$MODE" = docker ]; then
  say "running scripts/docker-run.sh all (prepare + run --count 5 + report in the tfactory container)"
  CLICK_SRC="$LINKED" bash scripts/docker-run.sh all ${RUN_OPTS[@]+"${RUN_OPTS[@]}"} 2>&1 | tee -a "$LOG"
  CODE=${PIPESTATUS[0]}
else
  say "creating a venv and installing the pipeline ($PY)"
  "$PY" -m venv .venv >>"$LOG" 2>&1 || { say "python -m venv failed (Debian/Ubuntu: install python3-venv); see $LOG"; exit 2; }
  BIN=.venv/bin; [ -d .venv/Scripts ] && BIN=.venv/Scripts
  "$BIN/python" -m pip install -q -e . >>"$LOG" 2>&1 || { say "pip install -e . failed (network? see $LOG)"; exit 2; }
  "$BIN/python" "$REPO/scripts/preflight.py" --installed 2>&1 | tee -a "$LOG"
  [ "${PIPESTATUS[0]}" = 0 ] || { say "the venv lacks Harbor 0.25.x or tfactory; see $LOG"; exit 2; }
  say "tfactory prepare"
  "$BIN/tfactory" prepare --repo "$LINKED" --commit "$COMMIT" 2>&1 | tee -a "$LOG"
  CODE=${PIPESTATUS[0]}
  if [ "$CODE" = 0 ]; then
    say "tfactory run --count 5 (strict replay)"
    "$BIN/tfactory" run --repo "$LINKED" --count 5 ${RUN_OPTS[@]+"${RUN_OPTS[@]}"} 2>&1 | tee -a "$LOG"
    CODE=${PIPESTATUS[0]}
    "$BIN/tfactory" report >>"$LOG" 2>&1
  fi
fi
say "pipeline exit code: $CODE"

CHANGED_TASKS="$(git -c core.autocrlf=false status --porcelain -- tasks)"
git show HEAD:evidence/stages/llm-requests.json > "$WORK/recorded-requests.json"
RESULT="$(CODE="$CODE" MODE="$MODE" CHANGED_TASKS="$CHANGED_TASKS" START="$START" WORK="$WORK" "$PY" - <<'EOF'
import json, os, subprocess, time
s = json.load(open("evidence/run-summary.json", encoding="utf-8"))
rec = [r["request"] for r in json.load(open(os.path.join(os.environ["WORK"], "recorded-requests.json"), encoding="utf-8"))]
rep = [r["request"] for r in json.load(open("evidence/stages/llm-requests.json", encoding="utf-8"))]
changed_ev = [l for l in subprocess.run(["git", "-c", "core.autocrlf=false", "status", "--porcelain", "--", "evidence"],
              capture_output=True, text=True).stdout.splitlines() if any(k in l for k in ("test_lists.json", "offline.json", "mutation.json"))]
run = s.get("llm_this_run", {})
checks = {
    "five tasks built": len(s.get("built", [])) == 5,
    "nop 0.0 and oracle 1.0 for every task": all(b["nop"] == 0.0 and b["oracle"] == 1.0 for b in s.get("built", [])),
    "no live model call": run.get("live_calls") == 0,
    "zero replay fallbacks": run.get("replay_fallbacks") == 0,
    "tasks/ byte-identical to the committed folders": not os.environ["CHANGED_TASKS"].strip(),
    "same model request sequence as the recorded run": rec == rep,
}
ok = os.environ["CODE"] == "0" and all(checks.values())
uname = os.uname() if hasattr(os, "uname") else None
docker = subprocess.run(["docker", "version", "--format", "{{.Server.Os}}/{{.Server.Arch}} Docker {{.Server.Version}}"],
                        capture_output=True, text=True).stdout.strip()
out = {"result": "PASS" if ok else "FAIL", "mode": "container (scripts/docker-run.sh all)" if os.environ["MODE"] == "docker" else "native venv",
       "repository_head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
       "pipeline_exit_code": int(os.environ["CODE"]), "minutes": round((time.time() - int(os.environ["START"])) / 60, 1),
       "checks": checks, "changed_task_files": os.environ["CHANGED_TASKS"].splitlines(), "changed_evidence_results": changed_ev,
       "model_requests": {"recorded": len(rec), "replayed": len(rep), "exact_cache_hits": run.get("exact_cache_hits"),
                          "replay_fallbacks": run.get("replay_fallbacks")},
       "host": f"{' '.join([uname.sysname, uname.release, uname.machine]) if uname else os.name}; {docker}"}
json.dump(out, open(os.path.join(os.environ["WORK"], "verify-result.json"), "w"), indent=1)
for k, v in checks.items():
    print(f"[verify] {k:<50} {'yes' if v else 'NO'}")
print(f"[verify] model requests: {len(rec)} recorded, {len(rep)} replayed, {run.get('exact_cache_hits')} exact cache hits")
print(f"[verify] {out['result']} in {out['minutes']} minutes (details: {os.path.join(os.environ['WORK'], 'verify-result.json')})")
EOF
)"
echo "$RESULT" | tee -a "$LOG"
if [ -n "${EVIDENCE_DIR:-}" ]; then
  case "$EVIDENCE_DIR" in /*) DEST="$EVIDENCE_DIR" ;; *) DEST="$REPO/$EVIDENCE_DIR" ;; esac
  mkdir -p "$DEST"
  cp "$LOG" "$DEST/verify-$MODE-$(uname -s | tr 'A-Z' 'a-z' | cut -d_ -f1).log"
  cp "$WORK/verify-result.json" "$DEST/verify-$MODE-$(uname -s | tr 'A-Z' 'a-z' | cut -d_ -f1).json"
fi
echo "$RESULT" | grep -q "\] PASS in" && exit 0 || exit 1

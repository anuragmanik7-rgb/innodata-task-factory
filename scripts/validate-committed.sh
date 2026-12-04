#!/usr/bin/env bash
# Re-run the organizers' validation matrix on the committed task folders, exactly as README.md gives it:
#   harbor run -p tasks/click-cf19179/<task-id> -a nop|oracle -k 1 -o <out> --no-delete -y
# One task and one agent at a time, into a fresh output folder. Writes evidence/final-check/summary.json and the log.
# No API key is needed (nop and oracle make no model calls).
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
BIN=.venv/bin; [ -d .venv/Scripts ] && BIN=.venv/Scripts
HARBOR="$BIN/harbor"
OUT="out/final-check-$(date +%Y%m%d-%H%M%S)"
EV=evidence/final-check
mkdir -p "$EV"
LOG="$EV/validate.log"
: > "$LOG"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
echo "[validate] repository HEAD $(git rev-parse HEAD); output folder $OUT; $("$HARBOR" --version 2>&1 | tail -1)" | tee -a "$LOG"
for task in tasks/click-cf19179/*/; do
  id="$(basename "$task")"
  for agent in nop oracle; do
    start=$(date +%s)
    echo "[validate] harbor run -p tasks/click-cf19179/$id -a $agent -k 1 -o $OUT/$id/$agent --no-delete -y" | tee -a "$LOG"
    "$HARBOR" run -p "tasks/click-cf19179/$id" -a "$agent" -k 1 -o "$OUT/$id/$agent" --no-delete -y >> "$LOG" 2>&1
    code=$?
    reward="$(find "$OUT/$id/$agent" -path '*verifier/reward.txt' -exec cat {} \; 2>/dev/null | head -1)"
    echo "[validate] $id $agent: exit $code, reward ${reward:-none}, $(( $(date +%s) - start ))s" | tee -a "$LOG"
    echo "$id $agent $code ${reward:-none}" >> "$EV/.rows"
  done
done
"$BIN/python" - "$EV" "$OUT" <<'EOF'
import json, subprocess, sys
ev, out = sys.argv[1], sys.argv[2]
rows = [l.split() for l in open(f"{ev}/.rows", encoding="utf-8") if l.strip()]
res = {}
for task, agent, code, reward in rows:
    res.setdefault(task, {})[agent] = None if reward == "none" else float(reward)
ok = all(v.get("nop") == 0.0 and v.get("oracle") == 1.0 for v in res.values()) and len(res) == 5
json.dump({"result": "PASS" if ok else "FAIL", "repository_head": subprocess.run(["git", "rev-parse", "HEAD"],
           capture_output=True, text=True).stdout.strip(), "command": "harbor run -p tasks/click-cf19179/<task> -a <nop|oracle> -k 1 -o <fresh folder> --no-delete -y",
           "output_folder": out, "rewards": res}, open(f"{ev}/summary.json", "w"), indent=1)
print("[validate]", "PASS" if ok else "FAIL", json.dumps(res))
EOF
rm -f "$EV/.rows"

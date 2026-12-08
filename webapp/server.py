#!/usr/bin/env python3
"""tfactory live: a small web front end that runs the real task-factory pipeline on this machine.

Standard library only (http.server + threads + subprocess); no web framework. Every job runs the unchanged
`tfactory` command line in its own clone of the repository, so jobs cannot disturb the committed evidence or each other.

Job kinds
  generate  live: build a NEW task from an untried feature idea with Claude (needs the API key; counts against the cap)
  validate  the organizers' checks on a task: harbor lint, nop (expect 0.0) and oracle (expect 1.0); no model calls
  solve     live: a real coding agent (Claude Code) tries to solve a task through Harbor (counts against the cap)
  replay    rebuild the submitted task set from the recorded model answers; no API key at all
  setup     one-time warm-up after a deploy: prepare (baseline suite in Docker) + mine (recorded answers)

The API key is read from Google Secret Manager through the VM's metadata server (or from ANTHROPIC_API_KEY when run
locally), kept in memory only, handed only to live jobs, and scrubbed from anything the site shows.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("TF_REPO", HERE.parent)).resolve()          # clean checkout: committed tasks + recorded answers
DATA = Path(os.environ.get("TF_DATA", REPO.parent / "tfactory-webdata")).resolve()
CLICK = Path(os.environ.get("TF_CLICK", REPO.parent / "click-src")).resolve()
PYTHON = os.environ.get("TF_PYTHON", sys.executable)
SITE_BUDGET = float(os.environ.get("TF_SITE_BUDGET_USD", "40"))
HOST = os.environ.get("TF_HOST", "127.0.0.1")
PORT = int(os.environ.get("TF_PORT", "8080"))
GCP_PROJECT = os.environ.get("TF_GCP_PROJECT", "")
SECRET_NAME = os.environ.get("TF_SECRET", "anthropic-api-key")
LIVE_PER_IP_PER_DAY = int(os.environ.get("TF_LIVE_PER_IP_PER_DAY", "3"))
COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
TASKS_SUB = Path("tasks") / "click-cf19179"
BASE_RUN = DATA / "base-run"
JOBS = DATA / "jobs"
STATIC = HERE / "static"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
JOB_RE = re.compile(r"^[a-f0-9]{10}$")

# Worst-case reservation per live job (USD); the pipeline's own hard cap enforces it call by call.
ALLOWANCE = {"generate-one": 4.0, "generate-auto-per-task": 4.0, "solve": 0.7}
TIMEOUT = {"generate": 3 * 3600, "replay": 3 * 3600, "setup": 3600, "validate": 1800, "solve": 2700}
QUEUE_OF = {"generate": "heavy", "replay": "heavy", "setup": "heavy", "validate": "light", "solve": "light"}

LOCK = threading.RLock()
WAKE = threading.Condition(LOCK)
JOBS_MEM: dict[str, dict] = {}
PROCS: dict[str, subprocess.Popen] = {}


# --------------------------------------------------------------------------------------------------------------- utils
def now() -> float:
    return time.time()


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def ledger_total(path: Path) -> tuple[float, int]:
    total, lines = 0.0, 0
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                lines += 1
                try:
                    total += float(json.loads(line).get("cost_usd", 0) or 0)
                except ValueError:
                    pass
    return total, lines


def new_ledger_cost(path: Path, skip_lines: int) -> float:
    total = 0.0
    if path.exists():
        rows = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        for line in rows[skip_lines:]:
            try:
                total += float(json.loads(line).get("cost_usd", 0) or 0)
            except ValueError:
                pass
    return total


# ------------------------------------------------------------------------------------------------------------ API key
_KEY: dict = {"value": None, "at": 0.0, "error": ""}


def api_key() -> str | None:
    """The key from Secret Manager (metadata-server token), cached for ten minutes; never logged or returned."""
    with LOCK:
        if _KEY["value"] and now() - _KEY["at"] < 600:
            return _KEY["value"]
    value, error = None, ""
    if os.environ.get("ANTHROPIC_API_KEY") and not GCP_PROJECT:
        value = os.environ["ANTHROPIC_API_KEY"].strip()
    elif GCP_PROJECT:
        try:
            req = urllib.request.Request(
                "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
                headers={"Metadata-Flavor": "Google"})
            token = json.loads(urllib.request.urlopen(req, timeout=5).read())["access_token"]
            req = urllib.request.Request(
                f"https://secretmanager.googleapis.com/v1/projects/{GCP_PROJECT}/secrets/{SECRET_NAME}/versions/latest:access",
                headers={"Authorization": f"Bearer {token}"})
            payload = json.loads(urllib.request.urlopen(req, timeout=10).read())["payload"]["data"]
            value = base64.b64decode(payload).decode("utf-8").strip() or None
        except Exception as exc:  # noqa: BLE001 - reported as a status, never with the key
            error = f"{type(exc).__name__}"
    with LOCK:
        _KEY.update(value=value, at=now(), error=error if not value else "")
    return value


def scrub(text: str) -> str:
    key = _KEY.get("value")
    if key and len(key) > 8:
        text = text.replace(key, "[key hidden]")
    return re.sub(r"sk-ant-[A-Za-z0-9_\-]{8,}", "[key hidden]", text)


# ------------------------------------------------------------------------------------------------------- repo facts
def committed_ids() -> list[str]:
    root = REPO / TASKS_SUB
    return sorted(p.name for p in root.iterdir() if (p / "task.toml").exists()) if root.exists() else []


def committed_summary() -> dict:
    return read_json(REPO / "evidence" / "run-summary.json", {}) or {}


def all_ideas() -> list[dict]:
    # the committed run's full candidate list (both mining rounds); the base run's candidates.json holds only the first
    mined = read_json(REPO / "evidence" / "stages" / "mining.json") or read_json(BASE_RUN / "candidates.json", {}) or {}
    out = []
    for c in mined.get("accepted", []):
        out.append({k: c.get(k) for k in ("id", "title", "axis", "change_kind", "mechanic", "summary")})
    return out


def attempted_ids() -> set[str]:
    done = set(committed_ids())
    for entry in committed_summary().get("log", []):
        done.add(entry.get("id"))
    with LOCK:
        for job in JOBS_MEM.values():
            if job["kind"] == "generate" and job["status"] in ("done", "failed", "running", "queued"):
                done.update(job.get("result", {}).get("attempted", []))
                if job["params"].get("idea") not in (None, "auto"):
                    done.add(job["params"]["idea"])
    return {d for d in done if d}


def untried_ideas() -> list[dict]:
    tried = attempted_ids()
    return [i for i in all_ideas() if i["id"] not in tried]


# ------------------------------------------------------------------------------------------------------------- budget
def site_spent() -> float:
    with LOCK:
        return round(sum(j.get("cost_usd", 0.0) for j in JOBS_MEM.values()), 4)


def site_reserved() -> float:
    with LOCK:
        return round(sum(j.get("reserve_usd", 0.0) for j in JOBS_MEM.values() if j["status"] in ("queued", "running")), 4)


def budget_view() -> dict:
    spent, reserved = site_spent(), site_reserved()
    return {"cap": SITE_BUDGET, "spent": spent, "reserved": reserved, "left": round(max(SITE_BUDGET - spent - reserved, 0), 2)}


# --------------------------------------------------------------------------------------------------------------- jobs
def job_dir(jid: str) -> Path:
    return JOBS / jid


def save_job(job: dict) -> None:
    write_json(job_dir(job["id"]) / "job.json", job)


def public_job(job: dict) -> dict:
    keys = ("id", "kind", "title", "params", "status", "created", "started", "finished", "cost_usd", "result",
            "error", "live", "queue")
    out = {k: job.get(k) for k in keys}
    out["position"] = queue_position(job)
    try:
        out["eta_seconds"] = eta_seconds(job)
    except Exception:  # noqa: BLE001 - an estimate must never break the page
        out["eta_seconds"] = None
    return out


# ------------------------------------------------------------------------------------------- progress and time left
PROG_RE = re.compile(r"^\[tfactory\s+(\d+):(\d\d)\] (.*)$")
# Typical seconds per pipeline step, measured on the live runs on this machine and padded a little.
STEP_SECONDS = {"mine": 10, "select": 2, "gate": 10, "contract": 45, "tests": 30, "reference solution": 130,
                "mutation-guided": 110, "instruction": 100, "package": 85, "validate": 120, "offline check": 15,
                "mutation testing": 95}
BUILD_STEPS = ["gate", "contract", "tests", "reference solution", "mutation-guided", "instruction", "package",
               "validate", "offline check", "mutation testing"]
FLAT_SECONDS = {"validate": 240, "solve": 720, "setup": 480}
LOG_TIDY = [("the judges' nop and oracle runs", "the Harbor nop and oracle runs")]
_PROG_CACHE: dict[str, tuple[int, list[str]]] = {}


def tidy(text: str) -> str:
    text = scrub(text)
    for a, b in LOG_TIDY:
        text = text.replace(a, b)
    return text


def step_key(msg: str) -> str | None:
    name = re.sub(r" \.\.\.$", "", msg.strip())
    name = re.sub(r" (done in|stopped after) .*$", "", name).split(":")[0].strip()
    return next((k for k in STEP_SECONDS if name.startswith(k)), None)


def progress_lines(jid: str) -> list[str]:
    """The pipeline's progress lines of a job's log, read incrementally."""
    path = job_dir(jid) / "log.txt"
    try:
        size = path.stat().st_size
    except OSError:
        return []
    pos, lines = _PROG_CACHE.get(jid, (0, []))
    if size > pos:
        with path.open("rb") as fh:
            fh.seek(pos)
            data = fh.read()
        cut = data.rfind(b"\n") + 1
        lines = lines + [ln for ln in tidy(data[:cut].decode("utf-8", errors="replace")).splitlines()
                         if ln.startswith("[tfactory") or ln.startswith("[site]")]
        _PROG_CACHE[jid] = (pos + cut, lines)
    return lines


def eta_seconds(job: dict) -> int | None:
    """Rough time left for a running job, from the steps still to come and their typical length."""
    if job.get("status") != "running" or not job.get("started"):
        return None
    kind, p, t = job["kind"], job.get("params") or {}, now()
    if kind in FLAT_SECONDS:
        return int(max(FLAT_SECONDS[kind] - (t - job["started"]), 30))
    multi = (kind == "generate" and p.get("idea") == "auto") or (kind == "replay" and p.get("scope") == "all")
    total = 5 if kind == "replay" and p.get("scope") == "all" else int(p.get("count") or 1) if multi else 1
    order = (["mine", "select"] if multi else []) + BUILD_STEPS
    cur, cur_start, last, built = None, 0, None, 0
    for line in progress_lines(job["id"]):
        m = PROG_RE.match(line)
        if not m:
            continue
        at, msg = int(m[1]) * 60 + int(m[2]), m[3]
        if msg.strip().startswith("built:"):
            built += 1
            continue
        k = step_key(msg)
        if not k or msg.startswith("  "):
            continue
        if msg.endswith(" ..."):
            cur, cur_start, last = k, at, k
        elif k == cur:
            cur = None
    left = 0.0 if job.get("cmd_started") else 20.0   # still cloning
    if cur:
        in_step = t - job.get("cmd_started", job["started"]) - cur_start
        left += max(STEP_SECONDS[cur] - in_step, 0.2 * STEP_SECONDS[cur])
    rest = order[order.index(last) + 1:] if last in order else order
    left += sum(STEP_SECONDS[k] for k in rest)
    left += max(total - built - 1, 0) * sum(STEP_SECONDS[k] for k in BUILD_STEPS)
    return int(max(left, 30))


def queue_position(job: dict) -> int | None:
    if job["status"] != "queued":
        return None
    with LOCK:
        ahead = [j for j in JOBS_MEM.values() if j["queue"] == job["queue"] and j["status"] in ("queued", "running")
                 and j["created"] < job["created"]]
    return len(ahead)


def load_jobs() -> None:
    JOBS.mkdir(parents=True, exist_ok=True)
    for path in JOBS.glob("*/job.json"):
        job = read_json(path)
        if not job:
            continue
        if job["status"] == "running":
            job["status"], job["error"], job["finished"] = "failed", "the server restarted while this job was running", now()
            job["reserve_usd"] = 0.0
            save_job(job)
        JOBS_MEM[job["id"]] = job


def client_ip(handler: BaseHTTPRequestHandler) -> str:
    fwd = handler.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[0].strip() if fwd else handler.client_address[0]) or "?"


def ip_hash(ip: str) -> str:
    return hashlib.sha256(("tfactory:" + ip).encode()).hexdigest()[:16]


class Refused(Exception):
    pass


def task_path(ref: str) -> tuple[Path, Path]:
    """ref 'c:<id>' (submitted task) or 'j:<job>:<id>' (made on this site) -> (task folder, evidence folder)."""
    parts = ref.split(":")
    if len(parts) == 2 and parts[0] == "c" and ID_RE.match(parts[1]) and parts[1] in committed_ids():
        return REPO / TASKS_SUB / parts[1], REPO / "evidence" / parts[1]
    if len(parts) == 3 and parts[0] == "j" and JOB_RE.match(parts[1]) and ID_RE.match(parts[2]):
        ws = job_dir(parts[1]) / "ws"
        tdir = ws / TASKS_SUB / parts[2]
        if (tdir / "task.toml").exists():
            return tdir, ws / "evidence" / parts[2]
    raise Refused("unknown task")


def create_job(body: dict, ip: str) -> dict:
    kind = body.get("kind")
    if kind not in ("generate", "validate", "solve", "replay"):
        raise Refused("unknown job kind")
    if not (BASE_RUN / "state.json").exists() and kind != "validate":
        if not any(j["kind"] == "setup" and j["status"] in ("queued", "running") for j in JOBS_MEM.values()):
            enqueue_setup()
    params: dict = {}
    reserve = 0.0
    live = kind in ("generate", "solve")
    if kind == "generate":
        idea = body.get("idea") or "auto"
        if idea != "auto":
            if not ID_RE.match(idea) or idea not in {i["id"] for i in untried_ideas()}:
                raise Refused("that feature idea was already built or tried; pick another one")
            count = 1
        else:
            count = int(body.get("count") or 1)
            if count not in (1, 2, 3):
                raise Refused("count must be 1, 2 or 3")
            if not untried_ideas():
                raise Refused("every feature idea in the queue has been tried")
        params = {"idea": idea, "count": count, "issue": bool(body.get("issue"))}
        reserve = ALLOWANCE["generate-one"] if idea != "auto" else ALLOWANCE["generate-auto-per-task"] * count + 2.0
        title = f"Make {'a new task' if count == 1 else f'{count} new tasks'}" + (f" ({idea})" if idea != "auto" else "")
    elif kind in ("validate", "solve"):
        ref = str(body.get("task") or "")
        task_path(ref)
        params = {"task": ref}
        reserve = ALLOWANCE["solve"] if kind == "solve" else 0.0
        title = ("Check " if kind == "validate" else "AI tries to solve ") + ref.split(":")[-1]
    else:
        scope = body.get("scope") or "one"
        if scope == "all":
            params = {"scope": "all"}
            title = "Rebuild all five submitted tasks from the recorded answers"
        else:
            tid = body.get("task_id") or "usage-error-hints"
            if tid not in committed_ids():
                raise Refused("unknown task")
            params = {"scope": "one", "task_id": tid}
            title = f"Rebuild {tid} from the recorded answers"
    ih = ip_hash(ip)
    with LOCK:
        mine = [j for j in JOBS_MEM.values() if j.get("ip") == ih]
        if sum(1 for j in mine if j["status"] in ("queued", "running")) >= 2:
            raise Refused("you already have two jobs waiting or running; wait for one to finish")
        if live:
            recent = [j for j in mine if j.get("live") and now() - j["created"] < 86400]
            if len(recent) >= LIVE_PER_IP_PER_DAY:
                raise Refused(f"limit of {LIVE_PER_IP_PER_DAY} live jobs per visitor per day reached")
            if budget_view()["left"] < reserve:
                raise Refused("the live budget for this site is used up; validation and replay still work")
            if not api_key():
                raise Refused("the API key is not available on the server yet; validation and replay still work")
        jid = secrets.token_hex(5)
        job = {"id": jid, "kind": kind, "title": title, "params": params, "status": "queued", "created": now(),
               "started": None, "finished": None, "cost_usd": 0.0, "reserve_usd": reserve, "result": {}, "error": "",
               "live": live, "queue": QUEUE_OF[kind], "ip": ih, "token": secrets.token_hex(12)}
        JOBS_MEM[jid] = job
        save_job(job)
        WAKE.notify_all()
    return job


def enqueue_setup() -> None:
    with LOCK:
        jid = secrets.token_hex(5)
        job = {"id": jid, "kind": "setup", "title": "Warm-up after deploy: baseline the test suite in Docker",
               "params": {}, "status": "queued", "created": now(), "started": None, "finished": None, "cost_usd": 0.0,
               "reserve_usd": 0.0, "result": {}, "error": "", "live": False, "queue": "heavy", "ip": "system",
               "token": secrets.token_hex(12)}
        JOBS_MEM[jid] = job
        save_job(job)
        WAKE.notify_all()


def stop_job(jid: str, token: str) -> None:
    with LOCK:
        job = JOBS_MEM.get(jid)
        if not job or not secrets.compare_digest(job.get("token", ""), token or ""):
            raise Refused("not your job")
        if job["status"] == "queued":
            job.update(status="stopped", finished=now(), reserve_usd=0.0, error="stopped by the visitor")
            save_job(job)
            return
        proc = PROCS.get(jid)
    if proc and proc.poll() is None:
        with LOCK:
            job["stop_requested"] = True
        try:
            os.killpg(proc.pid, signal.SIGTERM)  # type: ignore[attr-defined]
        except (AttributeError, ProcessLookupError, PermissionError):
            proc.terminate()


# ------------------------------------------------------------------------------------------------------- job runner
def prepare_workspace(job: dict) -> Path:
    ws = job_dir(job["id"]) / "ws"
    if ws.exists():
        shutil.rmtree(ws, ignore_errors=True)
    subprocess.run(["git", "clone", "-q", str(REPO), str(ws)], check=True, capture_output=True, timeout=600)
    if BASE_RUN.exists():
        shutil.copytree(BASE_RUN, ws / "runs" / "current", dirs_exist_ok=True)
        mining = REPO / "evidence" / "stages" / "mining.json"
        if mining.exists() and job["kind"] in ("generate", "replay"):  # `build --id` looks the idea up here
            shutil.copyfile(mining, ws / "runs" / "current" / "candidates.json")
    ref = job["params"].get("task", "")
    if ref.startswith("j:"):
        src, _ = task_path(ref)
        dst = ws / TASKS_SUB / src.name
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst)
    return ws


def commands_for(job: dict, ws: Path) -> list[list[str]]:
    tf = [PYTHON, "-m", "tfactory", "--run-dir", str(ws / "runs" / "current")]
    click = str(CLICK)
    p, kind = job["params"], job["kind"]
    if kind == "setup":
        return [tf + ["prepare", "--repo", click, "--commit", COMMIT], tf + ["mine", "--repo", click]]
    if kind == "validate":
        return [tf + ["validate", "--task", str(ws / TASKS_SUB / p["task"].split(":")[-1])]]
    if kind == "solve":
        tid = p["task"].split(":")[-1]
        return [tf + ["agent-run", "--task", str(ws / TASKS_SUB / tid), "--max-budget-usd", "0.6",
                      "--label", f"live-{job['id']}", "--agent-setup-timeout-multiplier", "3.0"]]
    if kind == "replay":
        opts = committed_summary().get("options", {})
        if p["scope"] == "all":
            cmd = tf + ["run", "--repo", click, "--count", "5"]
            for x in opts.get("exclude", []):
                cmd += ["--exclude", x]
            for x in opts.get("issue_style", []):
                cmd += ["--issue-style", x]
            return [cmd]
        cmd = tf + ["build", "--repo", click, "--id", p["task_id"]]
        if p["task_id"] in opts.get("issue_style", []):
            cmd.append("--issue-style")
        return [cmd]
    # generate
    if p["idea"] != "auto":
        cmd = tf + ["build", "--repo", click, "--id", p["idea"]]
        if p.get("issue"):
            cmd.append("--issue-style")
        return [cmd]
    cmd = tf + ["run", "--repo", click, "--count", str(p["count"])]
    untried = {i["id"] for i in untried_ideas()}
    for i in all_ideas():
        if i["id"] not in untried:
            cmd += ["--exclude", i["id"]]
    if p.get("issue"):
        for i in sorted(untried):
            cmd += ["--issue-style", i]
    return [cmd]


def job_env(job: dict, ws: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    venv_bin = str(Path(PYTHON).parent)
    env.update(PYTHONPATH=str(ws), PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PATH=venv_bin + os.pathsep + env.get("PATH", ""),
               TFACTORY_MODEL="claude-sonnet-5-5", NO_COLOR="1", PYTHON_COLORS="0", TERM="dumb")
    committed = ledger_total(ws / "evidence" / "llm_ledger.jsonl")[0] + ledger_total(ws / "evidence" / "solver_ledger.jsonl")[0]
    if job["live"]:
        env["TFACTORY_LLM_MODE"] = "auto"
        env["ANTHROPIC_API_KEY"] = api_key() or ""
        allowance = min(job["reserve_usd"], max(SITE_BUDGET - site_spent(), 0.0))
        env["TFACTORY_BUDGET_USD"] = f"{committed + allowance:.4f}"
    else:
        env["TFACTORY_LLM_MODE"] = "replay"
        env["TFACTORY_BUDGET_USD"] = f"{committed:.4f}"
    return env


def collect_results(job: dict, ws: Path) -> dict:
    res: dict = {"tasks": [], "failed": [], "attempted": []}
    kind, p = job["kind"], job["params"]
    since = job.get("ws_ready") or job["started"]  # files older than the clone are the committed ones

    def fresh(path: Path) -> bool:
        return path.exists() and path.stat().st_mtime > since

    summary = read_json(ws / "evidence" / "run-summary.json") if kind in ("generate", "replay") else None
    run_ran = summary is not None and fresh(ws / "evidence" / "run-summary.json")
    ids: list[str] = []
    if run_ran and ((kind == "generate" and p.get("idea") == "auto") or (kind == "replay" and p.get("scope") == "all")):
        for b in summary.get("built", []):
            ids.append(b["id"])
        for entry in summary.get("log", []):
            res["attempted"].append(entry["id"])
            if entry.get("status") == "failed":
                res["failed"].append({"id": entry["id"], "reason": scrub(str(entry.get("reason", "")))[:700]})
        res["llm"] = summary.get("llm_this_run")
    elif kind in ("generate", "replay"):
        tid = p.get("idea") if kind == "generate" else p.get("task_id")
        res["attempted"].append(tid)
        ids.append(tid)
    elif kind in ("validate", "solve"):
        ids.append(p["task"].split(":")[-1])
    for tid in ids:
        tdir, edir = ws / TASKS_SUB / tid, ws / "evidence" / tid
        val = read_json(edir / "validation.json", {}) or {}
        if kind == "validate" and not fresh(edir / "validation.json"):
            continue
        if kind in ("generate", "replay") and not (fresh(edir / "validation.json") and (tdir / "task.toml").exists()):
            if kind == "generate" and p.get("idea") != "auto":
                res["failed"].append({"id": tid, "reason": "the build stopped before the task passed validation (see the log)"})
            continue
        entry = {"id": tid, "ref": f"j:{job['id']}:{tid}" if kind in ("generate", "replay") else p.get("task"),
                 "lint": (val.get("lint") or {}).get("ok"), "nop": (val.get("nop") or {}).get("reward"),
                 "oracle": (val.get("oracle") or {}).get("reward"), "passed": val.get("passed")}
        mut = read_json(edir / "mutation.json")
        if mut and kind != "validate":
            entry["mutation"] = {k: mut.get(k) for k in ("killed", "total", "score")}
        off = read_json(edir / "offline.json")
        if off and kind != "validate":
            entry["offline"] = off.get("passed")
        if kind == "solve":
            sm = read_json(edir.parent / "agent-runs" / tid / f"live-{job['id']}" / "summary.json") or \
                 read_json(ws / "evidence" / "agent-runs" / tid / f"live-{job['id']}" / "summary.json") or {}
            trials = sm.get("trials", [])
            entry = {"id": tid, "ref": p.get("task"), "agent": sm.get("agent"), "model": sm.get("model"),
                     "reward": trials[0].get("reward") if trials else None,
                     "cost_usd": ((trials[0].get("usage") or {}).get("cost_usd") if trials else None),
                     "f2p_failed": len(trials[0].get("fail_to_pass_failed") or []) if trials else None,
                     "f2p_total": trials[0].get("fail_to_pass_total") if trials else None,
                     "seconds": sm.get("seconds")}
        res["tasks"].append(entry)
    return res


# ---------------------------------------------------------------------------------------------------- job report
STEP_EXPLAIN = {
    "mine": "The AI suggests new features for click; ideas that already exist upstream are thrown away.",
    "select": "The ideas are ranked on quality; ideas that were already built are skipped.",
    "gate": "The idea is checked to be really new and different from the tasks we already have.",
    "contract": "The AI writes down exactly how the new feature must look and behave.",
    "tests": "Hidden tests are written from that plan only, then checked for weak or vague assertions.",
    "reference solution": "The AI writes a working answer; each failing test is fed back until everything passes.",
    "mutation-guided": "The answer is broken on purpose; if the tests miss a break, they are made stricter.",
    "instruction": "The task text for the solving AI is written and reviewed: everything the tests check must be in it.",
    "package": "Everything is packed into a standard Harbor task folder, and the test lists are recorded.",
    "validate": "Harbor lint, then the no-change run (must score 0.0) and the reference run (must score 1.0).",
    "offline check": "The hidden tests run again with Docker networking switched off.",
    "mutation testing": "Many slightly broken answers are tried; good tests catch almost all of them.",
}
KIND_WORDS = {"generate": "Make a new task (live AI)", "replay": "Rebuild from the recorded answers",
              "validate": "Check a task with Harbor", "solve": "An AI agent tries to solve a task"}
STATUS_WORDS = {"done": "Finished", "failed": "Did not finish", "stopped": "Stopped by the user"}


def _h(x) -> str:
    import html
    return html.escape(str(x if x is not None else "–"))


def _when(ts) -> str:
    return time.strftime("%d %b %Y, %H:%M:%S UTC", time.gmtime(ts)) if ts else "–"


def _mins(secs) -> str:
    if secs is None:
        return "–"
    secs = int(round(secs))
    return f"{secs // 60} min {secs % 60:02d} s" if secs >= 60 else f"{secs} s"


def _ok(flag) -> str:
    return '<b class="ok">✔ pass</b>' if flag else ('<b class="bad">✘ fail</b>' if flag is not None else "–")


def report_steps(lines: list[str]) -> str:
    rows: list[dict] = []
    open_: dict[str, dict] = {}
    for line in lines:
        m = PROG_RE.match(line)
        if not m:
            continue
        at, msg = f"{m[1]}:{m[2]}", m[3]
        if re.match(r"\[\d+/\d+\] building ", msg):
            rows.append({"head": "Building idea " + msg.split("building ", 1)[1]})
            continue
        k = step_key(msg)
        if msg.startswith("  "):
            target = next((r for r in reversed(rows) if "key" in r), None)
            if target is not None:
                target["notes"].append(msg.strip()[:500])
            continue
        done = re.search(r" (done in|stopped after) (\d+)s", msg)
        if k and done and k in open_:
            row = open_.pop(k)
            row["status"], row["secs"] = ("done" if done[1] == "done in" else "failed"), int(done[2])
            continue
        if k and msg.endswith(" ..."):
            row = {"key": k, "what": msg[:-4], "at": at, "status": "cut", "secs": None, "notes": []}
            rows.append(row)
            open_[k] = row
            continue
        rows.append({"head": msg})
    if not rows:
        return "<p>This job runs a single command; its result is shown below.</p>"
    out = ['<table><tr><th>Started at</th><th>Step</th><th>What it does</th><th>Time</th><th>Result</th></tr>']
    for r in rows:
        if "head" in r:
            out.append(f'<tr class="head"><td colspan="5">{_h(r["head"])}</td></tr>')
            continue
        res = {"done": '<b class="ok">✔ done</b>', "failed": '<b class="bad">✘ stopped</b>',
               "cut": "job ended here"}[r["status"]]
        notes = "".join(f"<div class='note'>{_h(n)}</div>" for n in r["notes"])
        out.append(f"<tr><td>{_h(r['at'])}</td><td><b>{_h(r['what'])}</b>{notes}</td>"
                   f"<td>{_h(STEP_EXPLAIN.get(r['key'], ''))}</td><td>{_mins(r['secs'])}</td><td>{res}</td></tr>")
    out.append("</table>")
    return "".join(out)


def report_task(job: dict, entry: dict) -> str:
    kind, tid = job["kind"], entry["id"]
    ws = job_dir(job["id"]) / "ws"
    tdir, edir = ws / TASKS_SUB / tid, ws / "evidence" / tid
    if not (tdir / "task.toml").exists():
        try:
            tdir, _ = task_path(entry.get("ref") or "")
        except Refused:
            pass
    out = [f"<h2>Task: {_h(tid)}</h2>"]
    desc = toml_description(tdir)
    if desc:
        out.append(f"<p class='lead'>{_h(desc)}</p>")
    if kind == "solve":
        sm = read_json(ws / "evidence" / "agent-runs" / tid / f"live-{job['id']}" / "summary.json") or {}
        tr = (sm.get("trials") or [{}])[0]
        failed = tr.get("fail_to_pass_failed") or []
        out.append("<h3>The AI agent's attempt</h3><table>"
                   f"<tr><th>Agent</th><td>{_h(sm.get('agent'))}</td></tr>"
                   f"<tr><th>Model</th><td>{_h(sm.get('model'))}</td></tr>"
                   f"<tr><th>Score from the hidden tests</th><td><b>{_h(tr.get('reward'))}</b> out of 1.0</td></tr>"
                   f"<tr><th>New feature tests failed</th><td>{len(failed)} of {_h(tr.get('fail_to_pass_total'))}</td></tr>"
                   f"<tr><th>Agent cost</th><td>${(tr.get('usage') or {}).get('cost_usd') or 0:.2f}</td></tr>"
                   f"<tr><th>Agent time</th><td>{_mins(sm.get('seconds'))}</td></tr></table>")
        if failed:
            out.append("<p>Hidden tests the agent did not pass:</p><ul class='mono'>"
                       + "".join(f"<li>{_h(f)}</li>" for f in failed[:60]) + "</ul>")
        return "".join(out)
    val = read_json(edir / "validation.json") or {}
    lint, nop, ora = val.get("lint") or {}, val.get("nop") or {}, val.get("oracle") or {}
    rows = [("Format check", f"<code>harbor lint {tid}</code>", "The folder follows the official Harbor 0.25 task format.",
             "clean", "clean" if lint.get("ok") else ("issues" if lint else "–"), lint.get("ok"), None),
            ("No-change run", f"<code>harbor run -p {tid} -a nop -k 1</code>",
             "With the code left untouched, the new hidden tests must fail.", "0.0", nop.get("reward"),
             nop.get("reward") == 0 if nop else None, nop.get("seconds")),
            ("Reference run", f"<code>harbor run -p {tid} -a oracle -k 1</code>",
             "With our reference answer applied, every hidden test must pass.", "1.0", ora.get("reward"),
             ora.get("reward") == 1 if ora else None, ora.get("seconds"))]
    off = read_json(edir / "offline.json") if kind != "validate" else None
    if off:
        rows.append(("Offline re-run", "<code>docker run --network none</code>",
                     f"The {off.get('tests')} feature tests pass again with no internet.", "all pass",
                     f"{len(off.get('failed') or [])} failed", off.get("passed"), None))
    mut = read_json(edir / "mutation.json") if kind != "validate" else None
    if mut:
        rows.append(("Broken-answer test", "mutation testing of the reference answer",
                     "Small deliberate bugs are put into the answer; strong tests catch most of them.", "most caught",
                     f"{mut.get('killed')} of {mut.get('total')} caught ({round(100 * (mut.get('score') or 0))}%)",
                     "measured", None))
    out.append("<h3>Tests and checks we ran</h3><table><tr><th>Check</th><th>What it proves</th>"
               "<th>Expected</th><th>Got</th><th>Time</th><th>Result</th></tr>")
    for name, cmd, why, exp, got, ok, secs in rows:
        res = "<b>measured</b>" if ok == "measured" else _ok(ok)
        out.append(f"<tr><td><b>{name}</b><div class='note'>{cmd}</div></td><td>{why}</td><td>{_h(exp)}</td>"
                   f"<td>{_h(got)}</td><td style='white-space:nowrap'>{_mins(secs)}</td><td>{res}</td></tr>")
    out.append("</table>")
    if lint and lint.get("output"):
        out.append(f"<pre>{_h(scrub(lint['output'])[:3000])}</pre>")
    f2p = read_json(tdir / "tests" / "fail_to_pass.json", []) or []
    p2p = read_json(tdir / "tests" / "pass_to_pass.json", []) or []
    if f2p or p2p:
        out.append(f"<h3>The hidden tests</h3><p><b>{len(f2p)}</b> new feature tests must go from failing to passing, and "
                   f"<b>{len(p2p)}</b> existing click tests must keep passing (so nothing else breaks).</p>"
                   "<details><summary>Show the new feature tests</summary><ul class='mono'>"
                   + "".join(f"<li>{_h(x)}</li>" for x in f2p) + "</ul></details>")
    if mut:
        ops = mut.get("operators") or {}
        out.append(f"<h3>Broken-answer test in detail</h3><p>{mut.get('total')} broken versions of the answer were tried; "
                   f"the tests caught <b>{mut.get('killed')}</b> (score {_h(mut.get('score'))}).</p>"
                   "<table><tr><th>Kind of break</th><th>Tried</th><th>Caught</th><th>Missed</th></tr>"
                   + "".join(f"<tr><td>{_h(k)}</td><td>{_h(v.get('sampled'))}</td><td>{_h(v.get('killed'))}</td>"
                             f"<td>{_h(v.get('survived'))}</td></tr>" for k, v in ops.items()) + "</table>")
        surv = (mut.get("survivor_triage") or {}).get("survivors") or []
        if surv:
            out.append("<p>Every missed break was reviewed:</p><table><tr><th>Where</th><th>Break</th><th>Verdict</th>"
                       "<th>Why</th></tr>" + "".join(
                           f"<tr><td class='mono'>{_h(s.get('file'))}:{_h(s.get('line'))}</td><td>{_h(s.get('operator'))}</td>"
                           f"<td>{_h(s.get('class'))}</td><td>{_h(s.get('reason'))}</td></tr>" for s in surv[:30])
                       + "</table>")
    try:
        instr = scrub((tdir / "instruction.md").read_text(encoding="utf-8"))[:20000]
        out.append("<details><summary>Show the task text the solving AI receives (instruction.md)</summary>"
                   f"<pre>{_h(instr)}</pre></details>")
    except OSError:
        pass
    return "".join(out)


def job_report(job: dict) -> str:
    r = job.get("result") or {}
    lines = progress_lines(job["id"])
    dur = (job.get("finished") or now()) - (job.get("started") or now())
    mode = ("Live: Claude Sonnet 5.5 through the Claude API" if job.get("live")
            else "No model calls" if job["kind"] == "validate" else "Recorded model answers (no API calls)")
    tasks = r.get("tasks") or []
    if job["kind"] == "solve":
        t0 = tasks[0] if tasks else {}
        verdict = (f"The AI agent scored {t0.get('reward')} out of 1.0 on the hidden tests." if t0
                   else "The agent run did not produce a score.")
    elif tasks:
        good = [t for t in tasks if t.get("nop") == 0 and t.get("oracle") == 1]
        verdict = f"{len(good)} of {len(tasks)} task(s) passed every Harbor check."
    else:
        verdict = "No task passed every check in this job" + (" (it was stopped)." if job["status"] == "stopped" else ".")
    parts = [f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Task Factory report · {_h(job['title'])}</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:15px/1.55 system-ui,Segoe UI,Arial,sans-serif;color:#1b1f24;max-width:1050px;margin:2rem auto;padding:0 1.2rem}}
h1{{margin:.2rem 0}}h2{{margin-top:2.2rem;border-bottom:2px solid #e3e7ec;padding-bottom:.3rem}}
table{{border-collapse:collapse;width:100%;margin:.6rem 0 1rem;font-size:.92rem}}th,td{{border:1px solid #dfe3e8;padding:.4rem .55rem;text-align:left;vertical-align:top}}
th{{background:#f4f6f8}}tr.head td{{background:#eef6ff;font-weight:600}}.ok{{color:#13803d}}.bad{{color:#b42318}}
.note{{color:#57606a;font-size:.85rem;word-break:break-word}}code,.mono,pre{{font-family:Consolas,Menlo,monospace;font-size:.85rem}}
pre{{background:#f6f8fa;border:1px solid #e3e7ec;padding:.8rem;white-space:pre-wrap;word-break:break-word}}
.big{{font-size:1.15rem;background:#f0faf3;border:1px solid #b7e1c3;padding:.8rem 1rem;border-radius:8px}}
.lead{{color:#3d444d}}summary{{cursor:pointer;color:#0b5cad;margin:.4rem 0}}small{{color:#57606a}}</style></head><body>
<small>Task Factory LIVE · Team Siblings · Innodata AI Hackathon, Track 1</small>
<h1>Job report: {_h(job['title'])}</h1>
<p class="big">{_h(verdict)}</p>
<table>
<tr><th>Job</th><td>{_h(KIND_WORDS.get(job['kind'], job['kind']))} · id {_h(job['id'])}</td></tr>
<tr><th>Outcome</th><td>{_h(STATUS_WORDS.get(job['status'], job['status']))}{(' · ' + _h(job.get('error'))) if job.get('error') else ''}</td></tr>
<tr><th>Repository</th><td>pallets/click, one of the three starter repositories allowed for Track 1 · release 8.5.1, commit <code>{COMMIT}</code></td></tr>
<tr><th>Started / finished</th><td>{_when(job.get('started'))} → {_when(job.get('finished'))} ({_mins(dur)})</td></tr>
<tr><th>Model</th><td>{_h(mode)}</td></tr>
<tr><th>Claude cost of this job</th><td>${(job.get('cost_usd') or 0):.2f}</td></tr>
<tr><th>Task format</th><td>Harbor 0.25 (checked with the Harbor command-line tool inside Docker)</td></tr>
</table>"""]
    for t in tasks:
        parts.append(report_task(job, t))
    if r.get("failed"):
        parts.append("<h2>Ideas that did not make it</h2><p>The factory drops an idea that fails any check instead of "
                     "fixing it by hand.</p><table><tr><th>Idea</th><th>Why it was dropped</th></tr>"
                     + "".join(f"<tr><td>{_h(f.get('id'))}</td><td>{_h(f.get('reason'))}</td></tr>" for f in r["failed"])
                     + "</table>")
    parts.append("<h2>What the factory did, step by step</h2>" + report_steps(lines))
    if r.get("llm"):
        llm = r["llm"]
        parts.append(f"<p><small>Model calls in this run: {_h(llm.get('live_calls', 0))} live, "
                     f"{_h(llm.get('exact_cache_hits', 0))} answered from the record, "
                     f"{_h(llm.get('replay_fallbacks', 0))} fallbacks.</small></p>")
    parts.append("<details><summary>Show the progress log</summary><pre>" + _h("\n".join(lines)) + "</pre></details>"
                 f"<p><small>Generated {_when(now())} by the live site. Source: "
                 "https://github.com/anuragmanik7-rgb/innodata-task-factory</small></p></body></html>")
    return "".join(parts)


def run_job(job: dict) -> None:
    log_path = job_dir(job["id"]) / "log.txt"
    with LOCK:
        job.update(status="running", started=now())
        save_job(job)
    ok, error = False, ""
    ws = None
    llm_skip = solver_skip = 0
    try:
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"[site] {job['title']}\n[site] preparing a fresh clone of the repository ...\n")
            log.flush()
            ws = prepare_workspace(job)
            time.sleep(1.1)  # file times after this point belong to the job
            job["ws_ready"] = now()
            llm_skip = ledger_total(ws / "evidence" / "llm_ledger.jsonl")[1]
            solver_skip = ledger_total(ws / "evidence" / "solver_ledger.jsonl")[1]
            env = job_env(job, ws)
            mode = "live (Claude Sonnet 5.5, API key from Secret Manager)" if job["live"] else "recorded model answers, no API key"
            log.write(f"[site] model mode: {mode}\n")
            log.flush()
            deadline = now() + TIMEOUT[job["kind"]]
            for cmd in commands_for(job, ws):
                shown = " ".join(c if not c.startswith(str(DATA)) else c.replace(str(DATA), "~") for c in cmd[1:])
                log.write(f"[site] $ python {shown}\n")
                log.flush()
                kwargs = {"start_new_session": True} if os.name != "nt" else {}
                job["cmd_started"] = now()
                proc = subprocess.Popen(cmd, cwd=ws, env=env, stdout=log, stderr=subprocess.STDOUT, **kwargs)
                with LOCK:
                    PROCS[job["id"]] = proc
                while proc.poll() is None:
                    time.sleep(2)
                    if now() > deadline:
                        log.write("[site] time limit reached, stopping\n")
                        stop_job(job["id"], job["token"])
                        proc.wait(30)
                        break
                    if job["live"]:
                        with LOCK:
                            job["cost_usd"] = round(new_ledger_cost(ws / "evidence" / "llm_ledger.jsonl", llm_skip)
                                                    + new_ledger_cost(ws / "evidence" / "solver_ledger.jsonl", solver_skip), 4)
                if proc.returncode != 0:
                    if job.get("stop_requested"):
                        error = "stopped"
                    elif job["kind"] == "validate":
                        error = "validation did not pass (see the log)"
                    else:
                        error = f"the pipeline exited with code {proc.returncode} (see the log)"
                    break
            else:
                ok = True
            if job["kind"] == "setup" and ok:
                if BASE_RUN.exists():
                    shutil.rmtree(BASE_RUN)
                shutil.copytree(ws / "runs" / "current", BASE_RUN, ignore=shutil.ignore_patterns("logs"))
            log.write(f"[site] finished: {'OK' if ok else error}\n")
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {scrub(str(exc))[:300]}"
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"[site] error: {error}\n")
    finally:
        with LOCK:
            PROCS.pop(job["id"], None)
            if ws is not None:
                job["cost_usd"] = round(new_ledger_cost(ws / "evidence" / "llm_ledger.jsonl", llm_skip)
                                        + new_ledger_cost(ws / "evidence" / "solver_ledger.jsonl", solver_skip), 4)
                try:
                    job["result"] = collect_results(job, ws)
                except Exception as exc:  # noqa: BLE001
                    job["result"] = {"tasks": [], "failed": [], "attempted": [], "note": f"results unreadable: {type(exc).__name__}"}
            built_ok = any(t.get("passed") or t.get("reward") is not None for t in job["result"].get("tasks", []))
            if job["kind"] == "generate" and not ok and built_ok:
                ok = True  # e.g. 1 of 2 requested tasks built: show what was made
            job.update(status="done" if ok else ("stopped" if job.get("stop_requested") else "failed"),
                       finished=now(), error="" if ok else error, reserve_usd=0.0)
            save_job(job)
            WAKE.notify_all()


def worker(queue: str) -> None:
    while True:
        with LOCK:
            while True:
                waiting = sorted((j for j in JOBS_MEM.values() if j["queue"] == queue and j["status"] == "queued"),
                                 key=lambda j: (j["kind"] != "setup", j["created"]))
                busy = any(j["queue"] == queue and j["status"] == "running" for j in JOBS_MEM.values())
                if waiting and not busy:
                    job = waiting[0]
                    if job["kind"] != "setup" and job["kind"] != "validate" and not (BASE_RUN / "state.json").exists():
                        setup = [j for j in JOBS_MEM.values() if j["kind"] == "setup" and j["status"] in ("queued", "running")]
                        if setup:
                            WAKE.wait(10)
                            continue
                    break
                WAKE.wait(10)
        run_job(job)


# ------------------------------------------------------------------------------------------------------ task details
def task_detail(ref: str) -> dict:
    tdir, edir = task_path(ref)

    def text(p: Path, limit: int = 60000) -> str:
        try:
            return scrub(p.read_text(encoding="utf-8", errors="replace"))[:limit]
        except OSError:
            return ""

    tests = sorted((tdir / "tests" / "feature").rglob("test_*.py"))
    f2p = read_json(tdir / "tests" / "fail_to_pass.json", []) or []
    p2p = read_json(tdir / "tests" / "pass_to_pass.json", []) or []
    mut = read_json(edir / "mutation.json") or {}
    agent = None
    for sm in sorted((REPO / "evidence" / "agent-runs" / tdir.name).glob("*/summary.json")) if ref.startswith("c:") else []:
        s = read_json(sm) or {}
        if s.get("trials"):
            agent = {"model": s.get("model"), "reward": s["trials"][0].get("reward"),
                     "cost_usd": (s["trials"][0].get("usage") or {}).get("cost_usd")}
    toml = text(tdir / "task.toml")
    desc = re.search(r'^description\s*=\s*"(.*)"', toml, re.M)
    return {
        "ref": ref, "id": tdir.name, "origin": "submitted" if ref.startswith("c:") else "made on this site",
        "description": desc.group(1) if desc else "",
        "instruction": text(tdir / "instruction.md"), "task_toml": toml,
        "patch": text(tdir / "solution" / "patch.diff", 120000),
        "tests": [{"name": t.name, "code": text(t, 80000)} for t in tests[:3]],
        "f2p": len(f2p), "p2p": len(p2p), "f2p_sample": f2p[:12],
        "validation": read_json(edir / "validation.json"), "offline": read_json(edir / "offline.json"),
        "mutation": {k: mut.get(k) for k in ("killed", "total", "score", "operators")} if mut else None,
        "survivors": [{k: s.get(k) for k in ("operator", "file", "line", "class", "reason")}
                      for s in (mut.get("survivor_triage") or {}).get("survivors", [])][:12] if mut else [],
        "solver": agent,
    }


def task_zip(ref: str) -> bytes:
    tdir, _ = task_path(ref)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(tdir.rglob("*")):
            if path.is_file():
                zf.write(path, Path(tdir.name) / path.relative_to(tdir))
    return buf.getvalue()


def toml_description(tdir: Path) -> str:
    try:
        m = re.search(r'^description\s*=\s*"(.*)"', (tdir / "task.toml").read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else ""
    except OSError:
        return ""


def library() -> list[dict]:
    out = []
    built = {b["id"]: b for b in committed_summary().get("built", [])}
    for tid in committed_ids():
        b = built.get(tid, {})
        out.append({"ref": f"c:{tid}", "id": tid, "origin": "submitted", "axis": b.get("axis"),
                    "description": toml_description(REPO / TASKS_SUB / tid),
                    "change_kind": b.get("change_kind"), "nop": b.get("nop"), "oracle": b.get("oracle"),
                    "mutation": b.get("mutation"), "created": None})
    with LOCK:
        jobs = sorted(JOBS_MEM.values(), key=lambda j: -j["created"])
    for job in jobs:
        if job["kind"] == "generate" and job["status"] == "done":
            for t in job["result"].get("tasks", []):
                if t.get("passed"):
                    out.append({"ref": t["ref"], "id": t["id"], "origin": "made on this site", "nop": t.get("nop"),
                                "description": toml_description(job_dir(job["id"]) / "ws" / TASKS_SUB / t["id"]),
                                "oracle": t.get("oracle"), "mutation": t.get("mutation"), "created": job["finished"]})
    return out


def docker_ok() -> bool:
    with LOCK:
        cached = getattr(docker_ok, "_c", (0.0, False))
        if now() - cached[0] < 60:
            return cached[1]
    try:
        ok = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    docker_ok._c = (now(), ok)  # type: ignore[attr-defined]
    return ok


def status() -> dict:
    with LOCK:
        running = [public_job(j) for j in JOBS_MEM.values() if j["status"] == "running"]
        queued = sum(1 for j in JOBS_MEM.values() if j["status"] == "queued")
    rev = ""
    try:
        rev = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    key_ok = api_key() is not None
    return {"budget": budget_view(), "docker": docker_ok(), "key": key_ok, "ready": (BASE_RUN / "state.json").exists(),
            "running": running, "queued": queued, "commit": rev, "repo_commit": COMMIT,
            "untried_ideas": len(untried_ideas()), "live_per_day": LIVE_PER_IP_PER_DAY}


# ------------------------------------------------------------------------------------------------------------ server
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".mp4": "video/mp4"}


class Handler(BaseHTTPRequestHandler):
    server_version = "tfactory-live"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quieter access log, no query strings
        sys.stderr.write(f"{self.command} {urlparse(self.path).path} {args[1] if len(args) > 1 else ''}\n")

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(self, body: bytes, ctype: str, extra: dict | None = None, cache: str = "no-cache"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        path = url.path
        try:
            if path == "/api/status":
                return self.send_json(status())
            if path == "/api/ideas":
                return self.send_json({"untried": untried_ideas(), "all": len(all_ideas())})
            if path == "/api/tasks":
                return self.send_json({"tasks": library(), "committed_options": committed_summary().get("options", {})})
            if path == "/api/task":
                return self.send_json(task_detail(q.get("ref", "")))
            if path == "/api/task.zip":
                ref = q.get("ref", "")
                data = task_zip(ref)
                name = ref.split(":")[-1]
                return self.send_bytes(data, "application/zip", {"Content-Disposition": f'attachment; filename="{name}.zip"'})
            if path == "/api/jobs":
                with LOCK:
                    jobs = sorted(JOBS_MEM.values(), key=lambda j: -j["created"])[:40]
                return self.send_json({"jobs": [public_job(j) for j in jobs if j["kind"] != "setup" or j["status"] != "done"]})
            m = re.match(r"^/api/jobs/([a-f0-9]{10})$", path)
            if m:
                with LOCK:
                    job = JOBS_MEM.get(m.group(1))
                if not job:
                    return self.send_json({"error": "no such job"}, 404)
                offset = max(int(q.get("offset", "0") or 0), 0)
                log_path = job_dir(job["id"]) / "log.txt"
                chunk, size = "", 0
                if log_path.exists():
                    size = log_path.stat().st_size
                    with log_path.open("rb") as fh:
                        fh.seek(offset)
                        raw = fh.read(400000)
                    chunk = tidy(raw.decode("utf-8", errors="replace"))
                    size = offset + len(raw)
                return self.send_json({"job": public_job(job), "log": chunk, "offset": size})
            m = re.match(r"^/api/jobs/([a-f0-9]{10})/report$", path)
            if m:
                with LOCK:
                    job = JOBS_MEM.get(m.group(1))
                if not job or job["kind"] == "setup":
                    return self.send_json({"error": "no such job"}, 404)
                if job["status"] in ("queued", "running"):
                    return self.send_json({"error": "The report is ready when the job has finished."}, 409)
                body = job_report(job).encode("utf-8")
                return self.send_bytes(body, "text/html; charset=utf-8",
                                       {"Content-Disposition": f'attachment; filename="task-factory-report-{job["id"]}.html"'})
            if path == "/api/video":
                f = REPO / "demo-video" / "final" / "tfactory-walkthrough-2min.mp4"
                return self.send_bytes(f.read_bytes(), "video/mp4", cache="public, max-age=86400")
            if path == "/" or path.startswith("/job/") or path.startswith("/task/") or path in ("/tasks", "/jobs", "/about"):
                path = "/index.html"
            f = (STATIC / path.lstrip("/")).resolve()
            if STATIC in f.parents and f.is_file():
                return self.send_bytes(f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))
            return self.send_json({"error": "not found"}, 404)
        except Refused as exc:
            return self.send_json({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001
            sys.stderr.write(f"GET error {type(exc).__name__}: {scrub(str(exc))}\n")
            return self.send_json({"error": "server error"}, 500)

    def do_HEAD(self):  # noqa: N802 - uptime checks
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):  # noqa: N802
        url = urlparse(self.path)
        try:
            length = min(int(self.headers.get("Content-Length", "0") or 0), 20000)
            body = json.loads(self.rfile.read(length) or b"{}")
            if url.path == "/api/jobs":
                job = create_job(body, client_ip(self))
                return self.send_json({"id": job["id"], "token": job["token"]})
            m = re.match(r"^/api/jobs/([a-f0-9]{10})/stop$", url.path)
            if m:
                stop_job(m.group(1), str(body.get("token", "")))
                return self.send_json({"ok": True})
            return self.send_json({"error": "not found"}, 404)
        except Refused as exc:
            return self.send_json({"error": str(exc)}, 400)
        except (ValueError, TypeError):
            return self.send_json({"error": "bad request"}, 400)
        except Exception as exc:  # noqa: BLE001
            sys.stderr.write(f"POST error {type(exc).__name__}: {scrub(str(exc))}\n")
            return self.send_json({"error": "server error"}, 500)


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    load_jobs()
    if not (BASE_RUN / "state.json").exists() and not any(j["kind"] == "setup" and j["status"] in ("queued", "running")
                                                         for j in JOBS_MEM.values()):
        enqueue_setup()
    for q in ("heavy", "light"):
        threading.Thread(target=worker, args=(q,), daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    print(f"tfactory live on http://{HOST}:{PORT}  repo={REPO}  data={DATA}  click={CLICK}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

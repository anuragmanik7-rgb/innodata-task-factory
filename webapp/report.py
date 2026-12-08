"""Downloadable job report for the live site: one self-contained HTML page in the Innodata AI Hackathon template style
(black header with the Innodata | H2S logo, League Spartan headings, Arial body, the blue-to-orange bar).

Built only from the files the job itself wrote (validation, offline and mutation evidence, the task package and the
pipeline's progress log), so every number in it can be checked against the job's evidence.
"""

from __future__ import annotations

import base64
import html
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOGO = HERE / "brand" / "innodata-h2s.png"

STEP_EXPLAIN = {
    "mine": "The AI proposed new features for click; ideas that already exist upstream were thrown away.",
    "select": "The ideas were ranked on quality and ideas that were built before were skipped.",
    "gate": "The idea was checked to be genuinely new and different from the tasks we already have.",
    "contract": "The AI wrote down exactly how the new feature must look and behave.",
    "tests": "Hidden tests were written from that plan only, then checked for weak or vague assertions.",
    "reference solution": "The AI wrote a working answer; each failing test was fed back until everything passed.",
    "mutation-guided": "The answer was broken on purpose; where the tests missed a break, they were made stricter.",
    "instruction": "The task text for the solving AI was written and reviewed: everything the tests check must be in it.",
    "package": "Everything was packed into a standard Harbor task folder and the test lists were recorded.",
    "validate": "Harbor lint, then the no-change run (must score 0.0) and the reference run (must score 1.0).",
    "offline check": "The hidden tests ran again with Docker networking switched off.",
    "mutation testing": "Many slightly broken answers were tried to measure how strong the tests are.",
}
KIND_WORDS = {"generate": "Make a new task (live AI)", "replay": "Rebuild from the recorded answers",
              "validate": "Check a task with Harbor", "solve": "An AI agent tries to solve a task"}
STATUS_WORDS = {"done": "Finished", "failed": "Did not finish", "stopped": "Stopped by the user"}

CSS = """
@import url('https://fonts.googleapis.com/css2?family=League+Spartan:wght@400;500;600;700&display=swap');
:root{--ink:#0F1016;--body:#2A2F36;--muted:#5C6470;--line:#D3DAE2;--panel:#F3F6F9;--blue:#176EB8;--blue-d:#0F4F86;
--blue-t:#E6F0F9;--orange:#DC8335;--orange-d:#A9560F;--orange-t:#FCEEDF;--green:#0B7A4B;--green-t:#E4F3EB;--red:#B42318}
*{box-sizing:border-box}
body{margin:0;background:#fff;color:var(--body);font:15px/1.6 Arial,Helvetica,sans-serif}
h1,h2,h3,.kpi b,.brand-title{font-family:'League Spartan',Arial,sans-serif;color:var(--ink);letter-spacing:-.01em}
header.brand{background:#000;display:flex;align-items:center;justify-content:space-between;padding:14px 36px;gap:20px;flex-wrap:wrap}
header.brand img{height:44px;display:block}
header.brand .brand-title{color:#fff;font-size:26px;font-weight:500;margin:0}
.bar{height:8px;background:linear-gradient(90deg,var(--blue),#7A77A8 50%,var(--orange))}
main{max-width:1040px;margin:0 auto;padding:28px 36px 40px}
.eyebrow{font:600 12px/1 Arial;letter-spacing:.14em;text-transform:uppercase;color:var(--orange-d);margin:0 0 8px}
h1{font-size:38px;line-height:1.1;margin:0 0 6px;font-weight:600}
.sub{color:var(--muted);margin:0 0 22px}
h2{font-size:25px;font-weight:600;margin:40px 0 4px;padding-top:6px;display:flex;align-items:center;gap:10px}
h2 .num{font-size:14px;background:var(--blue);color:#fff;border-radius:50%;width:28px;height:28px;display:inline-flex;
align-items:center;justify-content:center;flex:none}
h3{font-size:18px;font-weight:600;margin:22px 0 6px}
.exec{border:1px solid var(--line);border-left:6px solid var(--orange);background:linear-gradient(180deg,#fff, var(--panel));
border-radius:12px;padding:22px 24px;margin:6px 0 18px}
.exec h2{margin:0 0 8px}
.verdict{font:600 20px/1.35 'League Spartan',Arial,sans-serif;color:var(--ink);margin:0 0 10px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:16px 0 4px}
.kpi{background:#fff;border:1px solid var(--line);border-top:4px solid var(--blue);border-radius:10px;padding:12px 14px}
.kpi:nth-child(even){border-top-color:var(--orange)}
.kpi b{display:block;font-size:26px;font-weight:600;line-height:1.1}
.kpi span{font-size:12.5px;color:var(--muted)}
.wha{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:12px 0}
.wha div{background:var(--panel);border-radius:10px;padding:12px 14px;font-size:14px}
.wha div:nth-child(1){background:var(--blue-t)}.wha div:nth-child(3){background:var(--orange-t)}
.wha strong{display:block;font:600 13px/1.2 Arial;letter-spacing:.08em;text-transform:uppercase;color:var(--blue-d);margin-bottom:4px}
.wha div:nth-child(3) strong{color:var(--orange-d)}
.summary{border-left:4px solid var(--blue);background:var(--panel);padding:10px 14px;border-radius:0 8px 8px 0;margin:12px 0 4px;font-size:14.5px}
.summary b{color:var(--blue-d)}
table{border-collapse:collapse;width:100%;margin:10px 0 6px;font-size:14px}
th,td{border-bottom:1px solid var(--line);padding:9px 10px;text-align:left;vertical-align:top}
th{background:var(--ink);color:#fff;font-weight:600;font-size:13px}
tr.head td{background:var(--blue-t);font-weight:700;color:var(--blue-d)}
.facts th{background:var(--panel);color:var(--ink);width:210px}
.ok{color:var(--green);font-weight:700}.bad{color:var(--red);font-weight:700}
.pill{display:inline-block;white-space:nowrap;padding:2px 10px;border-radius:999px;font-size:12.5px;font-weight:700}
.pill.ok{background:var(--green-t)}.pill.bad{background:#FDECEA}.pill.info{background:var(--blue-t);color:var(--blue-d)}
.note{color:var(--muted);font-size:12.5px;word-break:break-word;margin-top:2px}
code,.mono,pre{font-family:Consolas,Menlo,monospace;font-size:12.5px}
pre{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px;white-space:pre-wrap;word-break:break-word}
details{margin:8px 0}summary{cursor:pointer;color:var(--blue);font-weight:600}
.lead{font-size:16px;color:var(--ink)}
footer{max-width:1040px;margin:0 auto;padding:16px 36px 30px;color:var(--muted);font-size:12.5px;border-top:1px solid var(--line)}
@media (max-width:700px){.wha{grid-template-columns:1fr}main,footer{padding-left:16px;padding-right:16px}h1{font-size:30px}}
@media print{.bar,header.brand,th{-webkit-print-color-adjust:exact;print-color-adjust:exact}details{display:block}}
"""


def h(x) -> str:
    return html.escape(str(x if x is not None else "–"))


def when(ts) -> str:
    return time.strftime("%d %b %Y, %H:%M UTC", time.gmtime(ts)) if ts else "–"


def mins(secs) -> str:
    if secs is None:
        return "–"
    secs = int(round(secs))
    return f"{secs // 60} min {secs % 60:02d} s" if secs >= 60 else f"{secs} s"


def pill(flag) -> str:
    if flag == "measured":
        return '<span class="pill info">measured</span>'
    if flag is None:
        return "–"
    return '<span class="pill ok">✔ pass</span>' if flag else '<span class="pill bad">✘ fail</span>'


def ideas(k: int) -> str:
    return f"{k} idea" if k == 1 else f"{k} ideas"


def wha(what: str, how: str, impact: str) -> str:
    return (f'<div class="wha"><div><strong>What we did</strong>{what}</div><div><strong>How we did it</strong>{how}</div>'
            f'<div><strong>Impact</strong>{impact}</div></div>')


def summary(text: str) -> str:
    return f'<p class="summary"><b>Summary:</b> {text}</p>'


def logo_tag() -> str:
    try:
        return f'<img alt="Innodata | H2S" src="data:image/png;base64,{base64.b64encode(LOGO.read_bytes()).decode()}">'
    except OSError:
        return '<span class="brand-title">Innodata | H2S</span>'


# ------------------------------------------------------------------------------------------------- data per task
def task_data(ctx, job: dict, entry: dict) -> dict:
    """Everything the report needs about one task, read from the job's own files."""
    kind, tid = job["kind"], entry["id"]
    ws = ctx.job_dir(job["id"]) / "ws"
    tdir, edir = ws / ctx.TASKS_SUB / tid, ws / "evidence" / tid
    if not (tdir / "task.toml").exists():
        try:
            tdir, _ = ctx.task_path(entry.get("ref") or "")
        except ctx.Refused:
            pass
    d = {"id": tid, "name": tid.replace("-", " ").capitalize(), "desc": ctx.toml_description(tdir),
         "val": ctx.read_json(edir / "validation.json") or {},
         "off": ctx.read_json(edir / "offline.json") if kind in ("generate", "replay") else None,
         "mut": ctx.read_json(edir / "mutation.json") if kind in ("generate", "replay") else None,
         "f2p": ctx.read_json(tdir / "tests" / "fail_to_pass.json", []) or [],
         "p2p": ctx.read_json(tdir / "tests" / "pass_to_pass.json", []) or [], "instr": ""}
    try:
        d["instr"] = ctx.scrub((tdir / "instruction.md").read_text(encoding="utf-8"))[:20000]
    except OSError:
        pass
    if kind == "solve":
        d["solve"] = ctx.read_json(ws / "evidence" / "agent-runs" / tid / f"live-{job['id']}" / "summary.json") or {}
    v = d["val"]
    d["nop"] = (v.get("nop") or {}).get("reward")
    d["oracle"] = (v.get("oracle") or {}).get("reward")
    d["lint"] = (v.get("lint") or {}).get("ok")
    d["passed"] = d["nop"] == 0 and d["oracle"] == 1
    return d


# ---------------------------------------------------------------------------------------------------- sections
def section_task(n: int, d: dict, kind: str) -> str:
    made = {"generate": "invented and built live by the factory", "replay": "rebuilt from the recorded model answers",
            "validate": "re-checked on this site", "solve": "given to an AI coding agent"}[kind]
    out = [f'<h2><span class="num">{n}</span>The task: {h(d["name"])}</h2>']
    if d["desc"]:
        out.append(f'<p class="lead">{h(d["desc"])}</p>')
    if kind in ("generate", "replay"):
        out.append(wha(
            f"Produced a new feature-development task for pallets/click: a real feature the library does not have "
            f"yet, {made}.",
            "The factory starts from the real click repository at release 8.5.1, writes a precise plan for the "
            "feature, then writes the task text that a solving AI receives. A fairness review makes sure the text "
            "states every behaviour the hidden tests check.",
            "The result is a realistic coding assignment, the kind an engineer would get, with a clear and fair "
            "description, ready to measure how well an AI coding agent builds new features."))
    else:
        out.append(wha(
            f"Took a task the factory produced earlier and {made}.",
            "The task is a complete Harbor package: the task text, hidden tests, a reference solution and a Docker "
            "environment pinned to click release 8.5.1. This job ran on a fresh copy of it on this server.",
            "Re-using a finished task shows it is a stable, self-contained asset: anyone can check it or use it to "
            "measure an AI agent, with the same result every time."))
    if d["instr"]:
        out.append("<details><summary>Show the task text the solving AI receives (instruction.md)</summary>"
                   f"<pre>{h(d['instr'])}</pre></details>")
    out.append(summary(f"<b>{h(d['name'])}</b> is a new feature task for click"
                       + (f" with <b>{len(d['f2p'])}</b> hidden feature tests." if d["f2p"] else ".")))
    return "".join(out)


def section_checks(n: int, d: dict) -> str:
    lint, nop, ora = (d["val"].get(k) or {} for k in ("lint", "nop", "oracle"))
    tid = d["id"]
    rows = [("Format check", f"harbor lint {tid}", "The folder follows the official Harbor 0.25 task format.",
             "clean", "clean" if lint.get("ok") else ("issues" if lint else "–"), lint.get("ok") if lint else None, None),
            ("No-change run", f"harbor run -p {tid} -a nop -k 1",
             "With the code left untouched, the new hidden tests fail, so the task really asks for something new.",
             "0.0", nop.get("reward"), (nop.get("reward") == 0) if nop else None, nop.get("seconds")),
            ("Reference run", f"harbor run -p {tid} -a oracle -k 1",
             "With our reference answer applied, every hidden test passes, so the task is solvable.",
             "1.0", ora.get("reward"), (ora.get("reward") == 1) if ora else None, ora.get("seconds"))]
    if d["off"]:
        rows.append(("Offline re-run", "docker run --network none",
                     f"The {d['off'].get('tests')} feature tests pass again with the internet switched off.",
                     "all pass", f"{len(d['off'].get('failed') or [])} failed", d["off"].get("passed"), None))
    passed = sum(1 for r in rows if r[5] is True)
    out = [f'<h2><span class="num">{n}</span>Quality checks we ran</h2>',
           wha("Ran the same Harbor checks the organizers use to accept a task, inside Docker, on a fresh copy.",
               "Harbor builds the task's Docker environment from the recorded click commit and runs the hidden tests "
               "twice: once on the untouched code (nop) and once with the reference solution applied (oracle). "
               + ("The tests were then repeated with networking disabled." if d["off"] else ""),
               "A task that passes these checks is valid by the organizers' own definition: it fails before the work "
               "is done, passes after, and runs anywhere without the internet."),
           "<table><tr><th>Check</th><th>What it proves</th><th>Expected</th><th>Got</th><th>Time</th><th>Result</th></tr>"]
    for name, cmd, why, exp, got, ok, secs in rows:
        out.append(f"<tr><td><b>{name}</b><div class='note'><code>{h(cmd)}</code></div></td><td>{why}</td>"
                   f"<td>{h(exp)}</td><td>{h(got)}</td><td style='white-space:nowrap'>{mins(secs)}</td><td>{pill(ok)}</td></tr>")
    out.append("</table>")
    out.append(summary(f"<b>{passed} of {len(rows)}</b> checks passed"
                       + (" — the task meets every acceptance rule." if passed == len(rows) else
                          " — the task does not meet every acceptance rule, so it is not published.")))
    return "".join(out)


def section_tests(n: int, d: dict) -> str:
    if not (d["f2p"] or d["p2p"]):
        return ""
    return "".join([
        f'<h2><span class="num">{n}</span>The hidden tests</h2>',
        wha(f"Wrote <b>{len(d['f2p'])}</b> new feature tests and kept <b>{len(d['p2p'])}</b> existing click tests as a "
            "safety net.",
            "The feature tests are written from the plan only, never from the solution, then linted for weak "
            "assertions. The safety-net list comes from running click's own test suite three times before and after "
            "the change, keeping only tests that are stable in both.",
            "A solution only scores 1.0 if the new feature works exactly as described and nothing that worked before "
            "breaks. This is the SWE-bench style the organizers require (fail_to_pass and pass_to_pass)."),
        "<details><summary>Show the new feature tests</summary><ul class='mono'>"
        + "".join(f"<li>{h(x)}</li>" for x in d["f2p"]) + "</ul></details>",
        summary(f"<b>{len(d['f2p'])}</b> tests must go from failing to passing and <b>{len(d['p2p'])}</b> must keep "
                "passing."),
    ])


def section_strength(n: int, d: dict) -> str:
    m = d["mut"]
    if not m:
        return ""
    pct = round(100 * (m.get("score") or 0))
    return "".join([
        f'<h2><span class="num">{n}</span>How strong the tests are</h2>',
        wha("Measured how well the hidden tests catch wrong answers.",
            f"The factory made {m.get('total')} slightly broken copies of the reference solution (a flipped "
            "comparison, a deleted line, a changed value, and so on) and ran the hidden tests on each one. Before "
            "packaging, breaks the tests missed were fed back to make the tests stricter.",
            "Strong tests mean an AI cannot score by writing something that only looks right: a high catch rate "
            "makes the task a trustworthy measure."),
        '<div class="kpis">'
        f'<div class="kpi"><b>{h(m.get("total"))}</b><span>broken answers tried</span></div>'
        f'<div class="kpi"><b>{h(m.get("killed"))}</b><span>caught by the tests</span></div>'
        f'<div class="kpi"><b>{pct}%</b><span>catch rate</span></div></div>',
        summary(f"The tests caught <b>{h(m.get('killed'))} of {h(m.get('total'))}</b> broken answers ({pct}%)."),
    ])


def section_solve(n: int, d: dict) -> str:
    sm = d.get("solve") or {}
    tr = (sm.get("trials") or [{}])[0]
    raw = tr.get("fail_to_pass_failed")
    failed = raw if isinstance(raw, list) else [None] * int(raw or 0)
    total = tr.get("fail_to_pass_total")
    rew = tr.get("reward")
    cost = (tr.get("usage") or {}).get("cost_usd") or 0
    return "".join([
        f'<h2><span class="num">{n}</span>The AI agent\'s attempt</h2>',
        wha("Handed the task to a real AI coding agent and scored its work.",
            f"The agent ({h(sm.get('agent'))}, model {h(sm.get('model'))}) worked inside the task's Docker "
            "environment through Harbor, seeing only the task text. Afterwards the hidden tests scored its changes.",
            "This shows the task in use: it separates a working feature from an almost-working one, which is what "
            "a benchmark task is for."),
        '<div class="kpis">'
        f'<div class="kpi"><b>{h(rew)}</b><span>score out of 1.0</span></div>'
        f'<div class="kpi"><b>{(total or 0) - len(failed) if total is not None else "–"} / {h(total)}</b><span>feature tests passed</span></div>'
        f'<div class="kpi"><b>{mins(sm.get("seconds"))}</b><span>agent time</span></div>'
        f'<div class="kpi"><b>${cost:.2f}</b><span>agent cost</span></div></div>',
        summary(f"The agent scored <b>{h(rew)}</b> out of 1.0."),
    ])


def section_dropped(n: int, failed: list[dict]) -> str:
    return "".join([
        f'<h2><span class="num">{n}</span>Ideas the factory dropped</h2>',
        wha(f"Dropped {ideas(len(failed))} that could not pass every check.",
            "Each idea gets a fixed number of repair rounds. If the tests and the reference answer still disagree, "
            "or a check fails, the idea is discarded and the factory moves on to the next one automatically.",
            "No task is ever patched by hand: everything that is published passed the same automated bar, so the "
            "factory's output can be trusted at scale."),
        "<table><tr><th>Idea</th><th>Why it was dropped</th></tr>"
        + "".join(f"<tr><td><b>{h(f.get('id'))}</b></td><td>{h((f.get('reason') or '')[:400])}</td></tr>" for f in failed)
        + "</table>",
        summary(f"{ideas(len(failed)).capitalize()} dropped automatically; nothing was fixed by hand."),
    ])


def section_steps(n: int, ctx, lines: list[str], dur: float) -> str:
    rows: list[dict] = []
    open_: dict[str, dict] = {}
    for line in lines:
        m = ctx.PROG_RE.match(line)
        if not m:
            continue
        at, msg = f"{m[1]}:{m[2]}", m[3]
        if re.match(r"\[\d+/\d+\] building ", msg):
            rows.append({"head": "Building idea " + msg.split("building ", 1)[1]})
            continue
        k = ctx.step_key(msg)
        if msg.startswith("  "):
            note = msg.strip()
            if "survivors by class" in note or note.startswith("failed:"):
                continue
            target = next((r for r in reversed(rows) if "key" in r), None)
            if target is not None:
                target["notes"].append(note[:240])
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
    steps = [r for r in rows if "key" in r]
    out = [f'<h2><span class="num">{n}</span>How the factory worked, step by step</h2>']
    if steps:
        out.append(wha("Ran the full automated pipeline, from idea to validated task, with no human edits.",
                       "Each step is a separate stage of the tfactory command line, run in its own fresh copy of "
                       "the repository on this server. Model steps use Claude; checks run in Docker with Harbor.",
                       "Every step is logged with its time, so the whole run is transparent and can be repeated."))
    else:
        out.append(wha("Ran one automated Harbor job on a fresh copy of the project, with no human steps.",
                       "The site made a clean copy of the repository for this job and ran the Harbor command line "
                       "inside Docker; the results above were read straight from Harbor's output.",
                       "The job is fully automatic and repeatable: running it again gives the same verdict."))
    if steps:
        out.append("<table><tr><th>At</th><th>Step</th><th>What it does</th><th>Time</th><th>Result</th></tr>")
        for r in rows:
            if "head" in r:
                out.append(f'<tr class="head"><td colspan="5">{h(r["head"])}</td></tr>')
                continue
            res = {"done": '<span class="pill ok">✔ done</span>', "failed": '<span class="pill bad">✘ stopped</span>',
                   "cut": '<span class="pill info">ended here</span>'}[r["status"]]
            notes = "".join(f"<div class='note'>{h(x)}</div>" for x in r["notes"])
            out.append(f"<tr><td>{h(r['at'])}</td><td><b>{h(r['what'])}</b>{notes}</td>"
                       f"<td>{h(STEP_EXPLAIN.get(r['key'], ''))}</td><td style='white-space:nowrap'>{mins(r['secs'])}</td>"
                       f"<td>{res}</td></tr>")
        out.append("</table>")
        ok = sum(1 for r in steps if r["status"] == "done")
        out.append(summary(f"<b>{ok}</b> pipeline steps completed in <b>{mins(dur)}</b>."))
    else:
        out.append("<p>This job ran a single Harbor command; its results are shown above.</p>")
        out.append(summary(f"Finished in <b>{mins(dur)}</b>."))
    return "".join(out)


# --------------------------------------------------------------------------------------------------- the report
def build(ctx, job: dict) -> str:
    r = job.get("result") or {}
    kind = job["kind"]
    lines = ctx.progress_lines(job["id"])
    dur = (job.get("finished") or ctx.now()) - (job.get("started") or ctx.now())
    cost = job.get("cost_usd") or 0
    tasks = [task_data(ctx, job, t) for t in (r.get("tasks") or [])]
    failed = r.get("failed") or []
    mode = ("Live: Claude Sonnet 5.5 through the Claude API" if job.get("live")
            else "No model calls" if kind == "validate" else "Recorded model answers (no API calls)")

    # executive summary
    kpis: list[tuple[str, str]] = []
    if kind == "solve" and tasks:
        tr = ((tasks[0].get("solve") or {}).get("trials") or [{}])[0]
        verdict = f"An AI coding agent attempted “{tasks[0]['name']}” and scored {h(tr.get('reward'))} out of 1.0."
        story = ("We gave one of our tasks to a real AI coding agent. It saw only the task text, worked inside the "
                 "task's Docker environment, and the hidden tests then scored its changes automatically. This is "
                 "exactly how the task is meant to be used: as an objective, repeatable measure of an AI's ability "
                 "to build a new feature.")
        kpis = [(h(tr.get("reward")), "score out of 1.0"), (mins(dur), "total time"), (f"${cost:.2f}", "Claude cost")]
    elif tasks:
        good = [t for t in tasks if t["passed"]]
        t0 = tasks[0]
        verdict = (f"{len(good)} of {len(tasks)} tasks passed every Harbor check." if len(tasks) > 1 else
                   (f"“{t0['name']}” passed every Harbor check." if t0["passed"] else
                    f"“{t0['name']}” did not pass every Harbor check."))
        if kind == "validate":
            story = (f"We re-ran the organizers' acceptance checks on “{t0['name']}” in a fresh copy of the project: "
                     "the Harbor format check, the no-change run and the reference run, all inside Docker. "
                     "No AI was involved; this independently confirms the task is valid and solvable.")
        else:
            src = ("invented a new feature, wrote the task text, the hidden tests and a working reference answer"
                   if kind == "generate" else "rebuilt the task from the recorded model answers, with no API calls")
            story = (f"Starting from the real pallets/click repository (release 8.5.1), the factory {src}, then "
                     "checked the result the way the organizers do: the hidden tests fail on the untouched code and "
                     "pass with the reference answer. It also re-ran the tests offline and measured how many broken "
                     "answers they catch. Everything ran automatically, with no human edits"
                     + (f"; {ideas(len(failed))} that could not pass every check {'was' if len(failed) == 1 else 'were'} dropped along the way." if failed else "."))
        kpis = [(f"{len(good)}/{len(tasks)}", "tasks passed all checks")]
        if t0["f2p"]:
            kpis.append((str(len(t0["f2p"])), "hidden feature tests"))
        if t0.get("mut"):
            kpis.append((f"{round(100 * (t0['mut'].get('score') or 0))}%", "broken answers caught"))
        kpis.append((mins(dur), "total time"))
        if job.get("live"):
            kpis.append((f"${cost:.2f}", "Claude cost"))
    else:
        verdict = ("The job was stopped before a task was finished." if job["status"] == "stopped"
                   else "No task passed every check in this job.")
        story = ("The factory only publishes a task when it passes every automated check. This job ended before "
                 "that point, so nothing from it was published; the steps it completed are listed below.")
        kpis = [(mins(dur), "time before it ended"), (f"${cost:.2f}", "Claude cost")]

    parts = [f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Task Factory report · {h(job['title'])}</title><style>{CSS}</style></head><body>
<header class="brand">{logo_tag()}<p class="brand-title">Innodata AI Hackathon</p></header><div class="bar"></div>
<main>
<p class="eyebrow">Track 1 · Coding Task Factory · Team Siblings</p>
<h1>{h(job['title'])}</h1>
<p class="sub">Job report · {h(KIND_WORDS.get(kind, kind))} · {when(job.get('started'))}</p>
<section class="exec"><h2>Executive summary</h2>
<p class="verdict">{verdict}</p><p>{story}</p>
<div class="kpis">{''.join(f'<div class="kpi"><b>{v}</b><span>{k}</span></div>' for v, k in kpis)}</div></section>
<table class="facts">
<tr><th>Outcome</th><td>{h(STATUS_WORDS.get(job['status'], job['status']))}</td></tr>
<tr><th>Repository</th><td><b>pallets/click</b>, one of the three starter repositories allowed for Track 1 · release 8.5.1, commit <code>{ctx.COMMIT}</code></td></tr>
<tr><th>Started → finished</th><td>{when(job.get('started'))} → {when(job.get('finished'))} ({mins(dur)})</td></tr>
<tr><th>Model</th><td>{h(mode)}</td></tr>
<tr><th>Claude cost of this job</th><td>${cost:.2f}</td></tr>
<tr><th>Task format</th><td>Harbor 0.25, checked with the Harbor command line inside Docker</td></tr>
<tr><th>Job id</th><td><code>{h(job['id'])}</code></td></tr>
</table>"""]
    n = 1
    for d in tasks:
        parts.append(section_task(n, d, kind))
        n += 1
        if kind == "solve":
            parts.append(section_solve(n, d))
            n += 1
            continue
        parts.append(section_checks(n, d))
        n += 1
        for sec in (section_tests, section_strength):
            html_ = sec(n, d)
            if html_:
                parts.append(html_)
                n += 1
    if failed:
        parts.append(section_dropped(n, failed))
        n += 1
    parts.append(section_steps(n, ctx, lines, dur))
    parts.append(f"""</main><div class="bar"></div>
<footer>Generated {when(ctx.now())} by the Task Factory live site (https://34-100-187-21.sslip.io) from this job's own
evidence files. Source code: https://github.com/anuragmanik7-rgb/innodata-task-factory · Team Siblings ·
Innodata AI Hackathon 2026, Track 1.</footer></body></html>""")
    return "".join(parts)

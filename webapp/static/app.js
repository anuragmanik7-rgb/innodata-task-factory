"use strict";
/* Task Factory live: plain JavaScript, no framework. Talks to webapp/server.py. */

const $ = (sel, root = document) => root.querySelector(sel);
const app = $("#app");
let STATUS = null;
let pollTimer = null;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const usd = (n) => (n == null ? "–" : "$" + Number(n).toFixed(2));
const ago = (t) => {
  if (!t) return "";
  const s = Math.max(0, Date.now() / 1000 - t);
  if (s < 60) return "just now";
  if (s < 3600) return Math.round(s / 60) + " min ago";
  if (s < 86400) return Math.round(s / 3600) + " h ago";
  return Math.round(s / 86400) + " d ago";
};
const dur = (a, b) => {
  if (!a) return "";
  const s = Math.max(0, Math.round((b || Date.now() / 1000) - a));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
const left = (s) => (s == null ? "" : s < 60 ? "less than a minute left" : `about ${Math.ceil(s / 60)} min left`);
const reward = (r) => (r == null ? "–" : Number(r).toFixed(1));
const niceName = (id) => { const s = String(id || "").replace(/-/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };

async function api(path, body) {
  const opt = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const res = await fetch(path, opt);
  const data = await res.json().catch(() => ({ error: "bad response" }));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function tokens() { try { return JSON.parse(localStorage.getItem("tf_tokens") || "{}"); } catch { return {}; } }
function saveToken(id, t) { const all = tokens(); all[id] = t; localStorage.setItem("tf_tokens", JSON.stringify(all)); }

/* ------------------------------------------------------------------ routing */
function go(path) { history.pushState({}, "", path); route(); }
document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-link]");
  if (a && !e.ctrlKey && !e.metaKey) { e.preventDefault(); go(a.getAttribute("href")); }
});
window.addEventListener("popstate", route);

function route() {
  clearTimeout(pollTimer);
  const p = location.pathname;
  document.querySelectorAll(".top nav a").forEach((a) => a.classList.toggle("on", a.getAttribute("href") === p));
  window.scrollTo(0, 0);
  if (p.startsWith("/job/")) return viewJob(decodeURIComponent(p.slice(5)));
  if (p.startsWith("/task/")) return viewTask(decodeURIComponent(p.slice(6)));
  if (p === "/tasks") return viewTasks();
  if (p === "/jobs") return viewJobs();
  if (p === "/about") return viewAbout();
  return viewHome();
}

/* ------------------------------------------------------------------ status bar */
async function refreshStatus() {
  try {
    STATUS = await api("/api/status");
    const run = STATUS.running.map((j) => `<a href="/job/${j.id}" data-link>${esc(j.title)}</a>`).join(", ");
    $("#statusbar").innerHTML = `
      <span><span class="dot ${STATUS.docker ? "ok" : "bad"}"></span>Factory <b>${STATUS.docker ? (STATUS.ready ? "online" : "warming up") : "offline"}</b></span>
      <span><span class="dot ${STATUS.key ? "ok" : "warn"}"></span>AI <b>${STATUS.key ? "connected" : "paused"}</b></span>
      <span>${STATUS.running.length ? `Busy: ${run}` : "Free right now"}${STATUS.queued ? ` · ${STATUS.queued} waiting` : ""}</span>`;
  } catch (e) {
    $("#statusbar").innerHTML = `<span><span class="dot bad"></span>Server not reachable: ${esc(e.message)}</span>`;
  }
}

/* ------------------------------------------------------------------ home */
async function viewHome() {
  app.innerHTML = `<p class="empty">Loading…</p>`;
  const [ideas, lib, jobs] = await Promise.all([api("/api/ideas"), api("/api/tasks"), api("/api/jobs")]);
  if (!STATUS) await refreshStatus();
  const taskOptions = lib.tasks.map((t) => `<option value="${esc(t.ref)}">${esc(t.id)}${t.origin === "submitted" ? " (submitted)" : " (made here)"}</option>`).join("");
  const committed = lib.tasks.filter((t) => t.origin === "submitted");
  const ideaOptions = ideas.untried.map((i) => `<option value="${esc(i.id)}">${esc(i.title || i.id)} · ${esc(i.axis || "")}</option>`).join("");
  const liveOff = !STATUS?.key || (STATUS?.budget?.left ?? 0) < 4;
  const running = (STATUS?.running || [])[0];
  const mine = jobs.jobs.find((j) => tokens()[j.id] && (j.status === "running" || j.status === "queued"));
  app.innerHTML = `
  <section class="simple">
    <h1>Make a coding test for AI, in one click</h1>
    <p class="repo">Repository: <b>pallets/click</b> 8.5.1 (commit <code>${esc((STATUS?.repo_commit || "cf19179").slice(0, 7))}</code>) · one of the three starter repositories allowed by the organizers</p>
    <p class="big">Press the button. Our factory takes a real open-source project (<b>click</b>, a Python library used by
    millions of programs), invents a <b>new feature</b>, writes the <b>task</b>, the <b>hidden tests</b> and a
    <b>working answer</b>, and then <b>checks everything</b> automatically in Docker.</p>
    <div class="btnpair">
      <div class="choice">${mine ? `<a class="bigbtn" href="/job/${mine.id}" data-link>▶ Watch your task being made</a>`
        : liveOff ? `<button class="bigbtn" id="one-click-replay">▶ Watch the factory rebuild a task</button>`
        : `<button class="bigbtn" id="one-click">▶ Make a new task</button>`}
        <small>In one click</small></div>
      <div class="choice"><button class="bigbtn blue" id="detailed" aria-expanded="false" aria-controls="detailed-panel">⚙ Detailed run</button>
        <small>Configure the parameters</small></div>
    </div>
    <p class="reportnote">📄 Upon completion of each ${liveOff ? "" : "live "}run, a comprehensive, downloadable report is
    generated, documenting every stage of the pipeline, all validation checks performed and the results achieved.</p>
    <p class="small">${liveOff
      ? "Live AI is paused right now, so this rebuilds one of our tasks step by step from recorded answers (about 15 minutes, free)."
      : "About 20 minutes. Nothing to fill in, no sign-in. You can watch every step, and leave the page and come back."}
      ${running && !mine ? `<br>The machine is busy with another job, so yours will wait in line and start by itself.` : ""}</p>
    <div class="err" id="one-err"></div>
  </section>
  <section class="detailed" id="detailed-panel" hidden>
    <h2>Detailed run <small>choose what to run and set its parameters · every run ends with a downloadable report</small></h2>
  <div class="grid">
    <div class="card action" id="a-gen">
      <span class="chip g tag">Live · calls Claude</span>
      <h3>1 · Generate a new task</h3>
      <p>The factory takes a feature idea it has <b>not built before</b>, writes the contract, tests, reference solution and
      description, then validates the result in Docker. You watch every step.</p>
      <div class="meta"><span>📄 detailed report</span><span>⏱ about 15–30 min per task</span></div>
      <label class="f" for="g-idea">Feature idea</label>
      <select id="g-idea"><option value="auto">Let the factory choose the next idea (recommended)</option>${ideaOptions}</select>
      <div class="row" id="g-count-row">
        <label class="f" for="g-count" style="margin:0">How many tasks</label>
        <select id="g-count" style="width:auto"><option>1</option><option>2</option><option>3</option></select>
      </div>
      <label class="check"><input type="checkbox" id="g-issue"> Write the description as a GitHub-style issue</label>
      ${liveOff ? `<div class="note">${STATUS?.key ? "Live AI runs are paused right now." : "The Claude API key is not connected yet."} Validation and replay still work.</div>` : ""}
      <div class="row"><button id="g-go" ${liveOff ? "disabled" : ""}>Generate task</button></div>
      <div class="err" id="g-err"></div>
    </div>

    <div class="card action" id="a-val">
      <span class="chip b tag">No model calls</span>
      <h3>2 · Validate a task with Harbor</h3>
      <p>Runs <code>harbor lint</code>, then <code>harbor run -a nop</code> (nothing changed: must score 0.0) and
      <code>harbor run -a oracle</code> (reference solution: must score 1.0) in Docker.</p>
      <div class="meta"><span>📄 detailed report</span><span>⏱ about 3–5 min</span></div>
      <label class="f" for="v-task">Task</label>
      <select id="v-task">${taskOptions}</select>
      <div class="row"><button id="v-go">Validate</button></div>
      <div class="err" id="v-err"></div>
    </div>

    <div class="card action" id="a-sol">
      <span class="chip g tag">Live · calls Claude</span>
      <h3>3 · Let an AI agent solve a task</h3>
      <p>Hands the task to <b>Claude Code</b> (Sonnet 5.5) through <code>harbor run -a claude-code</code>. The agent sees only
      <code>instruction.md</code>; the hidden tests decide the reward.</p>
      <div class="meta"><span>📄 detailed report</span><span>⏱ about 8–15 min</span></div>
      <label class="f" for="s-task">Task</label>
      <select id="s-task">${taskOptions}</select>
      <div class="row"><button id="s-go" ${liveOff ? "disabled" : ""}>Start the agent</button></div>
      <div class="err" id="s-err"></div>
    </div>

    <div class="card action" id="a-rep">
      <span class="chip b tag">No API key at all</span>
      <h3>4 · Reproduce our submitted run</h3>
      <p>Re-runs the real pipeline from the <b>recorded model answers</b> (strict replay) and rebuilds the submitted tasks,
      with every Docker check run for real.</p>
      <div class="meta"><span>📄 detailed report</span><span>⏱ one task 10–15 min · all five 30–50 min</span></div>
      <label class="f" for="r-scope">What to rebuild</label>
      <select id="r-scope">
        ${committed.map((t) => `<option value="one:${esc(t.id)}">One task: ${esc(t.id)}</option>`).join("")}
        <option value="all">All five tasks (the full submitted run)</option>
      </select>
      <div class="row"><button id="r-go">Reproduce</button></div>
      <div class="err" id="r-err"></div>
    </div>
  </div>
  </section>

  <section class="demo" id="demo">
    <div class="demo-text">
      <p class="eyebrow">Demo video</p>
      <h2>See the factory in 2 minutes</h2>
      <p>A short walkthrough of the complete pipeline: how a feature idea becomes a new task, how the hidden tests and
      the reference solution are written, and how every task is validated with Harbor in Docker.</p>
      <a class="btn ghost" href="https://drive.google.com/file/d/1qCOtNy8tXPoT_q0Wqc6y67ethZB79zDq/view" target="_blank" rel="noopener">Watch on Google Drive ↗</a>
    </div>
    <video controls preload="metadata" src="/api/video"></video>
  </section>

  <div class="how">
    <div><span>1</span><b>Pick an idea</b><small>a new feature the project does not have yet</small></div>
    <div><span>2</span><b>Write the task</b><small>a clear description for the AI, plus hidden tests</small></div>
    <div><span>3</span><b>Write a working answer</b><small>fixed again and again until every test passes</small></div>
    <div><span>4</span><b>Check it automatically</b><small>no change must fail (0.0), the answer must pass (1.0)</small></div>
  </div>

  <h2>Tasks the factory has made</h2>
  <div class="tiles">${lib.tasks.map((t) => `<a class="tile" href="/task/${encodeURIComponent(t.ref)}" data-link>
      <b>${esc(niceName(t.id))}</b><span>${esc(t.description || "")}</span>
      <em>${t.nop === 0 && t.oracle === 1 ? "✓ passed the Harbor checks" : ""}${t.origin !== "submitted" ? " · made live on this site" : ""}</em></a>`).join("")}</div>

  <div class="row" style="margin-top:1.6rem;gap:1.2rem;align-items:flex-start">
    <div style="flex:1 1 300px" class="facts">
      <span class="chip g">5 submitted tasks · all pass the Harbor checks</span>
      <span class="chip b">tests caught 355 of 382 deliberately broken answers</span>
      <span class="chip b">our full run can be repeated exactly, without any API key</span>
      <span class="chip">${ideas.untried.length} new feature ideas still waiting to be built</span>
    </div>
  </div>


  <h2>Latest jobs <a href="/jobs" data-link style="font-size:.9rem;font-weight:500">all jobs →</a></h2>
  <div class="card">${jobsTable(jobs.jobs.slice(0, 6))}</div>`;

  const det = $("#detailed"), panel = $("#detailed-panel");
  det.addEventListener("click", () => {
    panel.hidden = !panel.hidden;
    det.setAttribute("aria-expanded", String(!panel.hidden));
    det.classList.toggle("on", !panel.hidden);
    if (!panel.hidden) panel.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  bindStart("#one-click", "#one-err", () => ({ kind: "generate", idea: "auto", count: 1, issue: false }));
  bindStart("#one-click-replay", "#one-err", () => ({ kind: "replay", scope: "one", task_id: "usage-error-hints" }));
  const idea = $("#g-idea");
  idea.addEventListener("change", () => { $("#g-count-row").style.display = idea.value === "auto" ? "" : "none"; });
  $("#r-scope").value = committed.find((t) => t.id === "usage-error-hints") ? "one:usage-error-hints" : $("#r-scope").value;
  bindStart("#g-go", "#g-err", () => ({ kind: "generate", idea: idea.value, count: Number($("#g-count").value), issue: $("#g-issue").checked }));
  bindStart("#v-go", "#v-err", () => ({ kind: "validate", task: $("#v-task").value }));
  bindStart("#s-go", "#s-err", () => ({ kind: "solve", task: $("#s-task").value }));
  bindStart("#r-go", "#r-err", () => {
    const v = $("#r-scope").value;
    return v === "all" ? { kind: "replay", scope: "all" } : { kind: "replay", scope: "one", task_id: v.split(":")[1] };
  });
}

function bindStart(btnSel, errSel, body) {
  const btn = $(btnSel);
  if (!btn) return;
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    $(errSel).textContent = "";
    try {
      const r = await api("/api/jobs", body());
      saveToken(r.id, r.token);
      go("/job/" + r.id);
    } catch (e) {
      $(errSel).textContent = e.message;
      btn.disabled = false;
    }
  });
}

function jobsTable(jobs) {
  if (!jobs.length) return `<p class="empty">No jobs yet. Start one above.</p>`;
  return `<table><thead><tr><th>Job</th><th>Status</th><th>Started</th><th>Time</th></tr></thead><tbody>
  ${jobs.map((j) => `<tr class="click" onclick="go('/job/${j.id}')">
    <td><a href="/job/${j.id}" data-link>${esc(j.title)}</a></td>
    <td><span class="status s-${j.status}">${statusText(j)}</span></td>
    <td>${ago(j.created)}</td><td>${j.status === "running" ? left(j.eta_seconds) : j.started ? dur(j.started, j.finished) : "–"}</td></tr>`).join("")}</tbody></table>`;
}
function statusText(j) {
  if (j.status === "queued") return j.position ? `waiting (${j.position} ahead)` : "starting";
  return { running: "running", done: "finished", failed: "failed", stopped: "stopped" }[j.status] || j.status;
}

async function viewJobs() {
  app.innerHTML = `<p class="empty">Loading…</p>`;
  const jobs = await api("/api/jobs");
  app.innerHTML = `<h1>Jobs</h1><p class="lead">Every job any visitor started on this machine, newest first.</p><div class="card">${jobsTable(jobs.jobs)}</div>`;
}

/* ------------------------------------------------------------------ job view */
const STEPS = {
  generate: [["mine", "Find ideas"], ["select", "Pick the best idea"], ["gate", "Make sure it is new"], ["contract", "Plan the feature"],
    ["tests", "Write hidden tests"], ["reference solution", "Write a working answer"], ["mutation-guided", "Make tests stricter"],
    ["instruction", "Write the task"], ["package", "Pack the task"], ["validate", "Run the Harbor checks"],
    ["offline check", "Check offline"], ["mutation testing", "Try to fool the tests"]],
  validate: [["clone", "Get a fresh copy"], ["validate", "Run the Harbor checks"]],
  solve: [["clone", "Get a fresh copy"], ["agent run", "AI works on the task"]],
  setup: [["build verifier image", "Build the test machine"], ["baseline", "Run the existing tests"]],
};
const EXPLAIN = {
  "mine": "The AI suggests new features for the click project. Ideas that already exist are thrown away.",
  "select": "The ideas are ranked, and ones that were already built are skipped.",
  "gate": "We check that the idea is really new and different from the tasks we already have.",
  "contract": "The AI writes down exactly how the new feature should look and behave.",
  "tests": "Hidden tests are written from that plan. They decide later whether a solution is right.",
  "reference solution": "The AI writes a working answer. Every time a test fails, it gets fixed and tried again.",
  "mutation-guided": "We break the answer on purpose. If the tests don't notice, the tests get stricter.",
  "instruction": "The task is written for the AI that will solve it, and checked: everything the tests check must be in it.",
  "package": "Everything is packed into a standard Harbor task folder.",
  "validate": "The Harbor check: with no change the tests must fail (score 0.0); with our answer they must pass (score 1.0).",
  "offline check": "The tests run again with the internet switched off, to prove they need no network.",
  "mutation testing": "Many slightly broken answers are tried. Good tests catch most of them.",
  "agent run": "An AI coding agent (Claude Code) tries to solve the task. The hidden tests then give it a score.",
  "build verifier image": "The test machine for the click project is built.",
  "baseline": "The project's own tests run three times so we know which ones are stable.",
  "clone": "A fresh copy of our factory is made just for this job.",
};

function parseProgress(text, kind) {
  const steps = (STEPS[kind === "replay" ? "generate" : kind] || []).map(([k, label]) => ({ k, label, state: "" }));
  let current = null;
  const find = (name) => steps.find((s) => name.startsWith(s.k));
  if (/preparing a fresh clone/.test(text)) { const c = steps.find((s) => s.k === "clone"); if (c) { c.state = "now"; current = c; } }
  if (/model mode:/.test(text)) { const c = steps.find((s) => s.k === "clone"); if (c) { c.state = "done"; if (current === c) current = null; } }
  if ((kind === "validate" || kind === "solve") && /\[site\] \$ /.test(text) && steps[1]) { steps[1].state = "now"; current = steps[1]; }
  for (const line of text.split("\n")) {
    const m = line.match(/^\[tfactory\s+\d+:\d\d\] (.+)$/);
    if (!m) continue;
    const msg = m[1];
    let name = msg.replace(/ \.\.\.$/, "").replace(/ done in .*$/, "").replace(/ stopped after .*$/, "");
    name = name.split(":")[0].trim();
    const s = find(name);
    if (!s) continue;
    if (msg.endsWith(" ...")) {
      steps.forEach((x) => { if (x.state === "now" && x !== s) x.state = "done"; });
      // a new candidate starts at "contract": reset the later steps
      if (s.k === "contract") steps.slice(steps.indexOf(s)).forEach((x) => (x.state = ""));
      s.state = "now"; current = s;
    } else if (/ done in /.test(msg)) { s.state = "done"; }
    else if (/ stopped after /.test(msg)) { s.state = "fail"; current = s; }
  }
  return { steps: steps.filter((s) => !(kind !== "replay" && kind !== "generate" ? false : false) || true), current };
}

function colorLog(text, full) {
  const out = [];
  for (const line of text.split("\n")) {
    const isProg = line.startsWith("[tfactory") || line.startsWith("[site]");
    if (!full && !isProg) continue;
    let cls = line.startsWith("[tfactory") ? "pl" : line.startsWith("[site]") ? "site" : "";
    if (/error|Error|FAIL|Traceback|refusing/.test(line) && !line.startsWith("[tfactory")) cls = "bad";
    out.push(cls ? `<span class="${cls}">${esc(line)}</span>` : esc(line));
  }
  return out.join("\n");
}

async function viewJob(id) {
  let logText = "", offset = 0, full = false, job = null;
  app.innerHTML = `<p class="empty">Loading job…</p>`;
  const render = () => {
    const kind = job.kind;
    const prog = parseProgress(logText, kind === "replay" ? (job.params.scope === "all" ? "generate" : "generate") : kind);
    const isBuild = kind === "generate" || kind === "replay";
    let steps = prog.steps;
    if (isBuild && !/\] mine/.test(logText)) steps = steps.filter((s) => !["mine", "select", "gate"].includes(s.k));
    const running = job.status === "running" || job.status === "queued";
    if (!running) steps.forEach((s) => { if (s.state === "now") s.state = job.status === "done" ? "done" : "fail"; });
    const tok = tokens()[job.id];
    app.innerHTML = `
      <div class="row" style="justify-content:space-between">
        <div><a href="/" data-link>← Start</a></div>
        <div class="row">${running && tok ? `<button class="danger" id="stop">Stop job</button>` : ""}</div>
      </div>
      <h1>${esc(job.title)}</h1>
      <div class="facts">
        <span class="status s-${job.status}">${statusText(job)}</span>
        <span class="chip">${job.live ? "live · Claude Sonnet 5.5" : "no model calls / recorded answers"}</span>
        ${job.status === "running" && job.eta_seconds != null ? `<span class="chip">⏳ ${left(job.eta_seconds)}</span>`
          : job.started && job.finished ? `<span class="chip">⏱ took ${dur(job.started, job.finished)}</span>` : ""}
      </div>
      ${job.status === "queued" ? `<div class="bignow"><span class="spin"></span> Waiting in line: ${job.position || 0} job(s) ahead of yours. It starts by itself; you can leave this page open.</div>` : ""}
      ${running && job.status === "running" && steps.length ? (() => {
        const done = steps.filter((s) => s.state === "done").length;
        const idx = prog.current ? steps.indexOf(prog.current) + 1 : done + 1;
        const pct = Math.max(4, Math.round((done / steps.length) * 100));
        return `<div class="bignow"><span class="spin"></span> <span>Step ${Math.min(idx, steps.length)} of ${steps.length}: <b>${esc(prog.current ? prog.current.label : "Getting started")}</b>${job.eta_seconds != null ? ` · <span class="eta">${left(job.eta_seconds)}</span>` : ""}
          <small>${esc(prog.current ? EXPLAIN[prog.current.k] || "" : "Preparing a fresh copy of the factory for your job.")}</small></span></div>
          <div class="bar"><i style="width:${pct}%"></i></div>`;
      })() : ""}
      ${steps.length ? `<ul class="steps">${steps.map((s) => `<li class="${s.state}">${s.state === "now" && running ? '<span class="spin"></span>' : s.state === "done" ? "✓" : s.state === "fail" ? "✗" : "○"} ${esc(s.label)}</li>`).join("")}</ul>` : ""}
      <div id="results">${resultsHtml(job)}</div>
      <details class="expert" ${full ? "open" : ""} id="logbox"><summary>Show the technical log</summary>
      <p><button class="ghost" id="tog" style="font-size:.8rem;padding:.3rem .6rem">${full ? "Show progress lines only" : "Show every line"}</button></p>
      <pre class="log" id="log">${colorLog(logText, full) || (running ? "Waiting for output…" : "No output.")}</pre></details>`;
    const lg = $("#log"); lg.scrollTop = lg.scrollHeight;
    $("#tog").onclick = (e) => { e.preventDefault(); full = !full; render(); $("#logbox").open = true; };
    bindStart("#again", "#again-err", () => ({ kind: "generate", idea: "auto", count: 1, issue: false }));
    const st = $("#stop");
    if (st) st.onclick = async () => { if (!confirm("Stop this job?")) return; st.disabled = true; try { await api(`/api/jobs/${job.id}/stop`, { token: tok }); } catch (e) { alert(e.message); } };
  };
  const poll = async () => {
    try {
      const r = await api(`/api/jobs/${id}?offset=${offset}`);
      job = r.job; logText += r.log.replace(/\r/g, "").replace(/\x1b\[[0-9;]*[A-Za-z]/g, ""); offset = r.offset;
      if (logText.length > 1500000) logText = logText.slice(-1200000);
      render();
      if (job.status === "running" || job.status === "queued") pollTimer = setTimeout(poll, 2500);
      else refreshStatus();
    } catch (e) { app.innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  };
  poll();
}

function resultsHtml(job) {
  const r = job.result || {};
  if (job.status === "running" || job.status === "queued") return "";
  let html = "";
  if (job.kind !== "setup") html += `<div class="report"><a class="btn" href="/api/jobs/${job.id}/report" download>📄 Download the full report</a>
    <span>Every step, every test we ran and every result of this job, in one page you can open in any browser.</span></div>`;
  if (job.error) html += `<div class="note" style="margin:1rem 0">${esc(job.error)}</div>`;
  const tasks = r.tasks || [];
  if (job.kind === "solve") {
    const t = tasks[0];
    if (t) html += `<div class="win ${t.reward === 1 ? "" : "lose"}"><h2>${t.reward === 1 ? "The AI solved the task" : "The AI did not fully solve the task"}</h2>
      <p>The AI only saw the task description. The hidden tests gave it a score of <b>${reward(t.reward)}</b> out of 1.0.</p></div>
      <div class="kv">
      <div><small>Reward (hidden tests)</small><b class="${t.reward === 1 ? "ok" : "bad"}">${reward(t.reward)}</b></div>
      <div><small>New tests failed</small><b>${t.f2p_failed ?? "–"} of ${t.f2p_total ?? "–"}</b></div>
      <div><small>Agent time</small><b>${t.seconds ? Math.round(t.seconds / 60) + " min" : "–"}</b></div></div>
      <p><a class="btn ghost" href="/task/${encodeURIComponent(t.ref)}" data-link>Open the task</a></p>`;
    return html;
  }
  if (tasks.length) {
    for (const t of tasks) {
      const good = t.nop === 0 && t.oracle === 1;
      html += `<div class="win ${good ? "" : "lose"}"><h2>${good ? "🎉 " : ""}${job.kind === "validate" ? (good ? "This task passed the Harbor check" : "This task did not pass the check")
        : good ? "Your new task is ready: " + esc(niceName(t.id)) : esc(niceName(t.id)) + " was built but did not pass"}</h2>
        <ul>
          <li>${t.nop === 0 ? "✅" : "❌"} With <b>no change</b> to the code, the hidden tests <b>fail</b> (score ${reward(t.nop)}, must be 0.0)</li>
          <li>${t.oracle === 1 ? "✅" : "❌"} With <b>our answer</b>, every hidden test <b>passes</b> (score ${reward(t.oracle)}, must be 1.0)</li>
          ${t.lint != null ? `<li>${t.lint ? "✅" : "❌"} The task folder follows the official Harbor format</li>` : ""}
          ${t.mutation ? `<li>✅ The tests caught <b>${t.mutation.killed} of ${t.mutation.total}</b> deliberately broken answers</li>` : ""}
          ${t.offline != null ? `<li>${t.offline ? "✅" : "❌"} The tests also work with the internet switched off</li>` : ""}
        </ul>
        <div class="row"><a class="btn" href="/task/${encodeURIComponent(t.ref)}" data-link>See the task</a>
        <a class="btn ghost" href="/api/task.zip?ref=${encodeURIComponent(t.ref)}">Download it</a></div></div>`;
    }
    html += `<details class="expert"><summary>Technical numbers</summary>`;
    for (const t of tasks) {
      html += `<div class="card" style="margin-bottom:.8rem"><div class="row" style="justify-content:space-between">
        <h3>${esc(t.id)}</h3>
        <div class="row"><a class="btn" href="/task/${encodeURIComponent(t.ref)}" data-link>Open task</a>
        <a class="btn ghost" href="/api/task.zip?ref=${encodeURIComponent(t.ref)}">Download Harbor package</a></div></div>
        <div class="kv">
          <div><small>harbor lint</small><b class="${t.lint ? "ok" : "bad"}">${t.lint ? "clean" : "issues"}</b></div>
          <div><small>nop (expect 0.0)</small><b class="${t.nop === 0 ? "ok" : "bad"}">${reward(t.nop)}</b></div>
          <div><small>oracle (expect 1.0)</small><b class="${t.oracle === 1 ? "ok" : "bad"}">${reward(t.oracle)}</b></div>
          ${t.mutation ? `<div><small>Broken versions caught</small><b>${t.mutation.killed} / ${t.mutation.total}</b></div>` : ""}
          ${t.offline != null ? `<div><small>Offline re-run</small><b class="${t.offline ? "ok" : "bad"}">${t.offline ? "pass" : "fail"}</b></div>` : ""}
        </div></div>`;
    }
    html += `</details>`;
  } else if (job.kind === "generate" && job.status !== "done") {
    html += `<div class="win lose"><h2>This idea did not make it</h2>
      <p>The factory throws an idea away when it cannot pass every quality check, instead of fixing it by hand. That is how
      it keeps the tasks honest. Press the button to try again; it will pick the next idea.</p>
      <div class="row"><button id="again">▶ Try again with the next idea</button></div><div class="err" id="again-err"></div></div>`;
  } else if (job.status === "done" && job.kind === "setup") {
    html += `<div class="info" style="margin:1rem 0">The factory is warmed up and ready.</div>`;
  }
  if ((r.failed || []).length) {
    html += `<h2>Ideas that did not make it</h2><p class="lead">Discarded candidates are part of the evidence: the factory never patches a task by hand.</p>
      <table><thead><tr><th>Idea</th><th>Why it was dropped</th></tr></thead><tbody>
      ${r.failed.map((f) => `<tr><td>${esc(f.id)}</td><td>${esc(f.reason)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (r.llm) html += `<p class="meta" style="margin-top:.8rem">Model calls in this run: ${r.llm.live_calls ?? 0} live, ${r.llm.exact_cache_hits ?? 0} answered from the record, ${r.llm.replay_fallbacks ?? 0} fallbacks.</p>`;
  return html;
}

/* ------------------------------------------------------------------ tasks */
async function viewTasks() {
  app.innerHTML = `<p class="empty">Loading…</p>`;
  const lib = await api("/api/tasks");
  app.innerHTML = `<h1>Task library</h1>
    <p class="lead">The five tasks we submitted, plus every task this live site has generated since. Each one is a complete
    Harbor 0.25 package (instruction.md, tests, reference solution, Dockerfile, task.toml) you can open, validate, hand to an
    agent or download.</p>
    <div class="card"><table><thead><tr><th>Task</th><th>Origin</th><th>Area · change</th><th>nop</th><th>oracle</th><th>Broken versions caught</th><th></th></tr></thead><tbody>
    ${lib.tasks.map((t) => `<tr class="click" onclick="go('/task/${encodeURIComponent(t.ref)}')">
      <td><b>${esc(t.id)}</b></td>
      <td><span class="chip ${t.origin === "submitted" ? "b" : "g"}">${esc(t.origin)}</span></td>
      <td>${esc(t.axis || "–")} · ${esc(t.change_kind || "–")}</td>
      <td class="${t.nop === 0 ? "ok" : ""}">${reward(t.nop)}</td><td class="${t.oracle === 1 ? "ok" : ""}">${reward(t.oracle)}</td>
      <td>${t.mutation ? `${t.mutation.killed} / ${t.mutation.total}` : "–"}</td>
      <td><a href="/api/task.zip?ref=${encodeURIComponent(t.ref)}" onclick="event.stopPropagation()">download</a></td></tr>`).join("")}
    </tbody></table></div>`;
}

function md(src) {
  const blocks = [];
  let s = String(src || "").replace(/```[^\n]*\n([\s\S]*?)```/g, (_, code) => { blocks.push(code); return `\u0000${blocks.length - 1}\u0000`; });
  s = esc(s);
  const inline = (t) => t.replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  const out = [];
  let list = null;
  for (const raw of s.split("\n")) {
    const line = raw.trimEnd();
    const h = line.match(/^(#{1,4}) (.*)$/);
    const li = line.match(/^\s*(?:[-*]|\d+\.) (.*)$/);
    if (li) { if (!list) { list = []; } list.push(`<li>${inline(li[1])}</li>`); continue; }
    if (list) { out.push(`<ul>${list.join("")}</ul>`); list = null; }
    if (h) out.push(`<h${h[1].length + 1}>${inline(h[2])}</h${h[1].length + 1}>`);
    else if (/^\u0000\d+\u0000$/.test(line)) out.push(line);
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  if (list) out.push(`<ul>${list.join("")}</ul>`);
  return out.join("\n").replace(/\u0000(\d+)\u0000/g, (_, i) => `<pre class="light"><code>${esc(blocks[i])}</code></pre>`);
}

function diffHtml(patch) {
  return patch.split("\n").map((l) => {
    const c = l.startsWith("diff --git") ? "file" : l.startsWith("@@") ? "hunk" : l.startsWith("+") && !l.startsWith("+++") ? "add" : l.startsWith("-") && !l.startsWith("---") ? "del" : "";
    return c ? `<span class="${c}">${esc(l)}</span>` : esc(l);
  }).join("\n");
}

async function viewTask(ref) {
  app.innerHTML = `<p class="empty">Loading task…</p>`;
  let t;
  try { t = await api("/api/task?ref=" + encodeURIComponent(ref)); } catch (e) { app.innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  if (!STATUS) await refreshStatus();
  const v = t.validation || {};
  const liveOff = !STATUS?.key || (STATUS?.budget?.left ?? 0) < 1;
  const tabs = {
    desc: ["Task description (instruction.md)", `<p class="meta">This is the only file the coding agent sees.</p><div class="md">${md(t.instruction)}</div>`],
    tests: ["Hidden tests", `<p class="meta">${t.f2p} new tests must go from failing to passing (fail_to_pass); ${t.p2p} existing click tests must keep passing (pass_to_pass).</p>
      ${t.tests.map((x) => `<h3>${esc(x.name)}</h3><pre>${esc(x.code)}</pre>`).join("")}`],
    sol: ["Reference solution", `<p class="meta">solution/patch.diff: applied by the oracle run, which must score 1.0.</p><pre class="diff">${diffHtml(t.patch)}</pre>`],
    ev: ["Evidence", evidenceHtml(t)],
    toml: ["task.toml", `<pre class="light">${esc(t.task_toml)}</pre>`],
  };
  app.innerHTML = `
    <div><a href="/tasks" data-link>← Task library</a></div>
    <h1>${esc(t.id)}</h1>
    <p class="lead">${esc(t.description)}</p>
    <div class="facts">
      <span class="chip ${t.origin === "submitted" ? "b" : "g"}">${esc(t.origin)}</span>
      <span class="chip ${v.nop?.reward === 0 ? "g" : ""}">nop ${reward(v.nop?.reward)}</span>
      <span class="chip ${v.oracle?.reward === 1 ? "g" : ""}">oracle ${reward(v.oracle?.reward)}</span>
      ${t.mutation ? `<span class="chip b">${t.mutation.killed} of ${t.mutation.total} broken versions caught</span>` : ""}
      <span class="chip">${t.f2p} new tests · ${t.p2p} regression tests</span>
    </div>
    <div class="row" style="margin-top:1rem">
      <button id="t-val">Validate now (nop / oracle)</button>
      <button id="t-sol" class="ghost" ${liveOff ? "disabled" : ""}>Let Claude Code solve it</button>
      <a class="btn ghost" href="/api/task.zip?ref=${encodeURIComponent(t.ref)}">Download Harbor package (.zip)</a>
    </div>
    <div class="err" id="t-err"></div>
    <div class="tabs">${Object.entries(tabs).map(([k, [label]], i) => `<button data-tab="${k}" class="${i === 0 ? "on" : ""}">${label}</button>`).join("")}</div>
    <div id="tab"></div>`;
  const show = (k) => { $("#tab").innerHTML = tabs[k][1]; document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === k)); };
  document.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => show(b.dataset.tab)));
  show("desc");
  bindStart("#t-val", "#t-err", () => ({ kind: "validate", task: t.ref }));
  bindStart("#t-sol", "#t-err", () => ({ kind: "solve", task: t.ref }));
}

function evidenceHtml(t) {
  const v = t.validation || {};
  let h = `<div class="kv">
    <div><small>harbor lint</small><b class="${v.lint?.ok ? "ok" : "bad"}">${v.lint?.ok ? "clean" : "–"}</b></div>
    <div><small>nop (expect 0.0)</small><b>${reward(v.nop?.reward)}</b></div>
    <div><small>oracle (expect 1.0)</small><b>${reward(v.oracle?.reward)}</b></div>
    <div><small>Offline re-run</small><b>${t.offline ? (t.offline.passed ? "pass" : "fail") : "–"}</b></div>
    ${t.mutation ? `<div><small>Mutation score</small><b>${Math.round((t.mutation.score || 0) * 100)}%</b></div>` : ""}
    ${t.solver ? `<div><small>Claude Code solved it</small><b>${reward(t.solver.reward)}</b></div>` : ""}
  </div>`;
  if (t.mutation?.operators) {
    h += `<h3>Mutation testing by operator</h3><table><thead><tr><th>Operator</th><th>Eligible</th><th>Killed</th><th>Survived</th></tr></thead><tbody>
      ${Object.entries(t.mutation.operators).map(([k, o]) => `<tr><td>${esc(k)}</td><td>${o.eligible ?? "–"}</td><td>${o.killed ?? "–"}</td><td>${o.survived ?? "–"}</td></tr>`).join("")}</tbody></table>`;
  }
  if (t.survivors?.length) {
    h += `<h3>Broken versions the tests did not catch (classified)</h3><table><thead><tr><th>Where</th><th>Class</th><th>Why</th></tr></thead><tbody>
      ${t.survivors.map((s) => `<tr><td><code>${esc(s.file)}:${esc(s.line)}</code><br><small>${esc(s.operator)}</small></td><td>${esc(s.class)}</td><td>${esc(s.reason)}</td></tr>`).join("")}</tbody></table>`;
  }
  return h;
}

/* ------------------------------------------------------------------ about */
function viewAbout() {
  app.innerHTML = `<h1>How the factory works</h1>
  <p class="lead">tfactory is an automated pipeline. Nothing in a task folder is written by hand: when a review finds a problem,
  the generator is fixed and the tasks are built again.</p>
  <div class="card"><ol class="req">
    <li><b>prepare</b>: pin pallets/click at commit <code>cf19179e</code> (tag 8.5.1) and run the existing test suite three times in Docker.</li>
    <li><b>mine</b>: Claude Sonnet 5.5 proposes new features; any whose names already exist upstream are dropped.</li>
    <li><b>select</b>: a gate keeps ideas that are new and differ from each other (area, kind of change, core mechanic).</li>
    <li><b>synthesize</b>: interface contract → behavioural tests (from the contract only) → reference patch, repaired until it passes →
      tests strengthened against broken versions → task description, reviewed so every tested behaviour is stated.</li>
    <li><b>package</b>: a Harbor 0.25 task: <code>instruction.md</code>, <code>tests/</code> with fail_to_pass and pass_to_pass lists,
      <code>solution/patch.diff</code>, <code>environment/Dockerfile</code>, <code>task.toml</code>.</li>
    <li><b>validate</b>: <code>harbor lint</code>, <code>harbor run -a nop</code> → 0.0, <code>harbor run -a oracle</code> → 1.0, an offline re-run,
      and mutation testing of the reference solution.</li>
  </ol></div>
  <h2>Track 1 requirements, live on this site</h2>
  <div class="card"><table><thead><tr><th>Requirement (organizer guide)</th><th>Where you can see it here</th></tr></thead><tbody>
    <tr><td>Feature tasks from a starter repository at a release commit</td><td>Task library: pallets/click 8.5.1, <code>base_commit</code> in every task.toml</td></tr>
    <tr><td>Five distinct tasks</td><td>Five submitted tasks in five feature areas with five kinds of change; "Generate" adds new ones</td></tr>
    <tr><td>Harbor 0.25 task format</td><td>Open any task, or download its package</td></tr>
    <tr><td>nop = 0.0 and oracle = 1.0</td><td>"Validate a task with Harbor" runs both, live</td></tr>
    <tr><td>Automation over manual fixes, repeatability</td><td>"Reproduce our submitted run": strict replay rebuilds the tasks with no API key</td></tr>
    <tr><td>Mutation testing (recommended)</td><td>Evidence tab of every task; generated tasks are mutation-tested live</td></tr>
    <tr><td>No network or credentials in tests</td><td>Offline re-run with Docker networking disabled</td></tr>
    <tr><td>Models and tools declared</td><td>Claude Sonnet 5.5 (pipeline and solver agent), Harbor 0.25, Docker; see docs/TECHNICAL.md</td></tr>
  </tbody></table></div>
  <h2>Honest limits</h2>
  <div class="card"><ul class="req">
    <li>Current coding agents can solve these tasks: Claude Code with Sonnet 5.5 scored 1.0 on all five submitted tasks, so we do not claim they are hard.</li>
    <li>The fairness review and the classification of surviving broken versions are model judgement.</li>
    <li>A live build can fail; failed ideas are shown with the reason and never patched by hand.</li>
    <li>Live jobs are limited to ${STATUS?.live_per_day ?? 15} per visitor per day and by a hard spend cap; one heavy job runs at a time.</li>
  </ul></div>
  <h2>Run it yourself</h2>
  <div class="card"><p>Source, setup and the replay check (no API key needed):
  <a href="https://github.com/anuragmanik7-rgb/innodata-task-factory" target="_blank" rel="noopener">github.com/anuragmanik7-rgb/innodata-task-factory</a>.
  This site is <code>webapp/server.py</code> in that repository (Python standard library, no web framework) in front of the unchanged pipeline.</p></div>`;
}

refreshStatus();
setInterval(refreshStatus, 15000);
route();

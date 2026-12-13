"""Full Speed Clipper hub — dashboard, controls, clip-by-URL, and review UI."""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..config import load_config
from .progress import summarize_progress, write_progress
from ..review.queue import decide, list_approved, list_pending
from ..review.web import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    ReviewHandler,
    _INDEX_HTML as _REVIEW_HTML,
    _clip_payload,
    create_server as create_review_server,
)

_HUB_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="theme-color" content="#f5f5f7" />
  <title>Speed Clipper</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #f5f5f7;
      --surface: rgba(255,255,255,.78);
      --surface-solid: #ffffff;
      --ink: #1d1d1f;
      --muted: #6e6e73;
      --line: rgba(0,0,0,.08);
      --blue: #0071e3;
      --blue-press: #0077ed;
      --green: #248a3d;
      --amber: #b25000;
      --red: #de071c;
      --radius: 18px;
      --shadow: 0 1px 2px rgba(0,0,0,.04), 0 8px 24px rgba(0,0,0,.06);
      --font: "Plus Jakarta Sans", "Helvetica Neue", Helvetica, Arial, sans-serif;
    }
    * { box-sizing: border-box; }
    html { -webkit-text-size-adjust: 100%; }
    body {
      margin: 0; min-height: 100vh; color: var(--ink); font-family: var(--font);
      background:
        radial-gradient(900px 480px at 12% -8%, #dce8f8 0%, transparent 55%),
        radial-gradient(700px 420px at 92% 4%, #e8ece8 0%, transparent 50%),
        linear-gradient(180deg, #eef1f6 0%, var(--bg) 38%, #eceef2 100%);
      background-attachment: fixed;
    }
    a { color: var(--blue); text-decoration: none; }
    .shell { max-width: 1080px; margin: 0 auto; padding: 1.25rem 1.25rem 3.5rem; }
    @media (min-width: 720px) { .shell { padding: 1.75rem 2rem 4rem; } }

    .top {
      display: flex; align-items: center; justify-content: space-between; gap: 1rem;
      margin-bottom: 1.75rem; animation: rise .55s ease both;
    }
    .brand { min-width: 0; }
    .brand-mark {
      font-size: clamp(1.65rem, 4.5vw, 2.35rem); font-weight: 800; letter-spacing: -.045em;
      line-height: 1.05; margin: 0;
    }
    .brand-sub { margin: .35rem 0 0; color: var(--muted); font-size: .95rem; font-weight: 500; }
    .nav {
      display: flex; gap: .35rem; padding: .28rem; background: rgba(255,255,255,.65);
      border: 1px solid var(--line); border-radius: 14px; backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px); flex-shrink: 0;
    }
    .nav a, .nav button {
      appearance: none; border: 0; background: transparent; color: var(--muted);
      font: inherit; font-weight: 600; font-size: .88rem; padding: .55rem .9rem;
      border-radius: 10px; cursor: pointer; text-decoration: none;
    }
    .nav a.active, .nav a:hover, .nav button:hover { color: var(--ink); background: rgba(0,0,0,.04); }
    .nav a.active { background: var(--surface-solid); box-shadow: 0 1px 3px rgba(0,0,0,.08); color: var(--ink); }

    .hero {
      position: relative; overflow: hidden;
      background: var(--surface); border: 1px solid var(--line); border-radius: 28px;
      padding: 1.5rem 1.35rem 1.4rem; box-shadow: var(--shadow);
      backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
      margin-bottom: 1.15rem; animation: rise .65s .05s ease both;
    }
    @media (min-width: 720px) { .hero { padding: 2rem 2.1rem 1.75rem; } }
    .hero::before {
      content: ""; position: absolute; inset: auto -20% -40% 40%; height: 70%;
      background: radial-gradient(circle, rgba(0,113,227,.12), transparent 68%);
      pointer-events: none;
    }
    .hero-top { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: .75rem 1.25rem; margin-bottom: .35rem; }
    .eyebrow {
      margin: 0; font-size: .72rem; font-weight: 700; letter-spacing: .08em;
      text-transform: uppercase; color: var(--blue);
    }
    .stage-pill {
      display: inline-flex; align-items: center; gap: .45rem;
      font-size: .82rem; font-weight: 600; color: var(--muted);
      background: rgba(0,0,0,.04); padding: .35rem .7rem; border-radius: 10px;
    }
    .stage-pill .dot {
      width: .55rem; height: .55rem; border-radius: 50%; background: var(--blue);
      box-shadow: 0 0 0 0 rgba(0,113,227,.45); animation: pulse 1.8s ease infinite;
    }
    .stage-pill.idle .dot { background: #aeaeb2; animation: none; }
    .stage-pill.done .dot { background: var(--green); animation: none; }
    .stage-pill.err .dot { background: var(--red); animation: none; }
    #p-title { margin: .15rem 0 0; font-size: clamp(1.35rem, 3.2vw, 1.85rem); font-weight: 750; letter-spacing: -.03em; }
    #p-simple {
      margin: .55rem 0 0; font-size: clamp(1.05rem, 2.4vw, 1.25rem);
      font-weight: 600; letter-spacing: -.015em; color: var(--ink); max-width: 36rem;
    }
    #p-plain { margin: .4rem 0 0; color: var(--muted); font-size: .92rem; line-height: 1.45; max-width: 40rem; }

    .pgrid {
      display: grid; grid-template-columns: repeat(3, 1fr); gap: .75rem;
      margin: 1.35rem 0 1.15rem;
    }
    @media (max-width: 620px) { .pgrid { grid-template-columns: 1fr; } }
    .pbox {
      text-align: center; padding: 1.1rem .85rem 1rem;
      background: rgba(255,255,255,.72); border: 1px solid var(--line); border-radius: 18px;
      transition: transform .25s ease;
    }
    .pbox:hover { transform: translateY(-2px); }
    .pbox .big {
      font-size: clamp(2.4rem, 6vw, 3.35rem); font-weight: 800; letter-spacing: -.05em;
      line-height: 1; font-variant-numeric: tabular-nums;
    }
    .pbox .lab { margin-top: .45rem; color: var(--muted); font-size: .84rem; font-weight: 550; }
    .pbox.made .big { color: var(--green); }
    .pbox.left .big { color: var(--amber); }
    .bar {
      height: 8px; background: rgba(0,0,0,.06); border-radius: 8px; overflow: hidden;
    }
    .bar > span {
      display: block; height: 100%; width: 0%;
      background: linear-gradient(90deg, #0071e3, #34c759);
      border-radius: 8px; transition: width .7s cubic-bezier(.22,1,.36,1);
    }
    #p-pct { margin-top: .65rem; color: var(--muted); font-size: .88rem; font-weight: 500; }

    .stats {
      display: grid; grid-template-columns: repeat(5, minmax(0,1fr)); gap: .65rem;
      margin-bottom: 1.25rem; animation: rise .7s .1s ease both;
    }
    @media (max-width: 900px) { .stats { grid-template-columns: repeat(2, 1fr); } }
    @media (max-width: 420px) { .stats { grid-template-columns: 1fr 1fr; } }
    .stat {
      background: var(--surface); border: 1px solid var(--line); border-radius: 16px;
      padding: .95rem 1rem; backdrop-filter: blur(12px);
    }
    .stat .n {
      font-size: 1.55rem; font-weight: 750; letter-spacing: -.03em;
      font-variant-numeric: tabular-nums; line-height: 1.1;
    }
    .stat .l { margin-top: .3rem; color: var(--muted); font-size: .78rem; font-weight: 550; line-height: 1.3; }

    .grid {
      display: grid; grid-template-columns: 1.35fr .9fr; gap: 1rem;
      animation: rise .75s .14s ease both;
    }
    @media (max-width: 960px) { .grid { grid-template-columns: 1fr; } }
    .stack { display: flex; flex-direction: column; gap: 1rem; }
    .panel {
      background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
      padding: 1.2rem 1.2rem 1.15rem; box-shadow: var(--shadow);
      backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    }
    .panel h2 {
      margin: 0 0 .2rem; font-size: 1.05rem; font-weight: 720; letter-spacing: -.02em;
    }
    .panel .lead { margin: 0 0 1rem; color: var(--muted); font-size: .88rem; line-height: 1.4; }
    h3 {
      margin: 1.15rem 0 .55rem; font-size: .72rem; color: var(--muted);
      font-weight: 700; text-transform: uppercase; letter-spacing: .07em;
    }
    .actions { display: flex; flex-wrap: wrap; gap: .5rem; }
    button, .linkbtn {
      appearance: none; font: inherit; font-weight: 600; font-size: .88rem;
      border: 1px solid var(--line); background: var(--surface-solid); color: var(--ink);
      border-radius: 12px; padding: .68rem 1rem; cursor: pointer;
      transition: background .15s ease, transform .15s ease, border-color .15s ease;
    }
    button:hover { background: #fafafa; }
    button:active { transform: scale(.98); }
    button.primary {
      background: var(--blue); color: #fff; border-color: transparent;
    }
    button.primary:hover { background: var(--blue-press); }
    button.ok { color: var(--green); border-color: rgba(36,138,61,.25); background: rgba(36,138,61,.06); }
    button.warn { color: var(--amber); border-color: rgba(178,80,0,.22); background: rgba(178,80,0,.06); }
    button.danger { color: var(--red); border-color: rgba(222,7,28,.22); background: rgba(222,7,28,.05); }
    button.ghost { background: transparent; }
    .row { display: flex; gap: .5rem; flex-wrap: wrap; align-items: stretch; }
    input, select {
      flex: 1; min-width: 160px; font: inherit; font-size: .95rem;
      background: #fff; border: 1px solid var(--line); color: var(--ink);
      border-radius: 12px; padding: .75rem .9rem; outline: none;
      transition: border-color .15s ease, box-shadow .15s ease;
    }
    input:focus, select:focus {
      border-color: rgba(0,113,227,.45);
      box-shadow: 0 0 0 4px rgba(0,113,227,.12);
    }
    .hint { margin: .65rem 0 0; color: var(--muted); font-size: .84rem; line-height: 1.4; }
    .msg { margin-top: .85rem; min-height: 1.2rem; color: var(--green); font-size: .9rem; font-weight: 600; }
    .msg.err { color: var(--red); }
    .jobs, .list {
      font-family: ui-monospace, "SF Mono", Consolas, monospace;
      font-size: .76rem; color: var(--muted); white-space: pre-wrap;
      min-height: 2.8rem; max-height: 200px; overflow: auto;
      background: rgba(0,0,0,.025); border-radius: 12px; padding: .75rem .85rem;
      border: 1px solid var(--line);
    }
    .cards { display: grid; gap: .45rem; }
    a.card {
      display: block; color: inherit; padding: .85rem .95rem;
      border: 1px solid var(--line); border-radius: 14px; background: rgba(255,255,255,.65);
      transition: background .15s ease, border-color .15s ease;
    }
    a.card:hover { background: #fff; border-color: rgba(0,113,227,.28); }
    .name { font-weight: 680; letter-spacing: -.01em; }
    .desc { color: var(--muted); font-size: .84rem; margin-top: .18rem; }
    .tag {
      display: inline-block; margin-top: .4rem; font-size: .68rem; font-weight: 700;
      letter-spacing: .04em; text-transform: uppercase; color: var(--green);
    }
    .tag.wait { color: var(--amber); }
    .tag.cloud { color: var(--blue); }
    table { width: 100%; border-collapse: collapse; font-size: .86rem; }
    th, td { text-align: left; padding: .55rem .3rem; border-bottom: 1px solid var(--line); vertical-align: top; }
    th { color: var(--muted); font-weight: 650; font-size: .75rem; text-transform: uppercase; letter-spacing: .04em; }
    footer {
      margin-top: 1.75rem; color: var(--muted); font-size: .8rem; line-height: 1.55;
      text-align: center; animation: rise .8s .18s ease both;
    }
    code { font-family: ui-monospace, Consolas, monospace; font-size: .86em; color: #3a3a3c; }
    @keyframes rise {
      from { opacity: 0; transform: translateY(10px); }
      to { opacity: 1; transform: none; }
    }
    @keyframes pulse {
      0% { box-shadow: 0 0 0 0 rgba(0,113,227,.4); }
      70% { box-shadow: 0 0 0 8px rgba(0,113,227,0); }
      100% { box-shadow: 0 0 0 0 rgba(0,113,227,0); }
    }
  </style>
</head>
<body>
  <div class="shell">
    <header class="top">
      <div class="brand">
        <h1 class="brand-mark">Speed Clipper</h1>
        <p class="brand-sub">Local Shorts studio · uploads stay off</p>
      </div>
      <nav class="nav" aria-label="Primary">
        <a class="active" href="/">Hub</a>
        <a href="/review">Review</a>
        <a href="/approved">Approved</a>
        <button type="button" id="btn-refresh">Refresh</button>
      </nav>
    </header>

    <section class="hero" id="progress-card" aria-live="polite">
      <div class="hero-top">
        <p class="eyebrow">This video</p>
        <div class="stage-pill" id="stage-pill"><span class="dot" aria-hidden="true"></span><span id="stage-text">Checking…</span></div>
      </div>
      <h2 id="p-title">Clip progress</h2>
      <p id="p-simple"></p>
      <p id="p-plain">Checking…</p>
      <div class="pgrid">
        <div class="pbox made"><div class="big" id="p-made">0</div><div class="lab">Created</div></div>
        <div class="pbox"><div class="big" id="p-goal">0</div><div class="lab">Goal</div></div>
        <div class="pbox left"><div class="big" id="p-left">0</div><div class="lab">Still to make</div></div>
      </div>
      <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0" id="p-bar-wrap"><span id="p-bar"></span></div>
      <div id="p-pct">0%</div>
    </section>

    <div class="stats">
      <a class="stat" href="/review" style="text-decoration:none;color:inherit"><div class="n" id="c-review">—</div><div class="l">In review · tap to open</div></a>
      <a class="stat" href="/approved" style="text-decoration:none;color:inherit"><div class="n" id="c-approved">—</div><div class="l">Approved · watch on phone</div></a>
      <div class="stat"><div class="n" id="c-rejected">—</div><div class="l">Rejected</div></div>
      <div class="stat"><div class="n" id="c-pending">—</div><div class="l">Pending packs</div></div>
      <div class="stat"><div class="n" id="c-jobs">—</div><div class="l">Jobs running</div></div>
    </div>

    <div class="grid">
      <div class="stack">
        <section class="panel">
          <h2>Create Shorts</h2>
          <p class="lead">Livestreams record in ~2‑min chunks and clip as each chunk closes. Raw files auto‑delete after 48h. Nothing uploads.</p>
          <div class="row">
            <input id="clip-url" placeholder="https://www.youtube.com/watch?v=…" inputmode="url" autocomplete="off" />
            <select id="clip-channel" aria-label="Channel">
              <option value="ishowspeed">ishowspeed</option>
              <option value="duckybhai">duckybhai</option>
            </select>
            <button class="primary" id="btn-clip-url">Clip</button>
          </div>
          <div class="msg" id="msg"></div>
        </section>

        <section class="panel">
          <h2>Controls</h2>
          <p class="lead">Review queue and pipeline.</p>
          <div class="actions">
            <button class="primary" data-act="start_review">Open Review</button>
            <button class="ok" data-act="approve_all">Approve all</button>
            <button class="warn" data-act="reject_all">Reject all</button>
            <button data-act="start_batch">Overnight batch</button>
            <button data-act="start_live">LIVE 30m</button>
            <button class="danger" data-act="stop_all">Stop all</button>
          </div>
          <h3>Folders</h3>
          <div class="actions">
            <a class="linkbtn" href="/approved" style="appearance:none;border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:12px;padding:.68rem 1rem;font:inherit;font-weight:600;font-size:.88rem;text-decoration:none;display:inline-block">Browse approved</a>
            <button class="ghost" data-act="open_approved">Open folder on PC</button>
            <button class="ghost" data-act="open_review_folder">Review folder</button>
            <button class="ghost" data-act="open_pending">Pending</button>
            <button class="ghost" data-act="open_data">Raw data</button>
            <button class="ghost" data-act="open_studio">YouTube Studio</button>
          </div>
        </section>

        <section class="panel">
          <h2>Review queue</h2>
          <p class="lead">Newest clips waiting for a decision.</p>
          <div id="review-table" class="list">Loading…</div>
        </section>
      </div>

      <div class="stack">
        <section class="panel">
          <h2>Activity</h2>
          <p class="lead">What is running right now.</p>
          <div class="jobs" id="jobs">Loading…</div>
          <h3>Approved by channel</h3>
          <div class="list" id="by-channel">—</div>
        </section>
        <section class="panel">
          <h2>Tools</h2>
          <div class="cards">
            <a class="card" href="/review"><div class="name">Review</div><div class="desc">Watch, approve, reject</div><span class="tag">Built-in</span></a>
            <a class="card" href="/approved"><div class="name">Approved gallery</div><div class="desc">Tap a Short to play — works on phone</div><span class="tag">Built-in</span></a>
            <a class="card" href="https://studio.youtube.com" target="_blank" rel="noopener"><div class="name">YouTube Studio</div><div class="desc">Manual upload only</div><span class="tag cloud">External</span></a>
            <a class="card" href="https://clip.opus.pro" target="_blank" rel="noopener"><div class="name">OpusClip</div><div class="desc">Cloud clipping</div><span class="tag cloud">External</span></a>
            <a class="card" href="http://127.0.0.1:8000" target="_blank" rel="noopener"><div class="name">AutoClip</div><div class="desc">Local if running</div><span class="tag wait">:8000</span></a>
            <a class="card" href="http://127.0.0.1:5175" target="_blank" rel="noopener"><div class="name">OpenShorts</div><div class="desc">Docker + Gemini</div><span class="tag wait">:5175</span></a>
          </div>
        </section>
      </div>
    </div>

    <footer>
      Phone: same Wi‑Fi → <code>http://192.168.18.136:8765/</code><br />
      PC: <code>http://127.0.0.1:8765/</code> · Review <code>/review</code>
    </footer>
  </div>
  <script>
    const $ = (id) => document.getElementById(id);
    const msg = (t, err=false) => { const el=$("msg"); el.textContent=t||""; el.className="msg"+(err?" err":""); };
    function esc(s){ return String(s||"").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

    function setStage(stage, label) {
      const pill = $("stage-pill");
      pill.className = "stage-pill";
      if (!stage || stage === "idle") pill.classList.add("idle");
      else if (stage === "done") pill.classList.add("done");
      else if (stage === "error") pill.classList.add("err");
      $("stage-text").textContent = label || "Idle";
    }

    async function refresh() {
      const r = await fetch("/api/status");
      const d = await r.json();
      $("c-review").textContent = d.review;
      $("c-approved").textContent = d.approved;
      $("c-rejected").textContent = d.rejected;
      $("c-pending").textContent = d.pending ?? 0;
      $("c-jobs").textContent = (d.jobs||[]).length;
      $("jobs").textContent = (d.jobs && d.jobs.length) ? d.jobs.join("\n") : "Nothing running.";
      const ch = d.by_channel || {};
      const keys = Object.keys(ch);
      $("by-channel").textContent = keys.length
        ? keys.map(k => k + ": " + ch[k]).join("\n")
        : "No approved clips yet.";

      const p = d.progress || {};
      const made = p.made || 0, goal = p.goal || 0, left = p.left || 0, pct = p.percent || 0;
      $("p-made").textContent = made;
      $("p-goal").textContent = goal || "—";
      $("p-left").textContent = goal ? left : "—";
      $("p-bar").style.width = (goal ? pct : 0) + "%";
      const wrap = $("p-bar-wrap");
      if (wrap) wrap.setAttribute("aria-valuenow", String(goal ? pct : 0));
      setStage(p.stage, p.stage_label);
      if (goal) {
        $("p-simple").textContent = `Created ${made} of ${goal} Shorts — ${left} more to go.`;
        $("p-pct").textContent = `${pct}% complete · ${made} done · ${left} remaining`;
      } else {
        $("p-simple").textContent = "No active clip goal yet.";
        $("p-pct").textContent = "Start a job to track how many Shorts will be made.";
      }
      const chName = p.channel ? ` · ${p.channel}` : "";
      $("p-title").textContent = (p.active || goal) ? `Clipping${chName}` : "Ready when you are";
      $("p-plain").textContent = [
        p.message || "",
        p.video_id ? `Video ${p.video_id}` : "",
        p.error ? `Error: ${p.error}` : ""
      ].filter(Boolean).join(" · ") || (p.stage_label || "");

      const cr = await fetch("/api/clips");
      const cd = await cr.json();
      const clips = cd.clips || [];
      if (!clips.length) {
        $("review-table").innerHTML = "Queue is empty — Shorts appear here as they finish.";
      } else {
        $("review-table").innerHTML = `<table><thead><tr><th>Score</th><th>Type</th><th>Title</th><th>Risk</th></tr></thead><tbody>` +
          clips.slice(0, 12).map(c => `<tr>
            <td>${esc(c.viral_score)}</td>
            <td>${esc(c.moment_type)}</td>
            <td>${esc((c.title_options&&c.title_options[0]) || c.hook_on_screen || c.clip_id)}</td>
            <td>${esc((c.risk_flags_labels||[]).join(", ") || "—")}</td>
          </tr>`).join("") + `</tbody></table>`;
      }
    }

    async function act(action, extra={}) {
      msg("Working…");
      const r = await fetch("/api/action", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({action, ...extra})
      });
      const d = await r.json();
      if (!r.ok || d.error) throw new Error(d.error || r.statusText);
      msg(d.message || "Done");
      if (action === "start_review") location.href = "/review";
      await refresh();
      return d;
    }

    document.querySelectorAll("[data-act]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try { await act(btn.dataset.act); }
        catch (e) { msg(String(e.message || e), true); }
      });
    });
    $("btn-refresh").addEventListener("click", () => refresh().catch(e => msg(String(e), true)));
    $("btn-clip-url").addEventListener("click", async () => {
      const url = $("clip-url").value.trim();
      const channel = $("clip-channel").value;
      if (!url) { msg("Paste a YouTube URL first", true); return; }
      try { await act("clip_url", {url, channel}); }
      catch (e) { msg(String(e.message || e), true); }
    });
    refresh();
    setInterval(() => refresh().catch(()=>{}), 4000);
  </script>
</body>
</html>
"""

_APPROVED_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="theme-color" content="#f5f5f7" />
  <title>Speed Clipper · Approved</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg:#f5f5f7; --ink:#1d1d1f; --muted:#6e6e73; --line:rgba(0,0,0,.08);
      --blue:#0071e3; --surface:rgba(255,255,255,.82);
      --font:"Plus Jakarta Sans","Helvetica Neue",Helvetica,Arial,sans-serif;
      --shadow:0 1px 2px rgba(0,0,0,.04),0 8px 24px rgba(0,0,0,.06);
    }
    *{box-sizing:border-box}
    body{
      margin:0;min-height:100vh;color:var(--ink);font-family:var(--font);
      background:
        radial-gradient(900px 480px at 12% -8%,#dce8f8 0%,transparent 55%),
        linear-gradient(180deg,#eef1f6 0%,var(--bg) 40%,#eceef2 100%);
      background-attachment:fixed;
    }
    .shell{max-width:1100px;margin:0 auto;padding:1.1rem 1.1rem 3rem}
    .top{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap;margin-bottom:1.25rem}
    h1{margin:0;font-size:clamp(1.45rem,3.5vw,2rem);font-weight:800;letter-spacing:-.04em}
    .sub{margin:.3rem 0 0;color:var(--muted);font-size:.92rem;font-weight:500}
    .nav{display:flex;gap:.35rem;padding:.28rem;background:rgba(255,255,255,.65);border:1px solid var(--line);border-radius:14px}
    .nav a{color:var(--muted);font-weight:600;font-size:.88rem;padding:.55rem .9rem;border-radius:10px;text-decoration:none}
    .nav a.active,.nav a:hover{color:var(--ink);background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.08)}
    .path{
      background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:.85rem 1rem;
      margin-bottom:1rem;font-size:.86rem;color:var(--muted);line-height:1.45;backdrop-filter:blur(12px);
    }
    .path code{color:var(--ink);font-size:.9em;word-break:break-all}
    .grid{
      display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:.75rem;
    }
    @media(min-width:720px){.grid{grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:1rem}}
    .tile{
      display:block;text-decoration:none;color:inherit;background:var(--surface);
      border:1px solid var(--line);border-radius:18px;overflow:hidden;box-shadow:var(--shadow);
      transition:transform .15s ease,border-color .15s ease;
    }
    .tile:active{transform:scale(.98)}
    .thumb{
      aspect-ratio:9/16;background:#111;display:flex;align-items:center;justify-content:center;
      position:relative;overflow:hidden;
    }
    .thumb img,.thumb video{width:100%;height:100%;object-fit:cover;display:block}
    .thumb .play{
      position:absolute;inset:auto auto 12px 12px;background:rgba(0,0,0,.55);color:#fff;
      font-size:.72rem;font-weight:700;padding:.35rem .55rem;border-radius:8px;letter-spacing:.02em;
    }
    .meta{padding:.7rem .75rem .85rem}
    .score{font-weight:800;font-size:1.05rem;letter-spacing:-.02em}
    .title{margin-top:.2rem;font-size:.82rem;font-weight:600;line-height:1.3;color:var(--ink);
      display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
    .ch{margin-top:.35rem;color:var(--muted);font-size:.72rem;font-weight:600}
    .empty{text-align:center;padding:3rem 1rem;color:var(--muted);font-weight:550}
    .viewer{
      position:fixed;inset:0;background:rgba(0,0,0,.72);display:none;align-items:center;justify-content:center;
      padding:1rem;z-index:40;
    }
    .viewer.open{display:flex}
    .viewer-card{
      width:min(420px,100%);background:#0b0b0c;border-radius:20px;overflow:hidden;
      box-shadow:0 20px 60px rgba(0,0,0,.45);
    }
    .viewer-card video{width:100%;max-height:75vh;background:#000;display:block;aspect-ratio:9/16;object-fit:contain}
    .viewer-bar{display:flex;gap:.5rem;flex-wrap:wrap;padding:.85rem;background:#111;color:#eee}
    .viewer-bar button,.viewer-bar a{
      appearance:none;border:0;background:#fff;color:#111;border-radius:10px;padding:.65rem .9rem;
      font:inherit;font-weight:700;font-size:.88rem;cursor:pointer;text-decoration:none;
    }
    .viewer-bar .ghost{background:rgba(255,255,255,.12);color:#fff}
    .viewer-info{flex:1;min-width:140px;font-size:.82rem;color:#c8c8cc;line-height:1.35}
  </style>
</head>
<body>
  <div class="shell">
    <header class="top">
      <div>
        <h1>Approved</h1>
        <p class="sub" id="count">Loading…</p>
      </div>
      <nav class="nav" aria-label="Primary">
        <a href="/">Hub</a>
        <a href="/review">Review</a>
        <a class="active" href="/approved">Approved</a>
      </nav>
    </header>
    <div class="path">
      Saved on this PC in <code id="folder-path">output/approved</code>.
      On your phone: tap any Short below to watch it here — no Windows folder needed.
    </div>
    <div class="grid" id="grid"><div class="empty">Loading approved Shorts…</div></div>
  </div>

  <div class="viewer" id="viewer" aria-hidden="true">
    <div class="viewer-card">
      <video id="player" controls playsinline></video>
      <div class="viewer-bar">
        <div class="viewer-info" id="viewer-info"></div>
        <a class="ghost" id="open-file" href="#" target="_blank" rel="noopener">Open file</a>
        <button type="button" id="close-viewer">Close</button>
      </div>
    </div>
  </div>

  <script>
    const grid = document.getElementById("grid");
    const viewer = document.getElementById("viewer");
    const player = document.getElementById("player");
    const info = document.getElementById("viewer-info");
    const openFile = document.getElementById("open-file");

    function esc(s){
      return String(s||"").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    function openClip(c){
      if (!c.video_url) return;
      player.src = c.video_url;
      info.textContent = (c.hook_on_screen || c.clip_id || "Short") + " · score " + (c.viral_score ?? "—");
      openFile.href = c.video_url;
      viewer.classList.add("open");
      viewer.setAttribute("aria-hidden","false");
      player.play().catch(()=>{});
    }
    function closeViewer(){
      player.pause();
      player.removeAttribute("src");
      player.load();
      viewer.classList.remove("open");
      viewer.setAttribute("aria-hidden","true");
    }
    document.getElementById("close-viewer").onclick = closeViewer;
    viewer.addEventListener("click", (e) => { if (e.target === viewer) closeViewer(); });

    async function load(){
      const r = await fetch("/api/approved");
      const d = await r.json();
      document.getElementById("count").textContent = (d.count||0) + " Shorts ready";
      if (d.folder) document.getElementById("folder-path").textContent = d.folder;
      const clips = d.clips || [];
      if (!clips.length){
        grid.innerHTML = '<div class="empty">No approved Shorts yet. Approve some in Review first.</div>';
        return;
      }
      grid.innerHTML = clips.map((c,i) => {
        const title = (c.title_options && c.title_options[c.selected_title_index||0]) || c.hook_on_screen || c.clip_id || "Short";
        const media = c.thumb_url
          ? `<img src="${esc(c.thumb_url)}" alt="" loading="lazy" />`
          : (c.video_url ? `<video muted preload="metadata" src="${esc(c.video_url)}#t=0.1"></video>` : "");
        return `<a class="tile" href="${esc(c.video_url||'#')}" data-i="${i}">
          <div class="thumb">${media}<span class="play">Play</span></div>
          <div class="meta">
            <div class="score">${esc(c.viral_score ?? "—")}</div>
            <div class="title">${esc(title)}</div>
            <div class="ch">${esc(c.channel_name || c.channel_id || "")}</div>
          </div>
        </a>`;
      }).join("");
      grid.querySelectorAll(".tile").forEach((el) => {
        el.addEventListener("click", (ev) => {
          ev.preventDefault();
          const c = clips[Number(el.dataset.i)];
          openClip(c);
        });
      });
      window.__clips = clips;
    }
    load().catch(e => { grid.innerHTML = `<div class="empty">${esc(e.message||e)}</div>`; });
  </script>
</body>
</html>
"""


def _count_meta(folder: Path) -> int:
    if not folder.exists():
        return 0
    return sum(1 for _ in folder.glob("*/*/meta.json"))


def _by_channel(folder: Path) -> dict[str, int]:
    out: dict[str, int] = {}
    if not folder.exists():
        return out
    for meta in folder.glob("*/*/meta.json"):
        ch = meta.parent.parent.name
        out[ch] = out.get(ch, 0) + 1
    return dict(sorted(out.items()))


def _count_pending(root: Path) -> int:
    pending = root / "output" / "pending"
    if not pending.exists():
        return 0
    return sum(1 for _ in pending.glob("*/*/meta.json"))


def _list_jobs() -> list[str]:
    try:
        ps = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.CommandLine -and ("
            "$_.CommandLine -match 'overnight_batch|run_pipeline|run_live|watch_studio|yt-dlp|clip_one_url' -or "
            "($_.CommandLine -match 'speed-clipper' -and $_.Name -match 'python|yt-dlp')"
            ") -and $_.CommandLine -notmatch 'hub_ui|review_ui' } | "
            "ForEach-Object { "
            "$c=$_.CommandLine; if($c.Length -gt 110){$c=$c.Substring(0,110)+'...'}; "
            "\"$($_.ProcessId) $($_.Name): $c\" }"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=12,
        )
        return [ln.strip() for ln in out.splitlines() if ln.strip()][:30]
    except Exception as exc:  # noqa: BLE001
        return [f"(could not list jobs: {exc})"]


def _kill_jobs() -> int:
    ps = (
        "$n=0; Get-CimInstance Win32_Process | Where-Object { "
        "$_.CommandLine -and ("
        "$_.CommandLine -match 'overnight_batch|watch_studio_upload|run_pipeline|run_live|yt-dlp|clip_one_url' -or "
        "($_.CommandLine -match 'D:\\\\speed-clipper' -and $_.Name -match 'python|yt-dlp' "
        "-and $_.CommandLine -notmatch 'hub_ui|review_ui')"
        ") } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $n++ }; "
        "Get-Process ffmpeg,yt-dlp -ErrorAction SilentlyContinue | ForEach-Object { "
        "Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue; $n++ }; $n"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
        return int((out or "0").strip().splitlines()[-1] or 0)
    except Exception:
        return 0


def _python(root: Path) -> Path:
    py = root / ".venv" / "Scripts" / "python.exe"
    return py if py.exists() else Path("python")


def _spawn(root: Path, args: list[str], env_extra: dict[str, str] | None = None) -> None:
    env = os.environ.copy()
    env["SPEEDCLIP_FAST_REFRAME"] = "1"
    env["SPEEDCLIP_FAST_LLM"] = "1"
    env.pop("SPEEDCLIP_ALLOW_STUDIO_UPLOAD", None)
    if env_extra:
        env.update(env_extra)
    flags = 0
    if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        flags |= subprocess.CREATE_NEW_PROCESS_GROUP
    if hasattr(subprocess, "DETACHED_PROCESS"):
        flags |= subprocess.DETACHED_PROCESS
    subprocess.Popen(
        args,
        cwd=str(root),
        env=env,
        creationflags=flags,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _start_batch(root: Path) -> None:
    write_progress(
        root,
        active=True,
        stage="queued",
        url="",
        channel="batch",
        video_id="",
        goal=100,
        message="Overnight batch targeting ~100 Shorts total",
        error="",
    )
    _spawn(
        root,
        [
            str(_python(root)),
            "-u",
            str(root / "scripts" / "overnight_batch.py"),
            "--target",
            "100",
            "--max-videos",
            "8",
            "--workers",
            "1",
            "--skip-llm-packaging",
        ],
    )


def _start_live(root: Path, channel: str = "ishowspeed", minutes: int = 30) -> None:
    write_progress(
        root,
        active=True,
        stage="downloading",
        url="",
        channel=channel,
        video_id="live",
        goal=60,
        message=f"LIVE chunks for {channel} — clipping as segments close; raw deleted after 48h",
        error="",
    )
    _spawn(
        root,
        [
            str(_python(root)),
            "-u",
            str(root / "run_live.py"),
            "--channel",
            channel,
            "--minutes",
            str(minutes),
            "--goal",
            "60",
        ],
    )


def _start_clip_url(root: Path, url: str, channel: str) -> None:
    if not re.match(r"^https?://", url, re.I):
        raise ValueError("URL must start with http:// or https://")
    if "youtube.com" not in url and "youtu.be" not in url:
        raise ValueError("Only YouTube URLs are supported here")
    channel = channel.strip() or "ishowspeed"
    vid = url.split("v=")[-1].split("&")[0].split("/")[-1]
    if "/live" in url.lower():
        vid = url.rstrip("/").split("/")[-1] or vid
    write_progress(
        root,
        active=True,
        stage="queued",
        url=url,
        channel=channel,
        video_id=vid,
        goal=60,
        message="Queued — livestreams record in chunks & clip as they close; raw data purged after 48h",
        error="",
    )
    _spawn(
        root,
        [
            str(_python(root)),
            "-u",
            str(root / "scripts" / "clip_one_url.py"),
            url,
            "--channel",
            channel,
            "--fmt",
            "1080",
            "--keep-top",
            "60",
            "--min-score",
            "22",
            "--candidates",
            "100",
            "--live",
        ],
    )


def _open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(["explorer", str(path)])


def _open_studio(root: Path) -> None:
    # Manual Studio only — never enable paste helper
    ps1 = root / "scripts" / "open_youtube_studio.ps1"
    if ps1.exists():
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
            cwd=str(root),
        )
    else:
        subprocess.Popen(["cmd", "/c", "start", "", "https://studio.youtube.com"])


class HubHandler(ReviewHandler):
    """ReviewHandler + hub dashboard and control APIs."""

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/", "/index.html", "/hub"}:
            self._send(200, _HUB_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path in {"/review", "/review/"}:
            self._send(200, _REVIEW_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path in {"/approved", "/approved/"}:
            self._send(200, _APPROVED_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/status":
            self._json(
                200,
                {
                    "review": _count_meta(self.review_root),
                    "approved": _count_meta(self.approved_dir),
                    "rejected": _count_meta(self.rejected_dir),
                    "pending": _count_pending(self.root),
                    "by_channel": _by_channel(self.approved_dir),
                    "jobs": _list_jobs(),
                    "progress": summarize_progress(self.root),
                },
            )
            return
        if path == "/api/approved":
            items = list_approved(self.approved_dir, limit=200)
            clips = [_clip_payload(item, self.root, "") for item in items]
            # Drop clips with no playable file so phone gallery stays clean
            clips = [c for c in clips if c.get("video_url")]
            self._json(
                200,
                {
                    "count": len(clips),
                    "folder": str(self.approved_dir),
                    "clips": clips,
                },
            )
            return
        if path == "/api/clips" or path.startswith("/media/"):
            super().do_GET()
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/action":
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                self._json(400, {"error": "invalid JSON"})
                return
            action = str(payload.get("action") or "").strip()
            try:
                msg = self._run_action(action, payload)
            except Exception as exc:  # noqa: BLE001
                self._json(500, {"error": str(exc)})
                return
            self._json(200, {"ok": True, "message": msg})
            return
        super().do_POST()

    def _bulk_decide(self, decision: str) -> int:
        n = 0
        with self._lock:
            pending = list_pending(self.review_root)
            for item in pending:
                decide(
                    Path(item["_meta_path"]),
                    decision,
                    title_index=0 if decision == "approve" else None,
                    approved_dir=self.approved_dir,
                    rejected_dir=self.rejected_dir,
                )
                n += 1
        return n

    def _run_action(self, action: str, payload: dict[str, Any]) -> str:
        if action == "start_review":
            return "Opening review page"
        if action == "approve_all":
            return f"Approved {self._bulk_decide('approve')} clips"
        if action == "reject_all":
            return f"Rejected {self._bulk_decide('reject')} clips"
        if action == "start_batch":
            _start_batch(self.root)
            return "Overnight batch started (FAST modes)"
        if action == "start_live":
            channel = str(payload.get("channel") or "ishowspeed")
            _start_live(self.root, channel=channel, minutes=30)
            return f"LIVE mode started for {channel} (30 minutes)"
        if action == "clip_url":
            url = str(payload.get("url") or "").strip()
            channel = str(payload.get("channel") or "ishowspeed").strip()
            _start_clip_url(self.root, url, channel)
            return f"Clipping started for {channel}: {url}"
        if action == "stop_all":
            n = _kill_jobs()
            return f"Stopped {n} job process(es). Hub stays up."
        if action == "open_approved":
            _open_folder(self.approved_dir)
            return f"Opened {self.approved_dir}"
        if action == "open_review_folder":
            _open_folder(self.review_root)
            return f"Opened {self.review_root}"
        if action == "open_pending":
            p = self.root / "output" / "pending"
            _open_folder(p)
            return f"Opened {p}"
        if action == "open_data":
            p = self.root / "data" / "channels"
            _open_folder(p)
            return f"Opened {p}"
        if action == "open_studio":
            _open_studio(self.root)
            return "Opened YouTube Studio (manual — no upload paste)"
        raise ValueError(f"unknown action: {action}")


def create_hub_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    srv = create_review_server(host, port)
    bound = srv.RequestHandlerClass
    hub = type(
        "BoundHubHandler",
        (HubHandler,),
        {
            "root": bound.root,
            "review_root": bound.review_root,
            "approved_dir": bound.approved_dir,
            "rejected_dir": bound.rejected_dir,
            "platform_warning": bound.platform_warning,
            "_lock": bound._lock,
        },
    )
    srv.RequestHandlerClass = hub
    return srv


def run_hub(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    cfg = load_config()
    try:
        from ..retention import cleanup_raw

        ret = cfg.get("retention") or {}
        if ret.get("cleanup_on_hub_start", True):
            root = Path(__file__).resolve().parents[2]
            cleanup_raw(root, max_age_hours=float(ret.get("raw_max_age_hours") or 48))
    except Exception:
        pass
    server = create_hub_server(host, port)
    url = f"http://{host}:{port}/"
    print(f"Speed Clipper Hub: {url}")
    print(f"Review page:        {url}review")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()

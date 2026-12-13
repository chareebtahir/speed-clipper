"""Local web UI for the review queue — approve / reject / skip with video preview."""
from __future__ import annotations

import json
import mimetypes
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from ..config import load_config, project_root
from ..risk import PLATFORM_WARNING, summarize_flags, warning_text
from .queue import decide, list_pending

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

_INDEX_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="theme-color" content="#f5f5f7" />
  <title>Speed Clipper · Review</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #f5f5f7;
      --surface: rgba(255,255,255,.78);
      --line: rgba(0,0,0,.08);
      --ink: #1d1d1f;
      --muted: #6e6e73;
      --blue: #0071e3;
      --ok: #248a3d;
      --bad: #de071c;
      --warn: #b25000;
      --font: "Plus Jakarta Sans", "Helvetica Neue", Helvetica, Arial, sans-serif;
      --shadow: 0 1px 2px rgba(0,0,0,.04), 0 8px 24px rgba(0,0,0,.06);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; color: var(--ink); font-family: var(--font);
      background:
        radial-gradient(900px 480px at 12% -8%, #dce8f8 0%, transparent 55%),
        radial-gradient(700px 420px at 92% 4%, #e8ece8 0%, transparent 50%),
        linear-gradient(180deg, #eef1f6 0%, var(--bg) 40%, #eceef2 100%);
      background-attachment: fixed;
    }
    header {
      display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap;
      padding: 1.25rem 1.25rem 0.5rem; max-width: 1100px; margin: 0 auto;
    }
    .brand { min-width: 0; }
    h1 { margin: 0; font-size: clamp(1.45rem, 3.5vw, 2rem); font-weight: 800; letter-spacing: -0.04em; }
    .sub { margin: .3rem 0 0; color: var(--muted); font-size: .92rem; font-weight: 500; }
    .count { color: var(--muted); font-size: 0.95rem; font-weight: 600; }
    .top-nav {
      display: flex; gap: .35rem; padding: .28rem; background: rgba(255,255,255,.65);
      border: 1px solid var(--line); border-radius: 14px; backdrop-filter: blur(16px);
    }
    .top-nav a {
      color: var(--muted); font-weight: 600; font-size: .88rem; padding: .55rem .9rem;
      border-radius: 10px; text-decoration: none;
    }
    .top-nav a.active, .top-nav a:hover { color: var(--ink); background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.08); }
    .layout {
      display: grid; grid-template-columns: minmax(260px, 380px) 1fr; gap: 1.1rem;
      max-width: 1100px; margin: 0 auto; padding: 0.75rem 1.25rem 2.5rem;
    }
    @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }
    .panel {
      background: var(--surface); border: 1px solid var(--line); border-radius: 22px;
      padding: 1.1rem; box-shadow: var(--shadow); backdrop-filter: blur(14px);
    }
    video {
      width: 100%; max-height: 72vh; background: #000; border-radius: 16px;
      aspect-ratio: 9 / 16; object-fit: contain;
    }
    .meta-grid {
      display: grid; grid-template-columns: 6.5rem 1fr; gap: 0.4rem 0.75rem;
      font-size: 0.92rem; margin-top: 0.35rem;
    }
    .k { color: var(--muted); font-weight: 550; }
    .v { word-break: break-word; font-weight: 550; }
    .flags { color: var(--bad); font-weight: 700; }
    .warn {
      margin-top: 0.85rem; padding: 0.75rem 0.85rem; border-radius: 12px;
      background: rgba(178,80,0,.08); border: 1px solid rgba(178,80,0,.2);
      color: var(--warn); font-size: 0.86rem; line-height: 1.4;
    }
    .signals {
      margin-top: 0.75rem; font-family: ui-monospace, Consolas, monospace;
      font-size: 0.76rem; color: var(--muted); white-space: pre-wrap;
      background: rgba(0,0,0,.03); border-radius: 12px; padding: .7rem .8rem; border: 1px solid var(--line);
    }
    .titles { margin-top: 1rem; display: grid; gap: 0.45rem; }
    .title-opt {
      display: flex; gap: 0.6rem; align-items: flex-start; padding: 0.7rem 0.8rem;
      border: 1px solid var(--line); border-radius: 12px; cursor: pointer;
      background: #fff; color: inherit; text-align: left; width: 100%; font: inherit; font-weight: 550;
    }
    .title-opt:hover { border-color: rgba(0,113,227,.35); }
    .title-opt.selected {
      border-color: rgba(0,113,227,.55); background: rgba(0,113,227,.08);
    }
    .title-opt .idx { color: var(--muted); font-size: 0.8rem; min-width: 1.4rem; font-weight: 700; }
    .actions { display: flex; flex-wrap: wrap; gap: 0.55rem; margin-top: 1.1rem; }
    button.act {
      border: 0; border-radius: 12px; padding: 0.78rem 1.15rem; font-weight: 700;
      font-size: 0.95rem; cursor: pointer; font-family: inherit;
    }
    button.act:disabled { opacity: 0.45; cursor: not-allowed; }
    button.approve { background: var(--ok); color: #fff; }
    button.reject { background: var(--bad); color: #fff; }
    button.skip { background: #fff; color: var(--ink); border: 1px solid var(--line); }
    .status { margin-top: 0.75rem; min-height: 1.25rem; color: var(--muted); font-size: 0.9rem; font-weight: 550; }
    .empty {
      padding: 4rem 1.25rem; text-align: center; color: var(--muted); max-width: 1100px;
      margin: 2rem auto; font-size: 1.05rem; font-weight: 550;
    }
    .nav-row { display: flex; gap: 0.5rem; margin-bottom: 0.85rem; }
    .nav-row button {
      background: #fff; color: var(--ink); border: 1px solid var(--line); border-radius: 10px;
      padding: 0.45rem 0.85rem; cursor: pointer; font: inherit; font-weight: 600; font-size: .88rem;
    }
    .clip-id { font-family: ui-monospace, Consolas, monospace; font-size: 0.82rem; color: var(--muted); margin-bottom: .35rem; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>Speed Clipper</h1>
      <p class="sub">Review · approve or reject each Short</p>
    </div>
    <div style="display:flex;align-items:center;gap:1rem;flex-wrap:wrap">
      <nav class="top-nav" aria-label="Primary">
        <a href="/">Hub</a>
        <a class="active" href="/review">Review</a>
        <a href="/approved">Approved</a>
      </nav>
      <div class="count" id="count">Loading…</div>
    </div>
  </header>
  <div id="empty" class="empty" hidden>No clips pending review.</div>
  <div id="app" class="layout" hidden>
    <section class="panel">
      <div class="nav-row">
        <button type="button" id="prevBtn">← Prev</button>
        <button type="button" id="nextBtn">Next →</button>
      </div>
      <video id="player" controls playsinline></video>
    </section>
    <section class="panel">
      <div class="clip-id" id="clipId"></div>
      <div class="meta-grid" id="meta"></div>
      <div class="warn" id="warn" hidden></div>
      <div class="signals" id="signals"></div>
      <div class="titles" id="titles"></div>
      <div class="actions">
        <button class="act approve" id="approveBtn" type="button">Approve (A)</button>
        <button class="act reject" id="rejectBtn" type="button">Reject (R)</button>
        <button class="act skip" id="skipBtn" type="button">Skip (S)</button>
      </div>
      <div class="status" id="status"></div>
    </section>
  </div>
  <script>
    let clips = [];
    let index = 0;
    let titleIndex = 0;
    let busy = false;

    const $ = (id) => document.getElementById(id);

    async function api(path, opts) {
      const res = await fetch(path, opts);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || res.statusText || "Request failed");
      return data;
    }

    function row(k, v, cls) {
      return `<div class="k">${k}</div><div class="v ${cls || ""}">${v ?? ""}</div>`;
    }

    function render() {
      if (!clips.length) {
        $("app").hidden = true;
        $("empty").hidden = false;
        $("count").textContent = "0 pending";
        return;
      }
      $("empty").hidden = true;
      $("app").hidden = false;
      const item = clips[index];
      $("count").textContent = `${index + 1} / ${clips.length} pending`;
      $("clipId").textContent = item.clip_id || "";
      const flags = (item.risk_flags_labels || []).join(", ") || "none";
      $("meta").innerHTML = [
        row("Score", item.viral_score ?? "?"),
        row("Type", item.moment_type ?? "?"),
        row("Reason", item.pick_reason || item.reason || ""),
        row("Hook", item.hook_on_screen || ""),
        row("Live", item.live ? "yes" : "no"),
        row("Risk flags", flags, flags !== "none" ? "flags" : ""),
        row("Channel", item.channel_name || item.channel_id || ""),
      ].join("");
      if (item.platform_warning && flags !== "none") {
        $("warn").hidden = false;
        $("warn").textContent = item.platform_warning;
      } else {
        $("warn").hidden = true;
      }
      $("signals").textContent = JSON.stringify(item.signal_scores || {}, null, 2);
      const titles = item.title_options || [];
      titleIndex = Math.min(titleIndex, Math.max(0, titles.length - 1));
      $("titles").innerHTML = titles.map((t, i) =>
        `<button type="button" class="title-opt ${i === titleIndex ? "selected" : ""}" data-i="${i}">
          <span class="idx">${i}</span><span>${escapeHtml(t)}</span>
        </button>`
      ).join("") || `<div class="k">No title options</div>`;
      $("titles").querySelectorAll(".title-opt").forEach((btn) => {
        btn.addEventListener("click", () => {
          titleIndex = Number(btn.dataset.i);
          renderTitlesOnly();
        });
      });
      const player = $("player");
      const nextSrc = item.video_url || "";
      if (!nextSrc) {
        player.removeAttribute("src");
        player.load();
        player.dataset.src = "";
        $("status").textContent = "No video file found for this clip.";
      } else if (player.dataset.src !== nextSrc) {
        player.dataset.src = nextSrc;
        player.src = nextSrc;
        player.load();
        $("status").textContent = "";
      } else {
        $("status").textContent = "";
      }
    }

    function renderTitlesOnly() {
      $("titles").querySelectorAll(".title-opt").forEach((btn) => {
        btn.classList.toggle("selected", Number(btn.dataset.i) === titleIndex);
      });
    }

    function escapeHtml(s) {
      return String(s)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
    }

    async function refresh(keepId) {
      const data = await api("/api/clips");
      clips = data.clips || [];
      if (keepId) {
        const i = clips.findIndex((c) => c.clip_id === keepId);
        index = i >= 0 ? i : Math.min(index, Math.max(0, clips.length - 1));
      } else {
        index = Math.min(index, Math.max(0, clips.length - 1));
      }
      titleIndex = 0;
      render();
    }

    async function doDecide(decision) {
      if (busy || !clips.length) return;
      busy = true;
      ["approveBtn", "rejectBtn", "skipBtn"].forEach((id) => $(id).disabled = true);
      try {
        if (decision === "skip") {
          index = (index + 1) % clips.length;
          titleIndex = 0;
          render();
          $("status").textContent = "Skipped";
          return;
        }
        const item = clips[index];
        $("status").textContent = decision === "approve" ? "Approving…" : "Rejecting…";
        await api("/api/decide", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            meta_path: item.meta_path,
            decision,
            title_index: decision === "approve" ? titleIndex : null,
          }),
        });
        $("status").textContent = decision === "approve" ? "Approved" : "Rejected";
        await refresh();
      } catch (err) {
        $("status").textContent = String(err.message || err);
      } finally {
        busy = false;
        ["approveBtn", "rejectBtn", "skipBtn"].forEach((id) => $(id).disabled = false);
      }
    }

    $("approveBtn").onclick = () => doDecide("approve");
    $("rejectBtn").onclick = () => doDecide("reject");
    $("skipBtn").onclick = () => doDecide("skip");
    $("prevBtn").onclick = () => {
      if (!clips.length) return;
      index = (index - 1 + clips.length) % clips.length;
      titleIndex = 0;
      render();
    };
    $("nextBtn").onclick = () => {
      if (!clips.length) return;
      index = (index + 1) % clips.length;
      titleIndex = 0;
      render();
    };

    document.addEventListener("keydown", (e) => {
      if (e.target.matches("input, textarea, select")) return;
      const k = e.key.toLowerCase();
      if (k === "a") doDecide("approve");
      else if (k === "r") doDecide("reject");
      else if (k === "s") doDecide("skip");
      else if (k === "arrowleft") $("prevBtn").click();
      else if (k === "arrowright") $("nextBtn").click();
      else if (k >= "0" && k <= "9") {
        const titles = (clips[index] && clips[index].title_options) || [];
        const n = Number(k);
        if (n < titles.length) { titleIndex = n; renderTitlesOnly(); }
      }
    });

    refresh().catch((err) => {
      $("count").textContent = "Error";
      $("empty").hidden = false;
      $("empty").textContent = String(err.message || err);
    });
  </script>
</body>
</html>
"""


def _safe_under(root: Path, path: Path) -> Path | None:
    try:
        resolved = path.resolve()
        root_r = root.resolve()
        resolved.relative_to(root_r)
        return resolved if resolved.is_file() else None
    except (OSError, ValueError):
        return None


def _clip_payload(item: dict[str, Any], root: Path, warn: str) -> dict[str, Any]:
    titles = (item.get("packaging") or {}).get("title_options") or []
    meta_path = Path(item["_meta_path"])
    clip_path = Path(item.get("clip_path") or "")
    if not clip_path.is_file():
        # fall back to first mp4 in item dir
        mp4s = list(meta_path.parent.glob("*.mp4"))
        clip_path = mp4s[0] if mp4s else clip_path
    thumb = Path(item.get("thumb_path") or "")
    if not thumb.is_file():
        jpgs = list(meta_path.parent.glob("*thumb*.jpg")) + list(meta_path.parent.glob("*.jpg"))
        thumb = jpgs[0] if jpgs else thumb

    def media_url(p: Path) -> str | None:
        safe = _safe_under(root, p) if p and str(p) else None
        if not safe:
            return None
        rel = safe.relative_to(root.resolve()).as_posix()
        return f"/media/{rel}"

    return {
        "clip_id": item.get("clip_id"),
        "viral_score": item.get("viral_score"),
        "moment_type": item.get("moment_type"),
        "pick_reason": item.get("pick_reason") or item.get("reason"),
        "hook_on_screen": item.get("hook_on_screen"),
        "live": bool(item.get("live")),
        "channel_id": item.get("channel_id"),
        "channel_name": item.get("channel_name"),
        "signal_scores": item.get("signal_scores") or {},
        "risk_flags_labels": summarize_flags(item),
        "platform_warning": warn or PLATFORM_WARNING,
        "title_options": titles,
        "selected_title_index": (item.get("packaging") or {}).get("selected_title_index", 0),
        "meta_path": str(meta_path),
        "video_url": media_url(clip_path),
        "thumb_url": media_url(thumb),
    }


class ReviewHandler(BaseHTTPRequestHandler):
    root: Path
    review_root: Path
    approved_dir: Path
    rejected_dir: Path
    platform_warning: str
    _lock: threading.Lock

    def log_message(self, fmt: str, *args: Any) -> None:  # quieter console
        if self.path.startswith("/media/"):
            return
        super().log_message(fmt, *args)

    def _send(self, code: int, body: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: Any) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self._send(code, raw, "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/", "/index.html"}:
            self._send(200, _INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/clips":
            with self._lock:
                pending = list_pending(self.review_root)
            clips = [_clip_payload(item, self.root, self.platform_warning) for item in pending]
            self._json(200, {"count": len(clips), "clips": clips})
            return
        if path.startswith("/media/"):
            rel = unquote(path[len("/media/") :])
            # normalize and reject traversal
            if ".." in Path(rel).parts or rel.startswith(("/", "\\")):
                self._json(400, {"error": "invalid path"})
                return
            target = _safe_under(self.root, self.root / rel)
            if not target:
                self._json(404, {"error": "file not found"})
                return
            self._serve_file(target)
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/api/decide":
            self._json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._json(400, {"error": "invalid JSON"})
            return

        decision = str(payload.get("decision") or "").lower().strip()
        if decision not in {"approve", "reject"}:
            self._json(400, {"error": "decision must be approve or reject"})
            return

        meta_path = Path(str(payload.get("meta_path") or ""))
        safe_meta = _safe_under(self.root, meta_path)
        if not safe_meta or safe_meta.name != "meta.json":
            self._json(400, {"error": "invalid meta_path"})
            return

        title_index = payload.get("title_index")
        if title_index is not None:
            try:
                title_index = int(title_index)
            except (TypeError, ValueError):
                self._json(400, {"error": "invalid title_index"})
                return

        try:
            with self._lock:
                result = decide(
                    safe_meta,
                    decision,
                    title_index=title_index if decision == "approve" else None,
                    approved_dir=self.approved_dir,
                    rejected_dir=self.rejected_dir,
                )
        except Exception as exc:  # noqa: BLE001 — surface to UI
            self._json(500, {"error": str(exc)})
            return

        self._json(
            200,
            {
                "ok": True,
                "status": result.get("status"),
                "clip_id": result.get("clip_id"),
                "moved_to": result.get("_moved_to"),
            },
        )

    def _serve_file(self, path: Path) -> None:
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        size = path.stat().st_size
        range_header = self.headers.get("Range")
        if range_header:
            m = re.match(r"bytes=(\d*)-(\d*)", range_header.strip())
            if m:
                start_s, end_s = m.group(1), m.group(2)
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
                end = min(end, size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                length = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                with path.open("rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining:
                        chunk = f.read(min(1024 * 256, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                return

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        with path.open("rb") as f:
            while True:
                chunk = f.read(1024 * 256)
                if not chunk:
                    break
                self.wfile.write(chunk)


def create_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    root = project_root()
    cfg = load_config()
    review_root = root / "output" / "review"
    approved = root / "output" / "approved"
    rejected = root / "output" / "rejected"
    approved.mkdir(parents=True, exist_ok=True)
    rejected.mkdir(parents=True, exist_ok=True)

    handler = type(
        "BoundReviewHandler",
        (ReviewHandler,),
        {
            "root": root,
            "review_root": review_root,
            "approved_dir": approved,
            "rejected_dir": rejected,
            "platform_warning": warning_text(cfg) or PLATFORM_WARNING,
            "_lock": threading.Lock(),
        },
    )
    return ThreadingHTTPServer((host, port), handler)


def run_review_ui(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    server = create_server(host, port)
    url = f"http://{host}:{port}/"
    print(f"Review UI: {url}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_review_ui()

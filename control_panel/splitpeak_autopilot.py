"""SplitPeak Autopilot — desktop control center for the Shorts pipeline.

Starts, stops and monitors every background job (24/7 factory, web hub,
uploader, live recorder, one-off clips), tracks the YouTube Studio upload
pipeline, restarts jobs that crash, checks requirements, and edits the
channel list and factory settings.

Run from source:   .venv\\Scripts\\pythonw.exe control_panel\\splitpeak_autopilot.py
Build the .exe:    scripts\\build_control_panel.ps1
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

import tkinter as tk
from tkinter import messagebox, ttk

import psutil
import yaml

APP_NAME = "SplitPeak Autopilot"
APP_VERSION = "2.0"
CHROME_PROFILE_DIR = "Profile 4"
HUB_PORT = 8765
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


# ── project paths ────────────────────────────────────────────────────────────


def find_root() -> Path:
    starts: list[Path] = []
    if getattr(sys, "frozen", False):
        starts.append(Path(sys.executable).resolve().parent)
    starts.append(Path(__file__).resolve().parent)
    starts.append(Path.cwd())
    for start in starts:
        for p in (start, *start.parents):
            if (p / "config.yaml").exists() and (p / "scripts" / "auto_factory_24_7.py").exists():
                return p
    return Path(r"D:\speed-clipper")


ROOT = find_root()
LOGS = ROOT / "logs"
OUTPUT = ROOT / "output"
CONFIG_PATH = ROOT / "config.yaml"
SETTINGS_PATH = ROOT / "control_panel_settings.json"
PROGRESS_PATH = OUTPUT / "hub_progress.json"
STARTUP_DIR = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
STARTUP_CMD = STARTUP_DIR / "SplitPeakAutopilot.cmd"
OLD_STARTUP_CMD = STARTUP_DIR / "SpeedClipperControl.cmd"
DUAL_LOG = LOGS / "dual_upload_stdout.log"
INFLIGHT_PATH = ROOT / "data" / "upload_inflight.json"
LOG_ROTATE_BYTES = 20 * 1024 * 1024

DEFAULT_SETTINGS: dict[str, Any] = {
    "auto_approve": True,
    "factory_target": 60,
    "factory_max_videos": 3,
    "factory_sleep": 180,
    "upload_mode": "youtube",
    "tiktok_from_zero": False,
    "autostart_factory": True,
    "autostart_hub": True,
    "autostart_uploader": True,
    "minimize_on_autostart": True,
    "auto_restart": True,
}


def load_settings() -> dict[str, Any]:
    data = dict(DEFAULT_SETTINGS)
    try:
        data.update(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")))
    except Exception:
        pass
    # TikTok uploading is disabled — always force YouTube-only.
    data["upload_mode"] = "youtube"
    data["tiktok_from_zero"] = False
    return data


def save_settings(data: dict[str, Any]) -> None:
    SETTINGS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}


def save_config(cfg: dict[str, Any]) -> None:
    shutil.copy2(CONFIG_PATH, CONFIG_PATH.with_suffix(".yaml.bak"))
    tmp = CONFIG_PATH.with_suffix(".yaml.tmp")
    tmp.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)


def library_index() -> list[dict[str, Any]]:
    """Every created Short plus whether YouTube and TikTok already have it."""
    yt = read_json(OUTPUT / "schedule_state.json")
    tt = read_json(OUTPUT / "tiktok_state.json")
    yt_done = set(yt.get("scheduled") or [])
    yt_fail = yt.get("failures") or {}
    tt_done = set(tt.get("uploaded") or [])
    tt_fail = tt.get("failures") or {}
    held = set(read_json(ROOT / "data" / "upload_inflight.json"))
    rows: list[dict[str, Any]] = []
    for bucket in ("approved", "review", "pending"):
        base = OUTPUT / bucket
        if not base.exists():
            continue
        for meta_path in base.glob("*/*/meta.json"):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            cid = str(meta.get("clip_id") or meta_path.parent.name)
            pack = meta.get("packaging") or {}
            titles = pack.get("titles") or pack.get("title_options") or []
            title = ""
            if isinstance(titles, list) and titles:
                title = str(titles[0] if not isinstance(titles[0], dict) else titles[0].get("title") or "")
            title = title or str(meta.get("hook_on_screen") or cid)
            if cid in yt_done:
                youtube = "Scheduled"
            elif f"youtube:{cid}" in held:
                youtube = "Held"
            elif cid in yt_fail:
                youtube = "Failed"
            else:
                youtube = "Waiting"
            if cid in tt_done:
                tiktok = "Uploaded"
            elif f"tiktok:{cid}" in held:
                tiktok = "Held"
            elif cid in tt_fail:
                tiktok = "Failed"
            else:
                tiktok = "Waiting"
            raw_when = meta.get("reviewed_at") or meta.get("queued_at") or meta_path.stat().st_mtime
            try:
                created = float(raw_when)
            except (TypeError, ValueError):
                try:
                    created = datetime.fromisoformat(str(raw_when).replace("Z", "+00:00")).timestamp()
                except ValueError:
                    created = meta_path.stat().st_mtime
            rows.append({
                "clip": cid,
                "title": title.replace("\n", " ")[:80],
                "channel": str(meta.get("channel_name") or meta.get("channel_id") or ""),
                "created": created,
                "seconds": int(float(meta.get("duration") or 0)),
                "youtube": youtube,
                "tiktok": tiktok,
                "where": bucket,
            })
    return rows


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_progress(**fields: Any) -> None:
    data = read_json(PROGRESS_PATH)
    data.update(fields)
    data["updated_at"] = time.time()
    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ── services / processes ─────────────────────────────────────────────────────


@dataclass(frozen=True)
class Service:
    key: str
    title: str
    subtitle: str
    pattern: str
    log: str
    startable: bool


SERVICES: list[Service] = [
    Service("factory", "24/7 Shorts factory", "Finds new uploads, clips them and auto-approves",
            r"auto_factory_24_7\.py", "factory24_stderr.log", True),
    Service("worker", "Clipping worker", "The video batch the factory is processing right now",
            r"overnight_batch\.py", "factory24_stderr.log", False),
    Service("hub", "Web hub & phone gallery", f"Browser dashboard on port {HUB_PORT}",
            r"hub_ui\.py", "hub_ui_stderr.log", True),
    Service("uploader", "Auto uploader", "Schedules approved Shorts on YouTube Studio",
            r"dual_upload_on_approve\.py|auto_upload_on_approve\.py", "dual_upload_stdout.log", True),
    Service("live", "Live recorder", "Records a livestream in chunks and clips it",
            r"run_live\.py", "live_stderr.log", False),
    Service("clip", "Single video clipper", "Clips one YouTube link you paste",
            r"clip_one_url\.py", "clip_url_stderr.log", False),
]
SERVICE_BY_KEY = {s.key: s for s in SERVICES}
_SERVICE_RX = {s.key: re.compile(s.pattern, re.I) for s in SERVICES}


def _procs_named(*prefixes: str) -> list[psutil.Process]:
    # Only the name is cheap to read for every process on Windows; details are read per match.
    return [p for p in psutil.process_iter(["name"]) if (p.info.get("name") or "").lower().startswith(prefixes)]


def scan_processes() -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {s.key: [] for s in SERVICES}
    for p in _procs_named("python"):
        try:
            cmd = " ".join(p.cmdline())
            info = {"pid": p.pid, "ppid": p.ppid(), "create_time": p.create_time()}
        except psutil.Error:
            continue
        for key, rx in _SERVICE_RX.items():
            if rx.search(cmd):
                found[key].append({**info, "cmd": cmd})
                break
    # The venv launcher re-spawns the real interpreter; keep only the top-level process.
    out: dict[str, list[dict[str, Any]]] = {}
    for key, procs in found.items():
        pids = {p["pid"] for p in procs}
        roots = [p for p in procs if p["ppid"] not in pids]
        out[key] = roots or procs
    return out


def kill_tree(pid: int) -> int:
    try:
        parent = psutil.Process(pid)
        procs = parent.children(recursive=True) + [parent]
    except psutil.Error:
        return 0
    n = 0
    for p in procs:
        try:
            p.kill()
            n += 1
        except psutil.Error:
            pass
    psutil.wait_procs(procs, timeout=6)
    return n


def kill_strays() -> int:
    """ffmpeg / yt-dlp left over from this project."""
    n = 0
    root_l = str(ROOT).lower()
    for p in _procs_named("ffmpeg", "yt-dlp"):
        try:
            cmd = " ".join(p.cmdline()).lower()
        except psutil.Error:
            continue
        if root_l in cmd:
            try:
                p.kill()
                n += 1
            except psutil.Error:
                pass
    return n


def python_exe() -> str:
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    return str(py) if py.exists() else "python"


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    for k in list(env):
        if k.startswith(("_MEI", "_PYI")) or k in {"TCL_LIBRARY", "TK_LIBRARY", "PYTHONHOME"}:
            env.pop(k, None)
    bundle = getattr(sys, "_MEIPASS", "")
    if bundle:
        env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep)
                                      if p and not p.startswith(bundle))
    if not shutil.which("ffmpeg", path=env.get("PATH")):
        ff = find_ffmpeg()
        if ff:
            env["PATH"] = str(Path(ff).parent) + os.pathsep + env.get("PATH", "")
    env.update(
        PYTHONPATH=str(ROOT / "src"),
        PYTHONUNBUFFERED="1",
        PYTHONIOENCODING="utf-8",
        SPEEDCLIP_FAST_REFRAME="1",
        SPEEDCLIP_FAST_LLM="1",
        SPEEDCLIP_NO_LLM="1",
        DRY_RUN="true",
    )
    env.update(extra or {})
    return env


def _rotate(path: Path) -> None:
    """Keep history across restarts, but cap each log at LOG_ROTATE_BYTES (one .1 backup)."""
    try:
        if path.stat().st_size > LOG_ROTATE_BYTES:
            os.replace(path, path.with_name(path.name + ".1"))
    except OSError:
        pass


def launch(args: list[str], stdout_log: str, stderr_log: str | None = None,
           env_extra: dict[str, str] | None = None) -> int:
    LOGS.mkdir(parents=True, exist_ok=True)
    for name in filter(None, (stdout_log, stderr_log)):
        _rotate(LOGS / name)
    out = open(LOGS / stdout_log, "ab")
    err: Any = open(LOGS / stderr_log, "ab") if stderr_log else subprocess.STDOUT
    try:
        proc = subprocess.Popen(
            [python_exe(), "-u", *args],
            cwd=str(ROOT),
            env=child_env(env_extra),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
            close_fds=True,
        )
    finally:
        out.close()
        if err is not subprocess.STDOUT:
            err.close()
    return proc.pid


def run_snippet(code: str, timeout: int = 900) -> str:
    proc = subprocess.run(
        [python_exe(), "-c", code],
        cwd=str(ROOT),
        env=child_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "failed").strip().splitlines()[-1])
    return (proc.stdout or "").strip()


def run_ps1(name: str, timeout: int = 60) -> None:
    script = ROOT / "scripts" / name
    if not script.exists():
        raise FileNotFoundError(script)
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script)],
        cwd=str(ROOT),
        capture_output=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


# ── stats ────────────────────────────────────────────────────────────────────


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def hub_alive() -> bool:
    # A port check: the hub's /api/status walks every clip and can take several seconds.
    try:
        with socket.create_connection(("127.0.0.1", HUB_PORT), timeout=1.5):
            return True
    except OSError:
        return False


def tail_text(path: Path, max_bytes: int = 4096) -> str:
    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            fh.seek(max(0, size - max_bytes))
            data = fh.read()
    except OSError:
        return ""
    text = data.decode("utf-8", errors="replace")
    if size > max_bytes and "\n" in text:
        text = text.split("\n", 1)[1]
    return text


def last_log_line(path: Path) -> str:
    for line in reversed(tail_text(path).splitlines()):
        line = line.strip()
        if line:
            parts = line.split(" | ", 3)
            return parts[-1] if len(parts) == 4 else line
    return ""


def collect_stats() -> dict[str, Any]:
    today = date.today()
    approved_by: dict[str, int] = {}
    approved_today = 0
    approved_ids: set[str] = set()
    newest: list[tuple[float, str, str]] = []
    base = OUTPUT / "approved"
    if base.exists():
        for ch in os.scandir(base):
            if not ch.is_dir():
                continue
            n = 0
            for d in os.scandir(ch.path):
                if not d.is_dir():
                    continue
                n += 1
                approved_ids.add(d.name)
                mt = d.stat().st_mtime
                if datetime.fromtimestamp(mt).date() == today:
                    approved_today += 1
                newest.append((mt, ch.name, d.path))
            approved_by[ch.name] = n
    newest.sort(reverse=True)
    recent = []
    for mt, ch, folder in newest[:12]:
        meta = read_json(Path(folder) / "meta.json")
        pack = meta.get("packaging") or {}
        titles = pack.get("title_options") or []
        idx = int(pack.get("selected_title_index") or 0)
        title = titles[idx] if 0 <= idx < len(titles) else (meta.get("hook_on_screen") or Path(folder).name)
        recent.append({
            "time": datetime.fromtimestamp(mt).strftime("%b %d %H:%M"),
            "channel": meta.get("channel_name") or ch,
            "title": str(title),
            "score": meta.get("viral_score"),
            "clip": meta.get("clip_path") or "",
            "folder": folder,
        })

    review_pending = 0
    rbase = OUTPUT / "review"
    if rbase.exists():
        for ch in os.scandir(rbase):
            if ch.is_dir():
                review_pending += sum(1 for d in os.scandir(ch.path) if d.is_dir())

    yt = read_json(OUTPUT / "schedule_state.json")
    tt = read_json(OUTPUT / "tiktok_state.json")
    failures = tt.get("failures") or {}
    yt_failures = yt.get("failures") or {}
    yt_done = set(yt.get("scheduled") or [])
    tt_done = set(tt.get("uploaded") or [])
    deleted = set(tt.get("deleted") or [])
    on_disk = approved_ids - deleted
    try:
        up_mtime = DUAL_LOG.stat().st_mtime
    except OSError:
        up_mtime = 0.0
    return {
        "approved_by": approved_by,
        "approved_total": sum(approved_by.values()),
        "approved_today": approved_today,
        "recent": recent,
        "review_pending": review_pending,
        "yt_scheduled": len(yt_done),
        "tt_uploaded": len(tt_done),
        "tt_failures": failures if isinstance(failures, dict) else {},
        "yt_failures": yt_failures if isinstance(yt_failures, dict) else {},
        "deleted": len(deleted),
        "need_yt": len(on_disk - yt_done),
        "need_tt": 0,  # TikTok uploading disabled
        "left": len(on_disk - yt_done),
        "yt_last": yt.get("last") or {},
        "today": upload_counts_today(),
        "uploader_line": uploader_status(DUAL_LOG),
        "uploader_mtime": up_mtime,
        "held": read_json(INFLIGHT_PATH),
        "progress": read_json(PROGRESS_PATH),
        "factory_line": last_log_line(LOGS / "factory24_stderr.log"),
        "disk_free": shutil.disk_usage(ROOT).free,
    }


_UPLOADER_EVENTS = (
    (re.compile(r" YT UPLOAD \S+ \| (.+?) \| (.+)$"), "Uploading to YouTube: {0}  →  {1}"),
    (re.compile(r" YT OK (.+?) @ (.+)$"), "Scheduled on YouTube ✔  {0}  @ {1}"),
    (re.compile(r" TIKTOK \S+ \| (.+)$"), "Posting to TikTok: {0}"),
    (re.compile(r" TT OK (\S+)"), "Posted to TikTok ✔  {0}"),
    (re.compile(r" DELETED .*[\\/](\S+?)[\\/][^\\/]+$"), "Done on both platforms — deleted local file for {0}"),
    (re.compile(r" FAIL (\S+?): (.+?)(?: \(retry in .*)?$"), "Will retry {0}: {1}"),
    (re.compile(r" HOLD (\S+) on (\w+)"), "Held {0} on {1} — check it on the Uploads page"),
    (re.compile(r"watcher started"), "Uploader started — looking for Shorts to upload"),
)


def uploader_status(path: Path) -> str:
    """Latest meaningful uploader event in plain words (skips button-retry noise)."""
    for line in reversed(tail_text(path, 60_000).splitlines()):
        for rx, fmt in _UPLOADER_EVENTS:
            m = rx.search(line)
            if m:
                stamp = line[11:16] if line[:4].isdigit() else ""
                groups = [friendly_error(g) if fmt.startswith("Will retry") and i == 1 else g
                          for i, g in enumerate(m.groups())]
                return (f"{stamp}  " if stamp else "") + fmt.format(*groups)
    return last_log_line(path)


_today_cache: dict[str, Any] = {}


def upload_counts_today() -> dict[str, int]:
    stamp = date.today().isoformat()
    try:
        st = DUAL_LOG.stat()
        sig = (stamp, st.st_size, st.st_mtime)
    except OSError:
        sig = (stamp, -1, 0)
    if _today_cache.get("sig") == sig:
        return _today_cache["counts"]
    counts = {"yt": 0, "tt": 0, "deleted": 0, "failed": 0}
    _today_cache.update(sig=sig, counts=counts)
    for line in tail_text(DUAL_LOG, 3_000_000).splitlines():
        if not line.startswith(stamp):
            continue
        if " YT OK " in line:
            counts["yt"] += 1
        elif " TT OK " in line:
            counts["tt"] += 1
        elif " DELETED " in line:
            counts["deleted"] += 1
        elif " FAIL " in line:
            counts["failed"] += 1
    return counts


# ── health check & install ───────────────────────────────────────────────────

REQUIRED_MODULES = {
    "PyYAML": "yaml", "requests": "requests", "python-dotenv": "dotenv", "yt-dlp": "yt_dlp",
    "numpy": "numpy", "faster-whisper": "faster_whisper", "librosa": "librosa", "soundfile": "soundfile",
    "scenedetect": "scenedetect", "opencv-python": "cv2", "mediapipe": "mediapipe",
    "google-api-python-client": "googleapiclient", "project code (src/speedclip)": "speedclip",
}


def venv_python() -> Path:
    return ROOT / ".venv" / "Scripts" / "python.exe"


def find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    tools = ROOT / "tools"
    if tools.exists():
        for path in tools.rglob("ffmpeg.exe"):
            return str(path)
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget.exists():
        for path in winget.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"):
            return str(path)
    return None


def chrome_path() -> str | None:
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.environ.get("LOCALAPPDATA", "")):
        path = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
        if path.exists():
            return str(path)
    return None


def _quiet_run(args: list[str], timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(ROOT), env=child_env(), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, creationflags=CREATE_NO_WINDOW)


def _reachable(host: str) -> bool:
    try:
        with socket.create_connection((host, 443), timeout=4):
            return True
    except OSError:
        return False


def run_health_checks(snapshot: dict[str, Any]) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    add = lambda name, level, detail: out.append((name, level, detail))  # noqa: E731

    add("Project folder", "ok" if (ROOT / "config.yaml").exists() else "fail", str(ROOT))

    py = venv_python()
    if py.exists():
        ver = _quiet_run([str(py), "--version"]).stdout.strip()
        add("Python environment", "ok", f"{ver} in .venv")
        try:
            missing = missing_packages(py)
        except Exception as exc:  # noqa: BLE001
            missing = [f"(probe failed: {exc})"]
        add("Python packages", "fail" if missing else "ok",
            "Missing: " + ", ".join(missing) + " — click Install / repair" if missing
            else f"All {len(REQUIRED_MODULES)} required packages installed")
    else:
        add("Python environment", "fail", "No .venv yet — click Install / repair requirements")
        add("Python packages", "fail", "Needs the Python environment first")

    ff = find_ffmpeg()
    if ff:
        try:
            first = _quiet_run([ff, "-version"], timeout=20).stdout.splitlines()[0]
        except Exception:  # noqa: BLE001
            first = ff
        add("ffmpeg (video cutting)", "ok", first[:90])
    else:
        add("ffmpeg (video cutting)", "fail", "Not found — Install / repair installs it with winget")

    chrome = chrome_path()
    add("Google Chrome", "ok" if chrome else "fail", chrome or "Install Google Chrome")
    prof = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data" / CHROME_PROFILE_DIR
    if prof.exists():
        email = ""
        try:
            prefs = json.loads((prof / "Preferences").read_text(encoding="utf-8", errors="replace"))
            email = ((prefs.get("account_info") or [{}])[0] or {}).get("email", "")
        except Exception:  # noqa: BLE001
            pass
        add("Chrome upload profile", "ok" if email else "warn",
            f"{CHROME_PROFILE_DIR} signed in as {email}" if email else
            f"{CHROME_PROFILE_DIR} found but no Google account signed in")
    else:
        add("Chrome upload profile", "fail", f"Chrome profile '{CHROME_PROFILE_DIR}' not found")

    add("YouTube reachable", "ok" if _reachable("www.youtube.com") else "fail", "www.youtube.com")

    try:
        cfg = load_config()
        chans = [c.get("name") or c.get("id") for c in cfg.get("channels") or [] if c.get("enabled")]
        add("config.yaml", "ok" if chans else "warn",
            f"{len(chans)} enabled channel(s): {', '.join(map(str, chans[:6]))} · YouTube only")
    except Exception as exc:  # noqa: BLE001
        add("config.yaml", "fail", f"Can't read it: {exc}")

    bad = [n for n in ("schedule_state.json",)
           if (OUTPUT / n).exists() and not read_json(OUTPUT / n)]
    add("Upload history files", "fail" if bad else "ok",
        f"Unreadable: {', '.join(bad)}" if bad else "schedule_state.json OK")

    free = shutil.disk_usage(ROOT).free
    add("Free disk space", "ok" if free > 20e9 else "warn" if free > 5e9 else "fail", fmt_bytes(free))

    procs = snapshot.get("procs") or {}
    add("Web hub", "ok" if hub_alive() else "warn",
        f"Responding on port {HUB_PORT}" if hub_alive() else "Not running — phone gallery offline")

    now = time.time()
    for key, log, quiet in (("uploader", DUAL_LOG, STALL_SECONDS), ("factory", LOGS / "factory24_stderr.log", 45 * 60)):
        title = SERVICE_BY_KEY[key].title
        if not procs.get(key):
            add(title, "warn", "Not running")
            continue
        try:
            idle = now - log.stat().st_mtime
        except OSError:
            idle = 0
        add(title, "warn" if idle > quiet else "ok",
            f"Running, but no log activity for {fmt_duration(idle)} — try Restart" if idle > quiet
            else f"Running · last activity {fmt_duration(idle)} ago")

    held = read_json(INFLIGHT_PATH)
    add("Held uploads", "warn" if held else "ok",
        f"{len(held)} interrupted upload(s) need a decision on the Uploads page" if held else "None")

    last = (read_json(OUTPUT / "schedule_state.json").get("last") or {}).get("when")
    add("YouTube schedule", "ok", f"Latest scheduled slot: {last}" if last else "Nothing scheduled yet")
    add("Start with Windows", "ok" if STARTUP_CMD.exists() else "warn",
        "On" if STARTUP_CMD.exists() else "Off — turn on in Settings to run 24/7 after a reboot")
    return out


def _system_python() -> list[str] | None:
    if shutil.which("py"):
        return ["py", "-3"]
    for name in ("python", "python3"):
        path = shutil.which(name)
        if path and "WindowsApps" not in path:
            return [path]
    return None


def _stream(args: list[str], say: Callable[[str], None]) -> int:
    proc = subprocess.Popen(args, cwd=str(ROOT), env=child_env(), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                            creationflags=CREATE_NO_WINDOW)
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line and not line.startswith("  "):
            say(line[:220])
    return proc.wait()


def missing_packages(py: Path) -> list[str]:
    probe = ("import importlib.util, json; mods = " + json.dumps(REQUIRED_MODULES) +
             "; print(json.dumps([k for k, m in mods.items() if importlib.util.find_spec(m) is None]))")
    return json.loads(_quiet_run([str(py), "-c", probe]).stdout.strip() or "[]")


def install_everything(say: Callable[[str], None]) -> bool:
    py = venv_python()
    fresh = not py.exists()
    if fresh:
        base = _system_python()
        if not base:
            say("No Python found. Install Python 3.12 from python.org (tick 'Add python.exe to PATH'), then retry.")
            return False
        say("Creating the Python environment (.venv)…")
        if _stream([*base, "-m", "venv", str(ROOT / ".venv")], say) != 0 or not py.exists():
            say("Could not create .venv")
            return False
        say("Updating pip…")
        _stream([str(py), "-m", "pip", "install", "--disable-pip-version-check", "--upgrade", "pip"], say)
        say("Installing requirements.txt (several minutes on first run)…")
        if _stream([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-r",
                    str(ROOT / "requirements.txt")], say) != 0:
            say("pip reported an error — see the lines above.")
            return False
    else:
        # Only add what's missing: a blanket `pip install -r` would downgrade working packages
        # (e.g. opencv 5.x vs the <5 pin) and break the ones that depend on them.
        missing = [m for m in missing_packages(py) if not m.startswith("project code")]
        if missing:
            say("Installing missing packages: " + ", ".join(missing))
            if _stream([str(py), "-m", "pip", "install", "--disable-pip-version-check", *missing], say) != 0:
                say("pip reported an error — see the lines above.")
                return False
        else:
            say("All Python packages are already installed — nothing changed.")
    ok = True
    if not find_ffmpeg():
        if shutil.which("winget"):
            say("Installing ffmpeg with winget…")
            _stream(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-source-agreements",
                     "--accept-package-agreements"], say)
        ok = bool(find_ffmpeg())
        say("ffmpeg installed ✔" if ok else "ffmpeg still missing — install it from https://www.gyan.dev/ffmpeg/builds/")
    say("All requirements installed ✔" if ok else "Finished with problems.")
    return ok


def raw_size() -> int:
    total = 0
    base = ROOT / "data" / "channels"
    if not base.exists():
        return 0
    for dirpath, _dirs, files in os.walk(base):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
            except OSError:
                pass
    return total


def fmt_bytes(n: float | None) -> str:
    if n is None:
        return "—"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return "—"


_FRIENDLY = (
    ("OutOfMemoryException", "Windows ran low on memory while reading the Chrome page — will retry"),
    ("Chrome not found", "Chrome with YouTube Studio wasn't open — reopen it from the Uploads page"),
    ("Open dialog did not appear", "The file picker didn't open in time — will retry"),
    ("Title did not stick", "YouTube didn't keep the typed title — will retry"),
    ("scroll the control into view", "A Studio button was off-screen — will retry"),
)


def friendly_error(text: str) -> str:
    for needle, nice in _FRIENDLY:
        if needle.lower() in text.lower():
            return f"{nice}  ({text[:120]})"
    return text[:300]


def fmt_duration(seconds: float) -> str:
    s = int(max(0, seconds))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def open_path(path: Path) -> None:
    if not path.exists() and not path.suffix:
        path.mkdir(parents=True, exist_ok=True)
    os.startfile(str(path))  # noqa: S606


# ── look & feel ──────────────────────────────────────────────────────────────

FONT = "Segoe UI"
MONO = "Cascadia Mono" if sys.platform == "win32" else "Courier"
C = {
    "bg": "#eef0f6",
    "card": "#ffffff",
    "border": "#e5e7eb",
    "text": "#111827",
    "muted": "#6b7280",
    "side": "#111827",
    "side_text": "#d1d5db",
    "side_hover": "#1f2937",
    "accent": "#4f46e5",
    "accent_hover": "#1d4ed8",
    "green": "#16a34a",
    "green_hover": "#15803d",
    "red": "#dc2626",
    "red_hover": "#b91c1c",
    "amber": "#d97706",
    "grey": "#94a3b8",
    "button": "#e8edf5",
    "button_hover": "#dae1ec",
    "disabled": "#cbd5e1",
    "log_bg": "#0b1220",
    "log_fg": "#d1d5db",
    "yt": "#dc2626",
    "tt": "#0891b2",
}
STALL_SECONDS = 20 * 60
RESTART_BACKOFF = 120


class Btn(tk.Label):
    """Flat button built on a Label so it looks the same on every Windows theme."""

    KINDS = {
        "primary": (C["accent"], "#ffffff", C["accent_hover"]),
        "success": (C["green"], "#ffffff", C["green_hover"]),
        "danger": (C["red"], "#ffffff", C["red_hover"]),
        "default": (C["button"], C["text"], C["button_hover"]),
    }

    def __init__(self, parent: tk.Misc, text: str, command: Callable[[], None] | None,
                 kind: str = "default", small: bool = False) -> None:
        super().__init__(parent, text=text, cursor="hand2",
                         padx=10 if small else 14, pady=4 if small else 7,
                         font=(FONT, 9 if small else 10, "bold"))
        self._cmd = command
        self._enabled = True
        self.set_kind(kind)
        self.bind("<Enter>", lambda _e: self._enabled and self.config(bg=self._hover))
        self.bind("<Leave>", lambda _e: self.config(bg=self._bg if self._enabled else C["disabled"]))
        self.bind("<Button-1>", self._click)

    def set_kind(self, kind: str, text: str | None = None) -> None:
        self._bg, fg, self._hover = self.KINDS[kind]
        self.config(bg=self._bg if self._enabled else C["disabled"], fg=fg)
        if text is not None:
            self.config(text=text)

    def set_command(self, command: Callable[[], None]) -> None:
        self._cmd = command

    def set_enabled(self, on: bool) -> None:
        self._enabled = on
        self.config(bg=self._bg if on else C["disabled"], cursor="hand2" if on else "arrow")

    def _click(self, _e: Any) -> None:
        if self._enabled and self._cmd:
            self._cmd()


def draw_logo(cv: tk.Canvas, size: int) -> None:
    """Two-tone split peak on a rounded tile — same mark as app.ico."""
    s = size / 64
    r = 14 * s
    tile = "#1e3a8a"
    for x0, y0, x1, y1 in ((0, r, size, size - r), (r, 0, size - r, size)):
        cv.create_rectangle(x0, y0, x1, y1, fill=tile, outline="")
    for cx, cy in ((r, r), (size - r, r), (r, size - r), (size - r, size - r)):
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=tile, outline="")
    cv.create_polygon(8 * s, 50 * s, 26 * s, 18 * s, 32 * s, 28 * s, 32 * s, 50 * s, fill="#38bdf8", outline="")
    cv.create_polygon(32 * s, 28 * s, 40 * s, 12 * s, 58 * s, 50 * s, 32 * s, 50 * s, fill="#f8fafc", outline="")


class Dot(tk.Canvas):
    def __init__(self, parent: tk.Misc, bg: str, size: int = 12) -> None:
        super().__init__(parent, width=size, height=size, bg=bg, highlightthickness=0)
        self._oval = self.create_oval(1, 1, size - 1, size - 1, fill=C["grey"], outline="")

    def set(self, color: str) -> None:
        self.itemconfigure(self._oval, fill=color)


def card(parent: tk.Misc, title: str | None = None, subtitle: str | None = None,
         pad: int = 18) -> tuple[tk.Frame, tk.Frame]:
    outer = tk.Frame(parent, bg=C["border"])
    inner = tk.Frame(outer, bg=C["card"], padx=pad, pady=pad - 4)
    inner.pack(fill="both", expand=True, padx=1, pady=1)
    if title:
        tk.Label(inner, text=title, bg=C["card"], fg=C["text"], font=(FONT, 13, "bold")).pack(anchor="w")
    if subtitle:
        tk.Label(inner, text=subtitle, bg=C["card"], fg=C["muted"], font=(FONT, 9),
                 justify="left", wraplength=900).pack(anchor="w", pady=(2, 10))
    body = tk.Frame(inner, bg=C["card"])
    body.pack(fill="both", expand=True)
    return outer, body


def label(parent: tk.Misc, text: str = "", muted: bool = False, size: int = 10, bold: bool = False,
          bg: str | None = None, **kw: Any) -> tk.Label:
    return tk.Label(parent, text=text, bg=bg or C["card"], fg=C["muted"] if muted else C["text"],
                    font=(FONT, size, "bold" if bold else "normal"), **kw)


def field_row(parent: tk.Misc, row: int, text: str, widget: tk.Widget, hint: str = "") -> None:
    label(parent, text).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=6)
    widget.grid(row=row, column=1, sticky="w", pady=6)
    if hint:
        # Same grid cell as the widget, pushed past it, so the hint sits right beside the field.
        parent.update_idletasks()
        label(parent, hint, muted=True, size=9).grid(row=row, column=1, sticky="w",
                                                     padx=(widget.winfo_reqwidth() + 12, 0))


class ScrollPage(tk.Frame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=C["bg"])
        self.canvas = tk.Canvas(self, bg=C["bg"], highlightthickness=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.body = tk.Frame(self.canvas, bg=C["bg"], padx=26, pady=20)
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.body.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))

    def wheel(self, delta: int) -> None:
        if self.body.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-delta / 120), "units")


# ── the app ──────────────────────────────────────────────────────────────────

LOG_CHOICES: list[tuple[str, str]] = [
    ("24/7 factory", "factory24_stderr.log"),
    ("Main pipeline (latest day)", "__latest_main__"),
    ("Uploader — YouTube", "dual_upload_stdout.log"),
    ("Uploader — YouTube (legacy)", "auto_upload_stdout.log"),
    ("Web hub", "hub_ui_stderr.log"),
    ("Live recorder", "live_stderr.log"),
    ("Single video clip", "clip_url_stderr.log"),
    ("One-off batch", "batch_stderr.log"),
    ("Control panel", "control_panel.log"),
]


def resolve_log(name: str) -> Path:
    if name == "__latest_main__":
        files = sorted(LOGS.glob("speedclip_2*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
        return files[0] if files else LOGS / "speedclip.log"
    return LOGS / name


class App(tk.Tk):
    NAV = [
        ("dashboard", "Dashboard"),
        ("services", "Services"),
        ("create", "Create Shorts"),
        ("channels", "Channels"),
        ("uploads", "Uploads"),
        ("library", "Library"),
        ("health", "Health check"),
        ("logs", "Logs"),
        ("settings", "Settings"),
    ]

    def __init__(self, autostart: bool = False) -> None:
        super().__init__()
        self.title(f"{APP_NAME}")
        self.geometry("1280x820")
        self.minsize(1080, 680)
        self.configure(bg=C["bg"])
        self._set_icon()

        self.settings = load_settings()
        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.ui_calls: queue.Queue[Callable[[], None]] = queue.Queue()
        self._snap_lock = threading.Lock()
        self.snapshot: dict[str, Any] = {"procs": {s.key: [] for s in SERVICES}, "stats": {}, "hub_ok": False,
                                         "raw_size": None, "ip": lan_ip()}
        self._snap_version = 0
        self._rendered_version = -1
        self._recent_start: dict[str, float] = {}
        self._wanted: set[str] = set()
        self._wanted_seeded = False
        self._last_auto: dict[str, float] = {}
        self._wake = threading.Event()
        self._closing = False

        self._style()
        self._build()
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        threading.Thread(target=self._poll_loop, daemon=True).start()
        self.after(300, self._tick)
        self.log_event(f"{APP_NAME} {APP_VERSION} started — project folder {ROOT}")
        if OLD_STARTUP_CMD.exists():
            try:
                self._set_startup(True)
            except OSError:
                pass
        if autostart:
            self.after(1500, self._autostart)

    # ── setup ────────────────────────────────────────────────────────────────

    def _set_icon(self) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        for ico in (base / "app.ico", Path(__file__).resolve().parent / "app.ico"):
            if ico.exists():
                try:
                    self.iconbitmap(default=str(ico))
                except tk.TclError:
                    pass
                return

    def _style(self) -> None:
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", font=(FONT, 10), background=C["card"])
        st.configure("TEntry", padding=6, fieldbackground="#ffffff", bordercolor=C["border"],
                     lightcolor=C["border"], darkcolor=C["border"])
        st.configure("TCombobox", padding=5, fieldbackground="#ffffff", bordercolor=C["border"],
                     lightcolor=C["border"], darkcolor=C["border"], arrowsize=14)
        st.map("TCombobox", fieldbackground=[("readonly", "#ffffff")], background=[("readonly", "#ffffff")],
               selectbackground=[("readonly", "#ffffff")], selectforeground=[("readonly", C["text"])])
        st.configure("TSpinbox", padding=5, fieldbackground="#ffffff", bordercolor=C["border"],
                     lightcolor=C["border"], darkcolor=C["border"], arrowsize=12)
        st.configure("TCheckbutton", background=C["card"], foreground=C["text"])
        st.map("TCheckbutton", background=[("active", C["card"])])
        st.configure("TRadiobutton", background=C["card"], foreground=C["text"])
        st.map("TRadiobutton", background=[("active", C["card"])])
        st.configure("Treeview", rowheight=28, fieldbackground="#ffffff", background="#ffffff",
                     bordercolor=C["border"], lightcolor=C["border"], darkcolor=C["border"])
        st.configure("Treeview.Heading", font=(FONT, 9, "bold"), background="#f1f5f9",
                     foreground=C["muted"], relief="flat", padding=6)
        st.map("Treeview", background=[("selected", "#dbeafe")], foreground=[("selected", C["text"])])
        st.configure("Horizontal.TProgressbar", troughcolor="#e2e8f0", background=C["accent"],
                     bordercolor="#e2e8f0", lightcolor=C["accent"], darkcolor=C["accent"], thickness=10)
        for name, color in (("YT", C["yt"]), ("TT", C["tt"])):
            st.configure(f"{name}.Horizontal.TProgressbar", troughcolor="#e2e8f0", background=color,
                         bordercolor="#e2e8f0", lightcolor=color, darkcolor=color, thickness=12)
        st.configure("Vertical.TScrollbar", background="#e2e8f0", troughcolor=C["bg"], bordercolor=C["bg"],
                     arrowcolor=C["muted"])

    def _build(self) -> None:
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        side = tk.Frame(self, bg=C["side"], width=220)
        side.grid(row=0, column=0, sticky="ns")
        side.grid_propagate(False)
        brand = tk.Frame(side, bg=C["side"])
        brand.pack(anchor="w", padx=20, pady=(22, 22))
        logo = tk.Canvas(brand, width=38, height=38, bg=C["side"], highlightthickness=0)
        logo.pack(side="left", padx=(0, 10))
        draw_logo(logo, 38)
        names = tk.Frame(brand, bg=C["side"])
        names.pack(side="left")
        tk.Label(names, text="SplitPeak", bg=C["side"], fg="#ffffff",
                 font=(FONT, 15, "bold")).pack(anchor="w")
        tk.Label(names, text="AUTOPILOT", bg=C["side"], fg="#38bdf8",
                 font=(FONT, 8, "bold")).pack(anchor="w")
        self.nav_items: dict[str, tk.Label] = {}
        for key, text in self.NAV:
            item = tk.Label(side, text=f"   {text}", anchor="w", bg=C["side"], fg=C["side_text"],
                            font=(FONT, 10), padx=12, pady=10, cursor="hand2")
            item.pack(fill="x", padx=12, pady=1)
            item.bind("<Button-1>", lambda _e, k=key: self.show(k))
            item.bind("<Enter>", lambda _e, w=item, k=key: k != self.current and w.config(bg=C["side_hover"]))
            item.bind("<Leave>", lambda _e, w=item, k=key: k != self.current and w.config(bg=C["side"]))
            self.nav_items[key] = item
        foot = tk.Frame(side, bg=C["side"])
        foot.pack(side="bottom", fill="x", padx=22, pady=18)
        self.side_ip = tk.Label(foot, text="", bg=C["side"], fg=C["grey"], font=(FONT, 8), justify="left")
        self.side_ip.pack(anchor="w")
        tk.Label(foot, text=f"{APP_NAME} v{APP_VERSION}", bg=C["side"], fg="#475569",
                 font=(FONT, 8)).pack(anchor="w", pady=(4, 0))

        main = tk.Frame(self, bg=C["bg"])
        main.grid(row=0, column=1, sticky="nsew")
        main.rowconfigure(1, weight=1)
        main.columnconfigure(0, weight=1)

        header = tk.Frame(main, bg=C["card"], height=64)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)
        header.columnconfigure(1, weight=1)
        self.page_title = tk.Label(header, text="", bg=C["card"], fg=C["text"], font=(FONT, 16, "bold"))
        self.page_title.grid(row=0, column=0, sticky="w", padx=26, pady=14)
        pill = tk.Frame(header, bg=C["card"])
        pill.grid(row=0, column=1, sticky="w")
        self.head_dot = Dot(pill, C["card"])
        self.head_dot.pack(side="left", padx=(0, 6))
        self.head_status = label(pill, "Checking…", muted=True)
        self.head_status.pack(side="left")
        hb = tk.Frame(header, bg=C["card"])
        hb.grid(row=0, column=2, sticky="e", padx=20)
        Btn(hb, "Start everything", self.start_everything, "success").pack(side="left", padx=4)
        Btn(hb, "Stop everything", self.stop_everything, "danger").pack(side="left", padx=4)
        tk.Frame(main, bg=C["border"], height=1).grid(row=0, column=0, sticky="sew")

        holder = tk.Frame(main, bg=C["bg"])
        holder.grid(row=1, column=0, sticky="nsew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)

        self.pages: dict[str, tk.Frame] = {}
        for key, builder in (
            ("dashboard", self._page_dashboard),
            ("services", self._page_services),
            ("create", self._page_create),
            ("channels", self._page_channels),
            ("uploads", self._page_uploads),
            ("library", self._page_library),
            ("health", self._page_health),
            ("logs", self._page_logs),
            ("settings", self._page_settings),
        ):
            page = builder(holder)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
        self.current = ""
        self.show("dashboard")

    def show(self, key: str) -> None:
        if self.current:
            self.nav_items[self.current].config(bg=C["side"], fg=C["side_text"], font=(FONT, 10))
        self.current = key
        self.nav_items[key].config(bg=C["accent"], fg="#ffffff", font=(FONT, 10, "bold"))
        self.page_title.config(text=dict(self.NAV)[key])
        self.pages[key].tkraise()
        if key == "logs":
            self._log_sig = None
            self._refresh_log()
        if key == "channels":
            self._reload_channels()
        if key == "library":
            self._load_library()

    def _on_wheel(self, e: Any) -> None:
        w = e.widget
        if isinstance(w, str) or isinstance(w, (tk.Text, ttk.Treeview, tk.Listbox)):
            return
        page = self.pages.get(self.current)
        if isinstance(page, ScrollPage):
            page.wheel(e.delta)

    # ── pages ────────────────────────────────────────────────────────────────

    def _page_dashboard(self, holder: tk.Misc) -> tk.Frame:
        page = ScrollPage(holder)
        b = page.body
        b.columnconfigure(0, weight=3)
        b.columnconfigure(1, weight=2)

        tiles = tk.Frame(b, bg=C["bg"])
        tiles.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.tiles: dict[str, tk.Label] = {}
        specs = [
            ("approved_total", "Shorts approved"),
            ("approved_today", "Made today"),
            ("yt_scheduled", "YouTube scheduled"),
            ("left", "Still to upload"),
            ("review_pending", "Waiting for review"),
            ("disk_free", "Free disk space"),
        ]
        for i, (key, text) in enumerate(specs):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            outer, body = card(tiles, pad=16)
            outer.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            val = label(body, "—", size=18, bold=True)
            val.pack(anchor="w")
            label(body, text, muted=True, size=9).pack(anchor="w")
            self.tiles[key] = val

        self._build_upload_card(b)

        outer, now = card(b, "Now working on", "Live view of what the factory is doing.")
        outer.grid(row=2, column=0, sticky="nsew", pady=(14, 0), padx=(0, 7))
        top = tk.Frame(now, bg=C["card"])
        top.pack(fill="x")
        self.now_dot = Dot(top, C["card"], 14)
        self.now_dot.pack(side="left", padx=(0, 8))
        self.now_stage = label(top, "—", size=12, bold=True)
        self.now_stage.pack(side="left")
        self.now_ago = label(top, "", muted=True, size=9)
        self.now_ago.pack(side="right")
        self.now_title = label(now, "", size=10, anchor="w", justify="left", wraplength=620)
        self.now_title.pack(fill="x", pady=(10, 2))
        self.now_msg = label(now, "", muted=True, size=9, anchor="w", justify="left", wraplength=620)
        self.now_msg.pack(fill="x")
        self.now_bar = ttk.Progressbar(now, mode="determinate", maximum=100)
        self.now_bar.pack(fill="x", pady=(12, 4))
        self.now_count = label(now, "", muted=True, size=9, anchor="w")
        self.now_count.pack(fill="x")
        label(now, "Latest factory log line", muted=True, size=8).pack(anchor="w", pady=(12, 0))
        self.now_line = tk.Label(now, text="", bg="#f8fafc", fg=C["text"], font=(MONO, 9), anchor="w",
                                 justify="left", wraplength=620, padx=10, pady=8)
        self.now_line.pack(fill="x", pady=(2, 0))

        def rewrap(e: Any) -> None:
            for w in (self.now_title, self.now_msg):
                w.config(wraplength=max(200, e.width - 8))
            self.now_line.config(wraplength=max(200, e.width - 28))

        now.bind("<Configure>", rewrap)

        outer, svc = card(b, "Services", "Start or stop each background job.")
        outer.grid(row=2, column=1, sticky="nsew", pady=(14, 0), padx=(7, 0))
        self.dash_rows: dict[str, tuple[Dot, tk.Label, Btn]] = {}
        for s in SERVICES:
            row = tk.Frame(svc, bg=C["card"])
            row.pack(fill="x", pady=4)
            dot = Dot(row, C["card"])
            dot.pack(side="left", padx=(0, 10))
            txt = tk.Frame(row, bg=C["card"])
            txt.pack(side="left", fill="x", expand=True)
            label(txt, s.title, bold=True, size=10).pack(anchor="w")
            state = label(txt, "Stopped", muted=True, size=9)
            state.pack(anchor="w")
            btn = Btn(row, "Start", None, "default", small=True)
            btn.pack(side="right")
            self.dash_rows[s.key] = (dot, state, btn)

        outer, recent = card(b, "Latest Shorts", "Newest approved clips. Double-click to play.")
        outer.grid(row=3, column=0, sticky="nsew", pady=(14, 0), padx=(0, 7))
        self.recent_tree = self._tree(recent, [("time", "Made", 110), ("channel", "Channel", 110),
                                               ("title", "Title", 360), ("score", "Score", 60)], height=9)
        self.recent_tree.bind("<Double-1>", self._play_recent)
        self._recent_rows: dict[str, dict[str, Any]] = {}

        outer, side = card(b, "Quick links")
        outer.grid(row=3, column=1, sticky="nsew", pady=(14, 0), padx=(7, 0))
        self.phone_label = label(side, "", size=10, bold=True, anchor="w", justify="left")
        self.phone_label.pack(anchor="w")
        label(side, "Open this on your phone (same Wi-Fi) to watch approved Shorts.", muted=True,
              size=9, wraplength=360, justify="left").pack(anchor="w", pady=(0, 10))
        grid = tk.Frame(side, bg=C["card"])
        grid.pack(fill="x")
        links = [
            ("Open hub in browser", lambda: webbrowser.open(f"http://127.0.0.1:{HUB_PORT}/"), "primary"),
            ("Approved gallery", lambda: webbrowser.open(f"http://127.0.0.1:{HUB_PORT}/approved"), "default"),
            ("Copy phone link", self.copy_phone_link, "default"),
            ("Approved folder", lambda: open_path(OUTPUT / "approved"), "default"),
            ("Review page", lambda: webbrowser.open(f"http://127.0.0.1:{HUB_PORT}/review"), "default"),
            ("Project folder", lambda: open_path(ROOT), "default"),
        ]
        for i, (text, cmd, kind) in enumerate(links):
            Btn(grid, text, cmd, kind, small=True).grid(row=i // 2, column=i % 2, sticky="ew", padx=3, pady=3)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        outer, chs = card(b, "Shorts by channel")
        outer.grid(row=4, column=0, sticky="nsew", pady=(14, 0), padx=(0, 7))
        self.by_channel = tk.Frame(chs, bg=C["card"])
        self.by_channel.pack(fill="x")

        outer, act = card(b, "Activity", "What this app has done.")
        outer.grid(row=4, column=1, sticky="nsew", pady=(14, 0), padx=(7, 0))
        self.activity = tk.Text(act, height=9, bg="#f8fafc", fg=C["text"], relief="flat", font=(FONT, 9),
                                wrap="word", padx=10, pady=8, state="disabled")
        self.activity.pack(fill="both", expand=True)
        self.activity.tag_configure("error", foreground=C["red"])
        self.activity.tag_configure("ok", foreground=C["green"])
        self.activity.tag_configure("time", foreground=C["muted"])
        return page

    def _build_upload_card(self, b: tk.Frame) -> None:
        outer, body = card(b, "Upload pipeline",
                           "Approved Shorts → scheduled in YouTube Studio (1–4 PM PKT). TikTok is off.")
        outer.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        body.columnconfigure(0, weight=3, uniform="up")
        body.columnconfigure(1, weight=2, uniform="up")

        bars = tk.Frame(body, bg=C["card"])
        bars.grid(row=0, column=0, sticky="nsew", padx=(0, 24))
        bars.columnconfigure(1, weight=1)
        self.up_bars: dict[str, tuple[ttk.Progressbar, tk.Label]] = {}
        tk.Label(bars, text="YouTube", bg=C["card"], fg=C["yt"], font=(FONT, 10, "bold"),
                 width=9, anchor="w").grid(row=0, column=0, sticky="w")
        bar = ttk.Progressbar(bars, mode="determinate", maximum=100, style="YT.Horizontal.TProgressbar")
        bar.grid(row=0, column=1, sticky="ew")
        txt = label(bars, "—", muted=True, size=9, anchor="w")
        txt.grid(row=1, column=1, sticky="w", pady=(2, 8))
        self.up_bars["yt"] = (bar, txt)
        self.up_today = label(bars, "", size=10, anchor="w")
        self.up_today.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.up_slot = label(bars, "", muted=True, size=9, anchor="w", justify="left")
        self.up_slot.grid(row=3, column=0, columnspan=2, sticky="w", pady=(2, 0))

        def rewrap(e: Any) -> None:
            for wdg in (self.up_today, self.up_slot):
                wdg.config(wraplength=max(240, e.width - 4))
        bars.bind("<Configure>", rewrap)

        side = tk.Frame(body, bg=C["card"])
        side.grid(row=0, column=1, sticky="nsew")
        head = tk.Frame(side, bg=C["card"])
        head.pack(fill="x")
        self.upc_dot = Dot(head, C["card"], 14)
        self.upc_dot.pack(side="left", padx=(0, 8))
        self.upc_state = label(head, "Checking…", size=12, bold=True)
        self.upc_state.pack(side="left")
        self.upc_line = tk.Label(side, text="", bg="#f8fafc", fg=C["text"], font=(MONO, 9), anchor="w",
                                 justify="left", wraplength=420, padx=10, pady=8)
        self.upc_line.pack(fill="x", pady=(10, 10))
        side.bind("<Configure>", lambda e: self.upc_line.config(wraplength=max(200, e.width - 24)))
        btns = tk.Frame(side, bg=C["card"])
        btns.pack(fill="x")
        self.upc_toggle = Btn(btns, "Start uploader", lambda: self.start_service("uploader"), "success", small=True)
        self.upc_toggle.pack(side="left", padx=(0, 6))
        Btn(btns, "YouTube Studio", lambda: self.run_bg(lambda: run_ps1("open_youtube_studio.ps1"),
                                                        "Opened YouTube Studio"), "default", small=True).pack(
            side="left")

    def _render_upload_card(self, stats: dict[str, Any], snap: dict[str, Any]) -> None:
        done, need = stats["yt_scheduled"], stats["need_yt"]
        bar, txt = self.up_bars["yt"]
        denom = done + need
        bar["value"] = 100 * done / denom if denom else 0
        pct = f"{100 * done / denom:.1f}%" if denom else "—"
        txt.config(text=f"{done:,} scheduled · {need:,} to go · {pct}")
        t = stats.get("today") or {}
        self.up_today.config(text=f"Today: {t.get('yt', 0)} scheduled · {t.get('failed', 0)} retries")
        last = stats.get("yt_last") or {}
        self.up_slot.config(text=f"Latest YouTube slot: {last.get('when', '—')}  ·  {str(last.get('title', ''))[:90]}"
                            if last else f"{denom:,} Shorts tracked")

        procs = snap["procs"].get("uploader") or []
        idle = time.time() - float(stats.get("uploader_mtime") or 0)
        if not procs:
            text, color = ("Starting…", C["amber"]) if self._starting("uploader") else ("Uploader stopped", C["grey"])
            self.upc_toggle.set_kind("success", "Start uploader")
            self.upc_toggle.set_command(lambda: self.start_service("uploader"))
        else:
            if need == 0:
                text, color = "All caught up — waiting for new Shorts", C["green"]
            elif idle > STALL_SECONDS:
                text, color = f"Looks stuck — no activity for {fmt_duration(idle)}", C["red"]
            else:
                text, color = "Uploading to YouTube", C["green"]
            self.upc_toggle.set_kind("danger", "Stop uploader")
            self.upc_toggle.set_command(lambda: self.stop_service("uploader"))
        self.upc_dot.set(color)
        self.upc_state.config(text=text, fg=color if procs or text == "Starting…" else C["muted"])
        line = stats.get("uploader_line") or "No uploader activity yet"
        ago = f"   ({fmt_duration(idle)} ago)" if stats.get("uploader_mtime") else ""
        self.upc_line.config(text=line[:220] + ago)

    def _page_services(self, holder: tk.Misc) -> tk.Frame:
        page = ScrollPage(holder)
        b = page.body
        label(b, "Every background job the project runs. They keep running even if you close this window.",
              muted=True, bg=C["bg"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        b.columnconfigure(0, weight=1, uniform="svc")
        b.columnconfigure(1, weight=1, uniform="svc")
        self.svc_cards: dict[str, dict[str, Any]] = {}
        for i, s in enumerate(SERVICES):
            outer, body = card(b)
            outer.grid(row=1 + i // 2, column=i % 2, sticky="nsew", padx=(0 if i % 2 == 0 else 7, 0 if i % 2 else 7),
                       pady=7)
            head = tk.Frame(body, bg=C["card"])
            head.pack(fill="x")
            dot = Dot(head, C["card"], 14)
            dot.pack(side="left", padx=(0, 10))
            label(head, s.title, size=12, bold=True).pack(side="left")
            state = label(head, "Stopped", muted=True, size=10, bold=True)
            state.pack(side="right")
            label(body, s.subtitle, muted=True, size=9).pack(anchor="w", pady=(4, 8))
            detail = label(body, "", size=9, anchor="w", justify="left")
            detail.pack(fill="x")
            row = tk.Frame(body, bg=C["card"])
            row.pack(fill="x", pady=(12, 0))
            btns: dict[str, Btn] = {}
            if s.startable:
                btns["start"] = Btn(row, "Start", lambda k=s.key: self.start_service(k), "success", small=True)
                btns["start"].pack(side="left", padx=(0, 6))
            elif s.key in ("live", "clip"):
                btns["start"] = Btn(row, "Set up…", lambda: self.show("create"), "default", small=True)
                btns["start"].pack(side="left", padx=(0, 6))
            btns["stop"] = Btn(row, "Stop", lambda k=s.key: self.stop_service(k), "danger", small=True)
            btns["stop"].pack(side="left", padx=(0, 6))
            if s.startable:
                btns["restart"] = Btn(row, "Restart", lambda k=s.key: self.restart_service(k), "default", small=True)
                btns["restart"].pack(side="left", padx=(0, 6))
            Btn(row, "View log", lambda k=s.key: self.view_service_log(k), "default", small=True).pack(side="right")
            self.svc_cards[s.key] = {"dot": dot, "state": state, "detail": detail, "btns": btns}
        return page

    def _page_create(self, holder: tk.Misc) -> tk.Frame:
        page = ScrollPage(holder)
        b = page.body
        b.columnconfigure(0, weight=1)
        channels = self._channel_ids()

        outer, body = card(b, "Clip one YouTube video",
                           "Paste any YouTube video or livestream link. Shorts are cut from the loudest, most "
                           "exciting moments (no AI) and land in Approved when auto-approve is on.")
        outer.grid(row=0, column=0, sticky="ew")
        self.clip_url = tk.StringVar()
        self.clip_channel = tk.StringVar(value=channels[0] if channels else "ishowspeed")
        self.clip_keep = tk.StringVar(value="60")
        self.clip_score = tk.StringVar(value="22")
        self.clip_live = tk.BooleanVar(value=False)
        f = tk.Frame(body, bg=C["card"])
        f.pack(fill="x")
        field_row(f, 0, "Video link", ttk.Entry(f, textvariable=self.clip_url, width=70))
        self.clip_channel_box = ttk.Combobox(f, textvariable=self.clip_channel, values=channels, width=24,
                                             state="readonly")
        field_row(f, 1, "Credit to channel", self.clip_channel_box, "Used for the credit line and folder")
        field_row(f, 2, "Max Shorts", ttk.Spinbox(f, from_=1, to=200, textvariable=self.clip_keep, width=8))
        field_row(f, 3, "Minimum score", ttk.Spinbox(f, from_=0, to=100, textvariable=self.clip_score, width=8),
                  "Lower = more clips, higher = only the best moments")
        field_row(f, 4, "Livestream", ttk.Checkbutton(f, text="This link is a live stream (record in chunks)",
                                                      variable=self.clip_live))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(10, 0))
        Btn(row, "Start clipping", self.start_clip_url, "primary").pack(side="left")
        Btn(row, "Stop", lambda: self.stop_service("clip"), "default").pack(side="left", padx=8)

        outer, body = card(b, "Record a livestream",
                           "Watches the channel's live page, records in short chunks and clips each chunk as it "
                           "finishes. Raw recordings are deleted after the retention window.")
        outer.grid(row=1, column=0, sticky="ew", pady=14)
        self.live_channel = tk.StringVar(value=channels[0] if channels else "ishowspeed")
        self.live_minutes = tk.StringVar(value="30")
        self.live_goal = tk.StringVar(value="60")
        self.live_url = tk.StringVar()
        f = tk.Frame(body, bg=C["card"])
        f.pack(fill="x")
        self.live_channel_box = ttk.Combobox(f, textvariable=self.live_channel, values=channels, width=24,
                                             state="readonly")
        field_row(f, 0, "Channel", self.live_channel_box)
        field_row(f, 1, "Stop after (minutes)", ttk.Spinbox(f, from_=1, to=1440, textvariable=self.live_minutes,
                                                            width=8))
        field_row(f, 2, "Stop after (Shorts)", ttk.Spinbox(f, from_=1, to=500, textvariable=self.live_goal, width=8))
        field_row(f, 3, "Stream link (optional)", ttk.Entry(f, textvariable=self.live_url, width=44),
                  "Leave empty to use the channel's /live page")
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(10, 0))
        Btn(row, "Start recording", self.start_live, "primary").pack(side="left")
        Btn(row, "Stop", lambda: self.stop_service("live"), "default").pack(side="left", padx=8)

        outer, body = card(b, "Run one batch now",
                           "Clip the newest not-yet-clipped videos of one channel right away, separate from "
                           "the 24/7 loop.")
        outer.grid(row=2, column=0, sticky="ew")
        self.batch_channel = tk.StringVar(value=channels[0] if channels else "ishowspeed")
        self.batch_target = tk.StringVar(value="40")
        self.batch_videos = tk.StringVar(value="2")
        f = tk.Frame(body, bg=C["card"])
        f.pack(fill="x")
        self.batch_channel_box = ttk.Combobox(f, textvariable=self.batch_channel, values=channels, width=24,
                                              state="readonly")
        field_row(f, 0, "Channel", self.batch_channel_box)
        field_row(f, 1, "Target Shorts", ttk.Spinbox(f, from_=1, to=500, textvariable=self.batch_target, width=8))
        field_row(f, 2, "Max videos", ttk.Spinbox(f, from_=1, to=20, textvariable=self.batch_videos, width=8))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(10, 0))
        Btn(row, "Start batch", self.start_batch, "primary").pack(side="left")
        label(row, "Runs as the 'Clipping worker' service.", muted=True, size=9).pack(side="left", padx=12)

        outer, body = card(b, "Review queue", "Clips waiting for a decision (only used when auto-approve is off).")
        outer.grid(row=3, column=0, sticky="ew", pady=14)
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        self.review_count = label(row, "— waiting", size=12, bold=True)
        self.review_count.pack(side="left", padx=(0, 18))
        Btn(row, "Approve all", lambda: self.bulk_decide("approve"), "success", small=True).pack(side="left", padx=3)
        Btn(row, "Reject all", lambda: self.bulk_decide("reject"), "danger", small=True).pack(side="left", padx=3)
        Btn(row, "Open review page", lambda: webbrowser.open(f"http://127.0.0.1:{HUB_PORT}/review"),
            "default", small=True).pack(side="left", padx=3)
        Btn(row, "Review folder", lambda: open_path(OUTPUT / "review"), "default", small=True).pack(side="left",
                                                                                                    padx=3)
        return page

    def _page_channels(self, holder: tk.Misc) -> tk.Frame:
        page = ScrollPage(holder)
        b = page.body
        b.columnconfigure(0, weight=1)
        outer, body = card(b, "Creators", "The 24/7 factory clips every enabled channel. Changes are saved to "
                                          "config.yaml and picked up on the factory's next cycle.")
        outer.grid(row=0, column=0, sticky="nsew")
        self.ch_tree = self._tree(body, [("enabled", "Status", 110), ("name", "Name", 160), ("id", "ID", 120),
                                         ("lang", "Lang", 60), ("approved", "Shorts", 80),
                                         ("url", "Channel link", 380)], height=10)
        self.ch_tree.tag_configure("off", foreground=C["grey"])
        self.ch_tree.bind("<Double-1>", lambda _e: self.toggle_channel())
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(12, 0))
        Btn(row, "Enable / disable", self.toggle_channel, "primary", small=True).pack(side="left", padx=(0, 6))
        Btn(row, "Add channel…", self.add_channel_dialog, "success", small=True).pack(side="left", padx=6)
        Btn(row, "Remove", self.remove_channel, "danger", small=True).pack(side="left", padx=6)
        Btn(row, "Open on YouTube", self.open_channel_page, "default", small=True).pack(side="left", padx=6)
        Btn(row, "Raw downloads", lambda: open_path(ROOT / "data" / "channels"), "default",
            small=True).pack(side="right")
        return page

    def _page_uploads(self, holder: tk.Misc) -> tk.Frame:
        page = ScrollPage(holder)
        b = page.body
        b.columnconfigure(0, weight=1)
        b.columnconfigure(1, weight=1)

        outer, body = card(b, "Auto uploader",
                           "Watches the Approved folder and schedules each new Short in YouTube Studio "
                           "(1–4 PM PKT). Keep Chrome Profile 4 signed in. TikTok uploading is off.")
        outer.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.up_mode = tk.StringVar(value="youtube")
        self.up_tt_zero = tk.BooleanVar(value=False)
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(0, 0))
        self.up_dot = Dot(row, C["card"], 14)
        self.up_dot.pack(side="left", padx=(0, 8))
        self.up_state = label(row, "Stopped", bold=True)
        self.up_state.pack(side="left", padx=(0, 18))
        self.up_start = Btn(row, "Start uploader", lambda: self.start_service("uploader"), "success")
        self.up_start.pack(side="left", padx=3)
        self.up_stop = Btn(row, "Stop uploader", lambda: self.stop_service("uploader"), "danger")
        self.up_stop.pack(side="left", padx=3)
        Btn(row, "View log", lambda: self.view_service_log("uploader"), "default").pack(side="left", padx=3)

        outer, body = card(b, "YouTube")
        outer.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=14)
        self.yt_count = label(body, "—", size=20, bold=True)
        self.yt_count.pack(anchor="w")
        self.yt_fail = label(body, "Scheduled on YouTube", muted=True, size=9)
        self.yt_fail.pack(anchor="w", pady=(0, 10))
        self.tt_count = label(body, "")  # kept so render code stays safe
        self.tt_fail = label(body, "")
        Btn(body, "Open YouTube Studio", lambda: self.run_bg(lambda: run_ps1("open_youtube_studio.ps1"),
                                                             "Opened YouTube Studio"), "default",
            small=True).pack(anchor="w")

        outer, body = card(b, "Upload problems",
                           "Clips YouTube rejected or that timed out. The uploader retries them automatically "
                           "after a short cool-down.")
        outer.grid(row=2, column=0, columnspan=2, sticky="nsew")
        self.fail_tree = self._tree(body, [("platform", "Platform", 90), ("clip", "Clip", 220),
                                           ("reason", "What happened", 600)], height=6)
        self._fail_sig: Any = None

        outer, body = card(b, "Held uploads (duplicate protection)",
                           "An upload was interrupted (stopped, crashed, or PC shut down) before it was confirmed, "
                           "so it may already be live. These are never retried automatically. Check Studio, then "
                           "tell the uploader what happened.")
        outer.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(14, 0))
        self.held_tree = self._tree(body, [("platform", "Platform", 100), ("clip", "Clip", 360),
                                           ("since", "Interrupted at", 180)], height=4)
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(10, 0))
        Btn(row, "It is live — mark uploaded", lambda: self.resolve_held(True), "success",
            small=True).pack(side="left", padx=(0, 6))
        Btn(row, "Not live — allow retry", lambda: self.resolve_held(False), "default",
            small=True).pack(side="left", padx=6)
        self._held_sig: Any = None
        return page

    def _page_library(self, holder: tk.Misc) -> tk.Frame:
        page = tk.Frame(holder, bg=C["bg"], padx=26, pady=18)
        page.rowconfigure(2, weight=1)
        page.columnconfigure(0, weight=1)
        intro = tk.Label(page, bg=C["bg"], fg=C["muted"], font=(FONT, 10), justify="left", anchor="w",
                         text="Every Short the factory has made. YouTube and TikTok show whether that clip was posted.")
        intro.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        counts = tk.Frame(page, bg=C["bg"])
        counts.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        # filters sit on the same row, at the right of the counts
        self.lib_counts: dict[str, tk.Label] = {}
        for key, caption in (("all", "Created"), ("yt", "On YouTube"), ("tt", "On TikTok"), ("wait", "Still waiting")):
            box = tk.Frame(counts, bg=C["card"], padx=14, pady=8, highlightbackground=C["border"], highlightthickness=1)
            box.pack(side="left", padx=(0, 8))
            n = tk.Label(box, text="—", bg=C["card"], fg=C["text"], font=(FONT, 16, "bold"))
            n.pack(anchor="w")
            tk.Label(box, text=caption, bg=C["card"], fg=C["muted"], font=(FONT, 8)).pack(anchor="w")
            self.lib_counts[key] = n
        bar = tk.Frame(counts, bg=C["bg"])
        bar.pack(side="right")
        self.lib_sort = tk.StringVar(value="Newest")
        self.lib_filter = tk.StringVar(value="All")
        ttk.Combobox(bar, textvariable=self.lib_filter, state="readonly", width=18,
                     values=["All", "Waiting on YouTube", "Waiting on TikTok", "On both", "Failed"]).pack(side="left", padx=4)
        ttk.Combobox(bar, textvariable=self.lib_sort, state="readonly", width=16,
                     values=["Newest", "Oldest", "Channel", "YouTube status", "TikTok status", "Title"]).pack(side="left", padx=4)
        self.lib_filter.trace_add("write", lambda *_: self._render_library())
        self.lib_sort.trace_add("write", lambda *_: self._render_library())
        Btn(bar, "Refresh", self._load_library, "default", small=True).pack(side="left", padx=4)
        wrap = tk.Frame(page, bg=C["card"], highlightbackground=C["border"], highlightthickness=1)
        wrap.grid(row=2, column=0, sticky="nsew", pady=(8, 0))
        cols = [("created", "Created", 140), ("title", "Short", 360), ("channel", "Channel", 120),
                ("seconds", "Length", 70), ("youtube", "YouTube", 110), ("tiktok", "TikTok", 110),
                ("where", "Folder", 90)]
        self.lib_tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings")
        for key, text, width in cols:
            self.lib_tree.heading(key, text=text, anchor="w")
            self.lib_tree.column(key, width=width, anchor="w", stretch=key == "title")
        ys = ttk.Scrollbar(wrap, orient="vertical", command=self.lib_tree.yview)
        self.lib_tree.configure(yscrollcommand=ys.set)
        self.lib_tree.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        for status, color in (("Scheduled", "#166534"), ("Uploaded", "#166534"), ("Waiting", "#92400e"),
                              ("Failed", "#991b1b"), ("Held", "#1e40af")):
            self.lib_tree.tag_configure(status, foreground=color)
        self.lib_rows: list[dict[str, Any]] = []
        self.lib_note = tk.Label(page, text="", bg=C["bg"], fg=C["muted"], font=(FONT, 9))
        self.lib_note.grid(row=3, column=0, sticky="w", pady=(6, 0))
        return page

    def _load_library(self) -> None:
        if getattr(self, "_lib_loading", False):
            return
        self._lib_loading = True
        self.lib_note.config(text="Loading Shorts…")

        def work() -> None:
            try:
                rows = library_index()
            except Exception as exc:  # noqa: BLE001
                self.call_ui(lambda: self.lib_note.config(text=f"Could not read Shorts: {exc}"))
                self._lib_loading = False
                return
            def apply() -> None:
                self.lib_rows = rows
                self._lib_loading = False
                self._render_library()
            self.call_ui(apply)

        threading.Thread(target=work, daemon=True).start()

    def _render_library(self) -> None:
        rows = list(getattr(self, "lib_rows", []))
        filt = self.lib_filter.get()
        if filt == "Waiting on YouTube":
            rows = [r for r in rows if r["youtube"] == "Waiting"]
        elif filt == "Waiting on TikTok":
            rows = [r for r in rows if r["tiktok"] == "Waiting"]
        elif filt == "On both":
            rows = [r for r in rows if r["youtube"] == "Scheduled" and r["tiktok"] == "Uploaded"]
        elif filt == "Failed":
            rows = [r for r in rows if r["youtube"] == "Failed" or r["tiktok"] == "Failed"]
        sort = self.lib_sort.get()
        key_fn = {
            "Newest": lambda r: -r["created"],
            "Oldest": lambda r: r["created"],
            "Channel": lambda r: (r["channel"].lower(), -r["created"]),
            "YouTube status": lambda r: (r["youtube"], -r["created"]),
            "TikTok status": lambda r: (r["tiktok"], -r["created"]),
            "Title": lambda r: r["title"].lower(),
        }.get(sort, lambda r: -r["created"])
        rows.sort(key=key_fn)
        self.lib_tree.delete(*self.lib_tree.get_children())
        for r in rows[:1500]:
            when = time.strftime("%d %b %Y %H:%M", time.localtime(r["created"]))
            self.lib_tree.insert("", "end", tags=(r["youtube"],), values=(
                when, r["title"], r["channel"], f"{r['seconds']}s", r["youtube"], r["tiktok"], r["where"]))
        all_rows = self.lib_rows
        self.lib_counts["all"].config(text=f"{len(all_rows):,}")
        self.lib_counts["yt"].config(text=f"{sum(1 for r in all_rows if r['youtube'] == 'Scheduled'):,}")
        self.lib_counts["tt"].config(text=f"{sum(1 for r in all_rows if r['tiktok'] == 'Uploaded'):,}")
        self.lib_counts["wait"].config(text=f"{sum(1 for r in all_rows if r['youtube'] == 'Waiting' or r['tiktok'] == 'Waiting'):,}")
        extra = "" if len(rows) <= 1500 else f" Showing the first 1,500 of {len(rows):,}."
        self.lib_note.config(text=f"{len(rows):,} shown.{extra}")

    def _page_health(self, holder: tk.Misc) -> tk.Frame:
        page = ScrollPage(holder)
        b = page.body
        b.columnconfigure(0, weight=1)
        outer, body = card(b, "System check",
                           "Everything the factory and uploader need on this PC. Fix anything marked red; "
                           "amber is worth a look.")
        outer.grid(row=0, column=0, sticky="ew")
        head = tk.Frame(body, bg=C["card"])
        head.pack(fill="x", pady=(0, 10))
        self.health_dot = Dot(head, C["card"], 14)
        self.health_dot.pack(side="left", padx=(0, 8))
        self.health_summary = label(head, "Not checked yet", size=12, bold=True)
        self.health_summary.pack(side="left")
        self.health_btn = Btn(head, "Run checks", self.run_health, "primary", small=True)
        self.health_btn.pack(side="right")
        self.health_tree = self._tree(body, [("check", "Check", 210), ("status", "Status", 90),
                                             ("detail", "Details", 620)], height=18)
        self.health_tree.column("detail", stretch=True)
        for tag, color in (("ok", C["text"]), ("warn", C["amber"]), ("fail", C["red"])):
            self.health_tree.tag_configure(tag, foreground=color)

        outer, body = card(b, "Install / repair",
                           "Creates the Python environment if it's missing and installs every package from "
                           "requirements.txt. Installs ffmpeg with winget if it isn't found. Needs internet.")
        outer.grid(row=1, column=0, sticky="ew", pady=14)
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        self.install_btn = Btn(row, "Install / repair requirements", self.install_requirements, "success")
        self.install_btn.pack(side="left")
        self.install_state = label(row, "", muted=True, size=9)
        self.install_state.pack(side="left", padx=12)
        self.install_log = tk.Text(body, height=10, bg=C["log_bg"], fg=C["log_fg"], relief="flat", font=(MONO, 9),
                                   wrap="word", padx=10, pady=8, state="disabled")
        self.install_log.pack(fill="x", pady=(10, 0))
        self.after(2500, self.run_health)
        return page

    def run_health(self) -> None:
        if getattr(self, "_health_busy", False):
            return
        self._health_busy = True
        self.health_btn.set_enabled(False)
        self.health_summary.config(text="Checking…", fg=C["muted"])

        def worker() -> None:
            try:
                results = run_health_checks(self.snapshot)
            except Exception as exc:  # noqa: BLE001
                results = [("Health check", "fail", f"Check crashed: {exc}")]
            self.call_ui(lambda: self._show_health(results))

        threading.Thread(target=worker, daemon=True).start()

    def _show_health(self, results: list[tuple[str, str, str]]) -> None:
        self._health_busy = False
        self.health_btn.set_enabled(True)
        self.health_tree.delete(*self.health_tree.get_children())
        icons = {"ok": "✔  OK", "warn": "▲  Check", "fail": "✖  Problem"}
        for name, level, detail in results:
            self.health_tree.insert("", "end", values=(name, icons[level], detail), tags=(level,))
        fails = sum(1 for r in results if r[1] == "fail")
        warns = sum(1 for r in results if r[1] == "warn")
        if fails:
            text, color = f"{fails} problem(s) need fixing" + (f", {warns} to check" if warns else ""), C["red"]
        elif warns:
            text, color = f"Working — {warns} thing(s) worth a look", C["amber"]
        else:
            text, color = "Everything looks good", C["green"]
        self.health_dot.set(color)
        self.health_summary.config(text=f"{text}   ·   checked {datetime.now():%H:%M:%S}", fg=color)
        badge = f"   Health check  ({fails})" if fails else "   Health check"
        self.nav_items["health"].config(text=badge)
        if fails:
            self.log_event(f"Health check: {text}", "error")

    def _install_say(self, msg: str) -> None:
        def put() -> None:
            self.install_log.configure(state="normal")
            self.install_log.insert("end", msg + "\n")
            self.install_log.see("end")
            self.install_log.configure(state="disabled")
        self.call_ui(put)

    def install_requirements(self) -> None:
        if getattr(self, "_installing", False):
            return
        self._installing = True
        self.install_btn.set_enabled(False)
        self.install_state.config(text="Installing… this can take several minutes")

        def worker() -> None:
            ok = False
            try:
                ok = install_everything(self._install_say)
            except Exception as exc:  # noqa: BLE001
                self._install_say(f"Install error: {exc}")

            def done() -> None:
                self._installing = False
                self.install_btn.set_enabled(True)
                self.install_state.config(text="Finished ✔" if ok else "Finished with problems — see below",
                                          fg=C["green"] if ok else C["red"])
                self.log_event("Requirements installed" if ok else "Requirement install had problems",
                               "ok" if ok else "error")
                self.run_health()
            self.call_ui(done)

        threading.Thread(target=worker, daemon=True).start()

    def _page_logs(self, holder: tk.Misc) -> tk.Frame:
        page = tk.Frame(holder, bg=C["bg"], padx=26, pady=20)
        page.rowconfigure(1, weight=1)
        page.columnconfigure(0, weight=1)
        bar = tk.Frame(page, bg=C["bg"])
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.log_choice = tk.StringVar(value=LOG_CHOICES[0][0])
        box = ttk.Combobox(bar, textvariable=self.log_choice, values=[c[0] for c in LOG_CHOICES], width=34,
                           state="readonly")
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _e: self._force_log_refresh())
        self.log_follow = tk.BooleanVar(value=True)
        tk.Checkbutton(bar, text="Follow live", variable=self.log_follow, bg=C["bg"], activebackground=C["bg"],
                       font=(FONT, 10)).pack(side="left", padx=14)
        self.log_info = label(bar, "", muted=True, size=9, bg=C["bg"])
        self.log_info.pack(side="left", padx=6)
        Btn(bar, "Logs folder", lambda: open_path(LOGS), "default", small=True).pack(side="right", padx=3)
        Btn(bar, "Open in Notepad", self._open_log_notepad, "default", small=True).pack(side="right", padx=3)
        Btn(bar, "Refresh", self._force_log_refresh, "default", small=True).pack(side="right", padx=3)

        wrap = tk.Frame(page, bg=C["log_bg"])
        wrap.grid(row=1, column=0, sticky="nsew")
        self.log_text = tk.Text(wrap, bg=C["log_bg"], fg=C["log_fg"], insertbackground=C["log_fg"],
                                relief="flat", font=(MONO, 9), wrap="none", padx=12, pady=10)
        ys = ttk.Scrollbar(wrap, orient="vertical", command=self.log_text.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=self.log_text.xview)
        self.log_text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set, state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.log_text.tag_configure("error", foreground="#f87171")
        self.log_text.tag_configure("warn", foreground="#fbbf24")
        self.log_text.tag_configure("good", foreground="#4ade80")
        self._log_sig: Any = None
        return page

    def _page_settings(self, holder: tk.Misc) -> tk.Frame:
        page = ScrollPage(holder)
        b = page.body
        b.columnconfigure(0, weight=1)
        s = self.settings
        cfg = load_config()
        cap = cfg.get("capture") or {}
        clip = cfg.get("clipping") or {}
        ret = cfg.get("retention") or {}

        self.v_auto_approve = tk.BooleanVar(value=bool(s["auto_approve"]))
        self.v_target = tk.StringVar(value=str(s["factory_target"]))
        self.v_max_videos = tk.StringVar(value=str(s["factory_max_videos"]))
        self.v_sleep = tk.StringVar(value=str(s["factory_sleep"]))
        self.v_lookback = tk.StringVar(value=str(cap.get("lookback_videos", 40)))
        self.v_format = tk.StringVar(value=str(cap.get("download_format", "1080")))
        self.v_min_score = tk.StringVar(value=str(clip.get("min_viral_score", 15)))
        self.v_keep_top = tk.StringVar(value=str(clip.get("keep_top", 30)))
        self.v_retention = tk.StringVar(value=str(ret.get("raw_max_age_hours", 48)))
        self.v_startup = tk.BooleanVar(value=STARTUP_CMD.exists() or OLD_STARTUP_CMD.exists())
        self.v_auto_restart = tk.BooleanVar(value=bool(s.get("auto_restart", True)))
        self.v_as_factory = tk.BooleanVar(value=bool(s["autostart_factory"]))
        self.v_as_hub = tk.BooleanVar(value=bool(s["autostart_hub"]))
        self.v_as_uploader = tk.BooleanVar(value=bool(s["autostart_uploader"]))
        self.v_as_min = tk.BooleanVar(value=bool(s["minimize_on_autostart"]))

        outer, body = card(b, "24/7 factory", "Applied the next time the factory starts (you'll be offered a restart).")
        outer.grid(row=0, column=0, sticky="ew")
        f = tk.Frame(body, bg=C["card"])
        f.pack(fill="x")
        field_row(f, 0, "Auto-approve", ttk.Checkbutton(f, text="Send new Shorts straight to Approved",
                                                        variable=self.v_auto_approve))
        field_row(f, 1, "Shorts per channel per cycle", ttk.Spinbox(f, from_=1, to=500, textvariable=self.v_target,
                                                                    width=8))
        field_row(f, 2, "New videos per channel per cycle",
                  ttk.Spinbox(f, from_=1, to=20, textvariable=self.v_max_videos, width=8))
        field_row(f, 3, "Rest between cycles (seconds)",
                  ttk.Spinbox(f, from_=10, to=86400, increment=30, textvariable=self.v_sleep, width=8))

        outer, body = card(b, "Clipping & downloads", "Saved to config.yaml.")
        outer.grid(row=1, column=0, sticky="ew", pady=14)
        f = tk.Frame(body, bg=C["card"])
        f.pack(fill="x")
        field_row(f, 0, "How far back to look (videos)",
                  ttk.Spinbox(f, from_=5, to=500, textvariable=self.v_lookback, width=8),
                  "Newest uploads checked per channel")
        field_row(f, 1, "Download quality", ttk.Combobox(f, textvariable=self.v_format, width=8, state="readonly",
                                                         values=["720", "1080", "1440", "2160"]))
        field_row(f, 2, "Minimum viral score", ttk.Spinbox(f, from_=0, to=100, textvariable=self.v_min_score,
                                                           width=8), "Lower = more Shorts")
        field_row(f, 3, "Max Shorts per video", ttk.Spinbox(f, from_=1, to=200, textvariable=self.v_keep_top,
                                                            width=8))
        field_row(f, 4, "Delete raw downloads after (hours)",
                  ttk.Spinbox(f, from_=1, to=720, textvariable=self.v_retention, width=8))

        outer, body = card(b, "Startup", "Run automatically when you sign in to Windows.")
        outer.grid(row=2, column=0, sticky="ew")
        f = tk.Frame(body, bg=C["card"])
        f.pack(fill="x")
        field_row(f, 0, "Start with Windows", ttk.Checkbutton(f, text=f"Open {APP_NAME} at sign-in",
                                                              variable=self.v_startup))
        chk = tk.Frame(f, bg=C["card"])
        ttk.Checkbutton(chk, text="24/7 factory", variable=self.v_as_factory).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(chk, text="Web hub", variable=self.v_as_hub).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(chk, text="Uploader", variable=self.v_as_uploader).pack(side="left")
        field_row(f, 1, "Then start", chk)
        field_row(f, 2, "Window", ttk.Checkbutton(f, text="Start minimized", variable=self.v_as_min))
        field_row(f, 3, "Self-healing", ttk.Checkbutton(
            f, text="Restart a job automatically if it crashes (checked every few seconds)",
            variable=self.v_auto_restart))

        row = tk.Frame(b, bg=C["bg"])
        row.grid(row=3, column=0, sticky="w", pady=14)
        Btn(row, "Save settings", self.save_settings_page, "primary").pack(side="left")

        outer, body = card(b, "Maintenance")
        outer.grid(row=4, column=0, sticky="ew")
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x")
        Btn(row, "Delete old raw downloads now", self.clean_raw, "default", small=True).pack(side="left", padx=(0, 6))
        Btn(row, "Open config.yaml", lambda: open_path(CONFIG_PATH), "default", small=True).pack(side="left", padx=6)
        Btn(row, "Open output folder", lambda: open_path(OUTPUT), "default", small=True).pack(side="left", padx=6)
        Btn(row, "Open logs folder", lambda: open_path(LOGS), "default", small=True).pack(side="left", padx=6)
        self.raw_label = label(body, "Raw downloads on disk: —", muted=True, size=9)
        self.raw_label.pack(anchor="w", pady=(10, 0))
        label(body, f"Project folder: {ROOT}", muted=True, size=9).pack(anchor="w")
        return page

    def _tree(self, parent: tk.Misc, cols: list[tuple[str, str, int]], height: int = 8) -> ttk.Treeview:
        wrap = tk.Frame(parent, bg=C["card"])
        wrap.pack(fill="both", expand=True)
        tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings", height=height)
        for key, text, width in cols:
            tree.heading(key, text=text, anchor="w")
            tree.column(key, width=width, anchor="w", stretch=key in ("title", "url", "reason"))
        ys = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ys.set)
        tree.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        return tree

    # ── background polling ───────────────────────────────────────────────────

    def _poll_loop(self) -> None:
        last_stats = last_raw = last_ip = 0.0
        stats: dict[str, Any] = {}
        raw: int | None = None
        ip = self.snapshot["ip"]
        while not self._closing:
            try:
                now = time.time()
                procs = scan_processes()
                if now - last_stats > 4 or not stats:
                    stats = collect_stats()
                    last_stats = now
                if now - last_raw > 60:
                    raw = raw_size()
                    last_raw = now
                if now - last_ip > 120:
                    ip = lan_ip()
                    last_ip = now
                self._watchdog(procs, now)
                hub_ok = bool(procs.get("hub")) and hub_alive()
                with self._snap_lock:
                    self.snapshot = {"procs": procs, "stats": stats, "hub_ok": hub_ok, "raw_size": raw,
                                     "ip": ip, "time": now}
                    self._snap_version += 1
            except Exception as exc:  # noqa: BLE001
                self.log_event(f"Monitor error: {exc}", "error")
            self._wake.wait(2.0)
            self._wake.clear()

    def _watchdog(self, procs: dict[str, list[dict[str, Any]]], now: float) -> None:
        """Bring back jobs that died on their own (crash, killed) while they were meant to run."""
        if not self._wanted_seeded:
            self._wanted.update(k for k in ("factory", "hub", "uploader") if procs.get(k))
            self._wanted_seeded = True
            return
        if not self.settings.get("auto_restart", True):
            return
        for key in list(self._wanted):
            if procs.get(key) or self._starting(key):
                continue
            if now - self._last_auto.get(key, 0) < RESTART_BACKOFF:
                continue
            self._last_auto[key] = now
            self.log_event(f"{SERVICE_BY_KEY[key].title} stopped unexpectedly — restarting it", "error")
            self.call_ui(lambda k=key: k in self._wanted and self.start_service(k))

    def _starting(self, key: str) -> bool:
        window = 30 if key == "uploader" else 12
        return time.time() - self._recent_start.get(key, 0) < window

    def refresh_soon(self) -> None:
        self._wake.set()

    def procs(self) -> dict[str, list[dict[str, Any]]]:
        with self._snap_lock:
            return self.snapshot.get("procs") or {}

    def is_running(self, key: str) -> bool:
        return bool(scan_processes().get(key))

    # ── rendering ────────────────────────────────────────────────────────────

    def call_ui(self, fn: Callable[[], None]) -> None:
        """Run fn on the Tk thread (safe to call from worker threads)."""
        self.ui_calls.put(fn)

    def report_callback_exception(self, exc: type[BaseException], val: BaseException, tb: Any) -> None:
        self.log_event(f"Error: {val}", "error")
        messagebox.showerror(APP_NAME, str(val))

    def _tick(self) -> None:
        while True:
            try:
                fn = self.ui_calls.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                self.log_event(f"Error: {exc}", "error")
        self._drain_events()
        with self._snap_lock:
            version = self._snap_version
            snap = dict(self.snapshot)
        if version != self._rendered_version:
            self._rendered_version = version
            try:
                self._render(snap)
            except Exception as exc:  # noqa: BLE001
                self.log_event(f"Display error: {exc}", "error")
        if self.current == "logs" and self.log_follow.get():
            self._refresh_log()
        self.after(1000, self._tick)

    def _service_state(self, key: str, snap: dict[str, Any]) -> tuple[str, str, str]:
        procs = snap["procs"].get(key) or []
        if not procs:
            if self._starting(key):
                return "Starting…", C["amber"], ""
            return "Stopped", C["grey"], ""
        p = procs[0]
        up = fmt_duration(time.time() - float(p.get("create_time") or time.time()))
        pids = ", ".join(str(x["pid"]) for x in procs)
        detail = f"PID {pids} · running for {up}"
        if key == "hub" and not snap.get("hub_ok"):
            return "Starting…", C["amber"], detail
        if key == "uploader":
            detail += " · YouTube only"
        if key == "worker":
            m = re.search(r"--channel\s+(\S+)", p.get("cmd", ""))
            if m:
                detail += f" · channel {m.group(1)}"
        elif len(procs) > 1:
            return f"{len(procs)} copies running", C["amber"], detail + " · duplicates — press Restart to keep one"
        return "Running", C["green"], detail

    def _render(self, snap: dict[str, Any]) -> None:
        stats = snap.get("stats") or {}
        running = 0
        for s in SERVICES:
            text, color, detail = self._service_state(s.key, snap)
            is_on = text != "Stopped"
            running += 1 if is_on and text != "Starting…" else 0
            dot, state, btn = self.dash_rows[s.key]
            dot.set(color)
            state.config(text=f"{text} · {detail.split(' · ', 1)[1]}" if is_on and " · " in detail else text,
                         fg=color if is_on else C["muted"])
            if is_on:
                btn.set_kind("danger", "Stop")
                btn.set_command(lambda k=s.key: self.stop_service(k))
                btn.pack(side="right")
            elif s.startable:
                btn.set_kind("success", "Start")
                btn.set_command(lambda k=s.key: self.start_service(k))
                btn.pack(side="right")
            else:
                btn.pack_forget()
            sc = self.svc_cards[s.key]
            sc["dot"].set(color)
            sc["state"].config(text=text, fg=color if is_on else C["muted"])
            sc["detail"].config(text=detail or "Not running")
            if "start" in sc["btns"]:
                sc["btns"]["start"].set_enabled(not is_on)
            sc["btns"]["stop"].set_enabled(is_on)

        factory_on = bool(snap["procs"].get("factory"))
        if factory_on and snap["procs"].get("hub"):
            self.head_dot.set(C["green"])
            self.head_status.config(text=f"Factory running · {running} job(s) active", fg=C["green"])
        elif running:
            self.head_dot.set(C["amber"])
            self.head_status.config(text=f"{running} job(s) running" + ("" if factory_on else " · factory stopped"),
                                    fg=C["amber"])
        else:
            self.head_dot.set(C["grey"])
            self.head_status.config(text="Everything is stopped", fg=C["muted"])

        if stats:
            self.tiles["approved_total"].config(text=f"{stats['approved_total']:,}")
            self.tiles["approved_today"].config(text=f"{stats['approved_today']:,}")
            self.tiles["left"].config(text=f"{stats['left']:,}")
            self.tiles["yt_scheduled"].config(text=f"{stats['yt_scheduled']:,}")
            self.tiles["review_pending"].config(text=f"{stats['review_pending']:,}")
            self.tiles["disk_free"].config(text=fmt_bytes(stats["disk_free"]))
            self.review_count.config(text=f"{stats['review_pending']:,} waiting")
            self.yt_count.config(text=f"{stats['yt_scheduled']:,}")
            yt_fails = stats.get("yt_failures") or {}
            self.yt_fail.config(text=f"Scheduled on YouTube · {len(yt_fails)} waiting to retry")
            self._render_upload_card(stats, snap)
            self._render_progress(stats, factory_on or bool(snap["procs"].get("worker")))
            self._render_recent(stats.get("recent") or [])
            self._render_by_channel(stats.get("approved_by") or {})
            rows = [("YouTube", c, r) for c, r in yt_fails.items()]
            sig = tuple(sorted((p, c, str(r)) for p, c, r in rows))
            if sig != self._fail_sig:
                self._fail_sig = sig
                self.fail_tree.delete(*self.fail_tree.get_children())
                for platform, clip, reason in sorted(rows, key=lambda r: (r[0], r[1])):
                    text = " ".join(str(reason).split())
                    self.fail_tree.insert("", "end", values=(platform, clip, friendly_error(text)))
            held = stats.get("held") or {}
            sig = tuple(sorted(held))
            if sig != self._held_sig:
                self._held_sig = sig
                self.held_tree.delete(*self.held_tree.get_children())
                for key, ts in sorted(held.items()):
                    platform, _, clip = key.partition(":")
                    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts or 0)))
                    self.held_tree.insert("", "end", iid=key, values=(platform.title(), clip, when))

        up_text, up_color, up_detail = self._service_state("uploader", snap)
        self.up_dot.set(up_color)
        self.up_start.set_enabled(up_text == "Stopped")
        self.up_stop.set_enabled(up_text != "Stopped")
        self.up_state.config(text=up_text + (f" · {up_detail.split(' · ')[-1]}" if up_text == "Running" else ""),
                             fg=up_color if up_text != "Stopped" else C["muted"])

        ip = snap.get("ip") or "127.0.0.1"
        self.phone_label.config(text=f"http://{ip}:{HUB_PORT}/approved")
        self.side_ip.config(text=f"Phone link\nhttp://{ip}:{HUB_PORT}/")
        if snap.get("raw_size") is not None:
            self.raw_label.config(text=f"Raw downloads on disk: {fmt_bytes(snap['raw_size'])}")

    def _render_progress(self, stats: dict[str, Any], active: bool) -> None:
        p = stats.get("progress") or {}
        stage = str(p.get("stage") or "idle")
        labels = {
            "idle": "Resting between cycles", "queued": "Queued", "downloading": "Downloading video",
            "downloaded": "Download finished", "transcribing": "Listening to the audio",
            "scoring": "Finding the best moments", "rendering": "Cutting Shorts", "done": "Finished",
            "error": "Stopped with an error",
        }
        if not active:
            self.now_dot.set(C["grey"])
            self.now_stage.config(text="Factory is stopped")
        else:
            self.now_dot.set(C["red"] if stage == "error" else C["green"])
            self.now_stage.config(text=labels.get(stage, stage.title()))
        title = p.get("title") or ""
        channel = p.get("channel") or ""
        job = f"{channel} — {title}" if channel and title else (title or channel or "")
        self.now_title.config(text=job if active or not job else f"Last job: {job}")
        self.now_msg.config(text=p.get("error") or p.get("message") or "")
        goal = int(p.get("goal") or 0)
        made = int(p.get("made") or 0)
        self.now_bar["value"] = min(100, 100 * made / goal) if goal else 0
        self.now_count.config(text=f"{made} of {goal} Shorts this run" if goal else "")
        ts = p.get("updated_at")
        self.now_ago.config(text=f"updated {fmt_duration(time.time() - float(ts))} ago" if ts else "")
        self.now_line.config(text=stats.get("factory_line") or "No log yet")

    def _render_recent(self, recent: list[dict[str, Any]]) -> None:
        keys = [r["folder"] for r in recent]
        if keys == list(self._recent_rows):
            return
        self.recent_tree.delete(*self.recent_tree.get_children())
        self._recent_rows = {}
        for r in recent:
            iid = self.recent_tree.insert("", "end", values=(r["time"], r["channel"], r["title"],
                                                             r["score"] if r["score"] is not None else ""))
            self._recent_rows[r["folder"]] = {**r, "iid": iid}

    def _render_by_channel(self, by: dict[str, int]) -> None:
        sig = tuple(sorted(by.items()))
        if getattr(self, "_by_sig", None) == sig:
            return
        self._by_sig = sig
        for w in self.by_channel.winfo_children():
            w.destroy()
        top = max(by.values()) if by else 1
        for i, (ch, n) in enumerate(sorted(by.items(), key=lambda kv: -kv[1])):
            label(self.by_channel, ch, size=10).grid(row=i, column=0, sticky="w", pady=4, padx=(0, 14))
            bar = tk.Frame(self.by_channel, bg="#e2e8f0", height=10, width=220)
            bar.grid(row=i, column=1, sticky="w")
            bar.pack_propagate(False)
            tk.Frame(bar, bg=C["accent"], height=10, width=max(4, int(220 * n / top))).pack(side="left")
            label(self.by_channel, f"{n:,}", bold=True).grid(row=i, column=2, sticky="e", padx=(14, 0))
        if not by:
            label(self.by_channel, "No approved Shorts yet.", muted=True).grid(row=0, column=0, sticky="w")

    def _play_recent(self, _e: Any) -> None:
        sel = self.recent_tree.selection()
        if not sel:
            return
        for r in self._recent_rows.values():
            if r["iid"] == sel[0]:
                clip = Path(r["clip"]) if r["clip"] else None
                if clip and clip.exists():
                    open_path(clip)
                else:
                    open_path(Path(r["folder"]))
                return

    # ── events ───────────────────────────────────────────────────────────────

    def log_event(self, msg: str, level: str = "info") -> None:
        self.events.put((msg, level))
        try:
            LOGS.mkdir(parents=True, exist_ok=True)
            with open(LOGS / "control_panel.log", "a", encoding="utf-8") as fh:
                fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {level.upper():5} | {msg}\n")
        except OSError:
            pass

    def _drain_events(self) -> None:
        items = []
        while True:
            try:
                items.append(self.events.get_nowait())
            except queue.Empty:
                break
        if not items:
            return
        self.activity.configure(state="normal")
        for msg, level in items:
            self.activity.insert("1.0", f"{msg}\n", (level,))
            self.activity.insert("1.0", f"{datetime.now():%H:%M:%S}  ", ("time",))
        lines = int(self.activity.index("end-1c").split(".")[0])
        if lines > 300:
            self.activity.delete("300.0", "end")
        self.activity.configure(state="disabled")

    def run_bg(self, fn: Callable[[], Any], done: str | None = None) -> None:
        def worker() -> None:
            try:
                result = fn()
                if done:
                    self.log_event(done.format(result=result), "ok")
            except Exception as exc:  # noqa: BLE001
                self.log_event(f"Failed: {exc}", "error")
            self.refresh_soon()

        threading.Thread(target=worker, daemon=True).start()

    # ── service control ──────────────────────────────────────────────────────

    def _guard_start(self, key: str) -> bool:
        if time.time() - self._recent_start.get(key, 0) < 8:
            return False
        if self.is_running(key):
            self.log_event(f"{SERVICE_BY_KEY[key].title} is already running")
            return False
        self._recent_start[key] = time.time()
        return True

    def start_service(self, key: str) -> None:
        self._wanted.add(key)
        {"factory": self.start_factory, "hub": self.start_hub, "uploader": self.start_uploader}[key]()

    def _confirm_stop_uploader(self, action: str) -> bool:
        if not self.procs().get("uploader"):
            return True
        return messagebox.askyesno(
            APP_NAME, f"The uploader may be in the middle of an upload.\n\n{action} now? If an upload is cut "
                      "off, that clip is held (never re-posted automatically) until you check it on the "
                      "Uploads page.", icon="warning")

    def start_factory(self) -> None:
        if not self._guard_start("factory"):
            return
        s = self.settings
        (LOGS / "factory24.lock").unlink(missing_ok=True)
        pid = launch(
            [str(ROOT / "scripts" / "auto_factory_24_7.py")],
            "factory24_stdout.log",
            "factory24_stderr.log",
            {
                "SPEEDCLIP_AUTO_APPROVE": "1" if s["auto_approve"] else "0",
                "SPEEDCLIP_FACTORY_TARGET": str(s["factory_target"]),
                "SPEEDCLIP_FACTORY_MAX_VIDEOS": str(s["factory_max_videos"]),
                "SPEEDCLIP_FACTORY_SLEEP": str(s["factory_sleep"]),
            },
        )
        self.log_event(f"Started the 24/7 factory (PID {pid})", "ok")
        self.refresh_soon()

    def start_hub(self) -> None:
        if not self._guard_start("hub"):
            return
        pid = launch([str(ROOT / "hub_ui.py"), "--host", "0.0.0.0", "--port", str(HUB_PORT)],
                     "hub_ui_stdout.log", "hub_ui_stderr.log")
        self.log_event(f"Started the web hub (PID {pid}) on port {HUB_PORT}", "ok")
        self.refresh_soon()

    def start_uploader(self) -> None:
        if not self._guard_start("uploader"):
            return
        self.settings["upload_mode"] = "youtube"
        self.settings["tiktok_from_zero"] = False
        save_settings(self.settings)

        def go() -> str:
            run_ps1("open_youtube_studio.ps1")
            time.sleep(4)
            args = [str(ROOT / "scripts" / "dual_upload_on_approve.py"), "--poll", "12", "--idle", "60",
                    "--platforms", "youtube"]
            pid = launch(args, "dual_upload_stdout.log", "dual_upload_stderr.log")
            return f"PID {pid}"

        self.log_event("Opening YouTube Studio and starting the uploader (YouTube only)…")
        self.run_bg(go, "Uploader started (YouTube only, {result})")

    def _save_upload_prefs(self) -> None:
        self.settings["upload_mode"] = "youtube"
        self.settings["tiktok_from_zero"] = False
        save_settings(self.settings)

    def _stop_keys(self, keys: list[str]) -> int:
        procs = scan_processes()
        n = 0
        for key in keys:
            for p in procs.get(key) or []:
                n += kill_tree(p["pid"])
        return n

    def stop_service(self, key: str, quiet: bool = False) -> None:
        if key == "uploader" and not quiet and not self._confirm_stop_uploader("Stop the uploader"):
            return
        self._wanted.discard(key)
        keys = [key, "worker"] if key == "factory" else [key]
        title = SERVICE_BY_KEY[key].title

        def go() -> int:
            n = self._stop_keys(keys)
            if key == "factory":
                (LOGS / "factory24.lock").unlink(missing_ok=True)
                write_progress(active=False, stage="idle", message="Stopped from the control panel", error="")
            return n

        self._recent_start.pop(key, None)
        self.run_bg(go, None if quiet else f"Stopped {title} ({{result}} process(es))")

    def restart_service(self, key: str) -> None:
        keys = [key, "worker"] if key == "factory" else [key]

        def go() -> None:
            self._stop_keys(keys)
            if key == "factory":
                (LOGS / "factory24.lock").unlink(missing_ok=True)
            time.sleep(1.5)
            self._recent_start.pop(key, None)
            self.call_ui(lambda: self.start_service(key))

        self.log_event(f"Restarting {SERVICE_BY_KEY[key].title}…")
        self.run_bg(go)

    def start_everything(self) -> None:
        for key in ("hub", "factory", "uploader"):
            self.start_service(key)

    def stop_everything(self, then: Callable[[], None] | None = None) -> None:
        if then is None and not self._confirm_stop_uploader("Stop everything"):
            return
        self._wanted.clear()
        def go() -> int:
            n = self._stop_keys([s.key for s in SERVICES])
            n += kill_strays()
            (LOGS / "factory24.lock").unlink(missing_ok=True)
            write_progress(active=False, stage="idle", message="Stopped from the control panel", error="")
            return n

        self._recent_start.clear()
        if then is None:
            self.log_event("Stopping every job…")
            self.run_bg(go, "Stopped everything ({result} process(es))")
        else:
            def worker() -> None:
                try:
                    go()
                finally:
                    self.call_ui(then)

            threading.Thread(target=worker, daemon=True).start()

    def view_service_log(self, key: str) -> None:
        name = SERVICE_BY_KEY[key].log
        if key == "uploader":
            name = "dual_upload_stdout.log"
        for text, fname in LOG_CHOICES:
            if fname == name:
                self.log_choice.set(text)
        self.show("logs")

    # ── create ───────────────────────────────────────────────────────────────

    def _int(self, var: tk.StringVar, name: str, lo: int, hi: int) -> int:
        try:
            v = int(str(var.get()).strip())
        except ValueError:
            raise ValueError(f"{name} must be a whole number") from None
        if not lo <= v <= hi:
            raise ValueError(f"{name} must be between {lo} and {hi}")
        return v

    def start_clip_url(self) -> None:
        url = self.clip_url.get().strip()
        if not re.match(r"^https?://", url, re.I) or not re.search(r"youtube\.com|youtu\.be", url, re.I):
            messagebox.showerror(APP_NAME, "Paste a full YouTube link (https://www.youtube.com/...)")
            return
        try:
            keep = self._int(self.clip_keep, "Max Shorts", 1, 500)
            score = self._int(self.clip_score, "Minimum score", 0, 100)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        if not self._guard_start("clip"):
            return
        channel = self.clip_channel.get() or "ishowspeed"
        vid = url.split("v=")[-1].split("&")[0].split("/")[-1]
        write_progress(active=True, stage="queued", url=url, title=url, channel=channel, video_id=vid,
                       goal=keep, made=0, message="Single video clip queued from the control panel", error="")
        args = [str(ROOT / "scripts" / "clip_one_url.py"), url, "--channel", channel, "--fmt", "1080",
                "--keep-top", str(keep), "--min-score", str(score), "--candidates", str(max(100, keep * 2))]
        if self.clip_live.get():
            args.append("--live")
        pid = launch(args, "clip_url_stdout.log", "clip_url_stderr.log",
                     {"SPEEDCLIP_AUTO_APPROVE": "1" if self.settings["auto_approve"] else "0"})
        self.log_event(f"Clipping {url} for {channel} (PID {pid})", "ok")
        self.refresh_soon()

    def start_live(self) -> None:
        try:
            minutes = self._int(self.live_minutes, "Minutes", 1, 1440)
            goal = self._int(self.live_goal, "Shorts", 1, 1000)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        if not self._guard_start("live"):
            return
        channel = self.live_channel.get() or "ishowspeed"
        args = [str(ROOT / "run_live.py"), "--channel", channel, "--minutes", str(minutes), "--goal", str(goal)]
        url = self.live_url.get().strip()
        if url:
            args += ["--url", url]
        write_progress(active=True, stage="downloading", url=url, channel=channel, video_id="live", goal=goal,
                       made=0, message=f"Recording {channel} live in chunks", error="")
        pid = launch(args, "live_stdout.log", "live_stderr.log",
                     {"SPEEDCLIP_AUTO_APPROVE": "1" if self.settings["auto_approve"] else "0"})
        self.log_event(f"Live recorder started for {channel}, {minutes} min (PID {pid})", "ok")
        self.refresh_soon()

    def start_batch(self) -> None:
        try:
            target = self._int(self.batch_target, "Target Shorts", 1, 1000)
            videos = self._int(self.batch_videos, "Max videos", 1, 50)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        channel = self.batch_channel.get() or "ishowspeed"
        pid = launch([str(ROOT / "scripts" / "overnight_batch.py"), "--channel", channel, "--target", str(target),
                      "--max-videos", str(videos), "--workers", "1", "--skip-llm-packaging"],
                     "batch_stdout.log", "batch_stderr.log",
                     {"SPEEDCLIP_AUTO_APPROVE": "1" if self.settings["auto_approve"] else "0"})
        self.log_event(f"Batch started for {channel}: up to {target} Shorts from {videos} video(s) (PID {pid})", "ok")
        self.refresh_soon()

    def resolve_held(self, uploaded: bool) -> None:
        keys = list(self.held_tree.selection())
        if not keys:
            messagebox.showinfo(APP_NAME, "Select a held upload first.")
            return
        if self.procs().get("uploader"):
            messagebox.showinfo(APP_NAME, "Stop the uploader first, then resolve held uploads.")
            return
        code = "from pathlib import Path\nfrom speedclip.dedupe import resolve_inflight\n"
        for key in keys:
            platform, _, clip = key.partition(":")
            code += f"resolve_inflight(Path(r'{ROOT}'), {platform!r}, {clip!r}, {uploaded})\n"
        code += f"print({len(keys)})\n"
        verb = "Marked uploaded" if uploaded else "Released for retry"
        self._held_sig = None
        self.run_bg(lambda: run_snippet(code), f"{verb}: {{result}} held upload(s)")

    def bulk_decide(self, decision: str) -> None:
        if decision == "reject" and not messagebox.askyesno(APP_NAME, "Reject every clip waiting for review?"):
            return
        code = (
            "from pathlib import Path\n"
            "from speedclip.review.queue import list_pending, decide\n"
            f"o = Path(r'{OUTPUT}')\n"
            "n = 0\n"
            "for it in list_pending(o / 'review'):\n"
            f"    decide(Path(it['_meta_path']), '{decision}', title_index=0 if '{decision}' == 'approve' else None,"
            " approved_dir=o / 'approved', rejected_dir=o / 'rejected')\n"
            "    n += 1\n"
            "print(n)\n"
        )
        verb = "Approved" if decision == "approve" else "Rejected"
        self.run_bg(lambda: run_snippet(code), f"{verb} {{result}} clip(s)")

    # ── channels ─────────────────────────────────────────────────────────────

    def _channel_ids(self) -> list[str]:
        try:
            return [c["id"] for c in load_config().get("channels") or [] if c.get("id")]
        except Exception:
            return ["ishowspeed"]

    def _reload_channels(self) -> None:
        try:
            cfg = load_config()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Could not read config.yaml:\n{exc}")
            return
        by = (self.snapshot.get("stats") or {}).get("approved_by") or {}
        sel = self.ch_tree.selection()
        self.ch_tree.delete(*self.ch_tree.get_children())
        for ch in cfg.get("channels") or []:
            on = bool(ch.get("enabled"))
            self.ch_tree.insert("", "end", iid=ch.get("id"), tags=() if on else ("off",), values=(
                "● Enabled" if on else "○ Disabled", ch.get("name", ""), ch.get("id", ""), ch.get("language", ""),
                f"{by.get(ch.get('id'), 0):,}", ch.get("channel_url", "")))
        if sel and self.ch_tree.exists(sel[0]):
            self.ch_tree.selection_set(sel[0])
        ids = self._channel_ids()
        for box in (self.clip_channel_box, self.live_channel_box, self.batch_channel_box):
            box.configure(values=ids)

    def _selected_channel(self) -> str | None:
        sel = self.ch_tree.selection()
        if not sel:
            messagebox.showinfo(APP_NAME, "Select a channel first.")
            return None
        return sel[0]

    def toggle_channel(self) -> None:
        cid = self._selected_channel()
        if not cid:
            return
        cfg = load_config()
        for ch in cfg.get("channels") or []:
            if ch.get("id") == cid:
                ch["enabled"] = not bool(ch.get("enabled"))
                save_config(cfg)
                state = "enabled" if ch["enabled"] else "disabled"
                self.log_event(f"{ch.get('name', cid)} {state} — the factory applies it on its next cycle", "ok")
        self._reload_channels()

    def remove_channel(self) -> None:
        cid = self._selected_channel()
        if not cid or not messagebox.askyesno(APP_NAME, f"Remove '{cid}' from config.yaml?\n\n"
                                                        "Already made Shorts are kept."):
            return
        cfg = load_config()
        cfg["channels"] = [c for c in cfg.get("channels") or [] if c.get("id") != cid]
        save_config(cfg)
        self.log_event(f"Removed channel {cid}", "ok")
        self._reload_channels()

    def open_channel_page(self) -> None:
        cid = self._selected_channel()
        if not cid:
            return
        for ch in load_config().get("channels") or []:
            if ch.get("id") == cid and ch.get("channel_url"):
                webbrowser.open(ch["channel_url"])

    def add_channel_dialog(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Add channel")
        dlg.configure(bg=C["card"])
        dlg.transient(self)
        dlg.resizable(False, False)
        body = tk.Frame(dlg, bg=C["card"], padx=24, pady=20)
        body.pack(fill="both", expand=True)
        label(body, "Add a YouTube creator", size=13, bold=True).grid(row=0, column=0, columnspan=3, sticky="w")
        label(body, "The factory starts clipping their newest uploads on its next cycle.", muted=True,
              size=9).grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 12))
        v_name = tk.StringVar()
        v_handle = tk.StringVar()
        v_lang = tk.StringVar(value="en")
        field_row(body, 2, "Display name", ttk.Entry(body, textvariable=v_name, width=34), "e.g. Kai Cenat")
        field_row(body, 3, "Channel handle or link", ttk.Entry(body, textvariable=v_handle, width=34),
                  "@kaicenat or https://youtube.com/@kaicenat")
        field_row(body, 4, "Language", ttk.Combobox(body, textvariable=v_lang, values=["en", "hi", "es", "fr", "de",
                                                                                     "pt", "ar"], width=8))

        def save() -> None:
            name = v_name.get().strip()
            raw = v_handle.get().strip()
            m = re.search(r"@([A-Za-z0-9._-]+)", raw)
            handle = m.group(1) if m else raw.strip("/").split("/")[-1]
            if not name or not handle:
                messagebox.showerror(APP_NAME, "Enter a name and a channel handle.", parent=dlg)
                return
            cid = re.sub(r"[^a-z0-9]", "", name.lower()) or handle.lower()
            cfg = load_config()
            if any(c.get("id") == cid for c in cfg.get("channels") or []):
                messagebox.showerror(APP_NAME, f"A channel with id '{cid}' already exists.", parent=dlg)
                return
            base = f"https://www.youtube.com/@{handle}"
            cfg.setdefault("channels", []).append({
                "id": cid, "name": name, "channel_url": f"{base}/videos", "live_url": f"{base}/live",
                "shorts_url": f"{base}/shorts", "credit_line": f"Clipped from {name} — fair-use highlight / review only.",
                "language": v_lang.get().strip() or "en", "caption_script": "latin", "enabled": True,
                "scoring_weights": {"anger": 0.1, "funny": 0.25, "emotional": 0.2, "shocking": 0.2,
                                    "excitement": 0.25, "swearing": 0.05},
            })
            save_config(cfg)
            self.log_event(f"Added channel {name} ({base})", "ok")
            dlg.destroy()
            self._reload_channels()

        row = tk.Frame(body, bg=C["card"])
        row.grid(row=5, column=0, columnspan=3, sticky="e", pady=(16, 0))
        Btn(row, "Cancel", dlg.destroy, "default").pack(side="right", padx=(6, 0))
        Btn(row, "Add channel", save, "primary").pack(side="right")
        dlg.grab_set()
        dlg.wait_visibility()
        dlg.geometry(f"+{self.winfo_rootx() + 300}+{self.winfo_rooty() + 160}")

    # ── settings ─────────────────────────────────────────────────────────────

    def save_settings_page(self) -> None:
        try:
            target = self._int(self.v_target, "Shorts per cycle", 1, 1000)
            max_videos = self._int(self.v_max_videos, "Videos per cycle", 1, 50)
            sleep = self._int(self.v_sleep, "Rest between cycles", 10, 86400)
            lookback = self._int(self.v_lookback, "Look-back", 1, 1000)
            min_score = self._int(self.v_min_score, "Minimum score", 0, 100)
            keep_top = self._int(self.v_keep_top, "Max Shorts per video", 1, 500)
            retention = self._int(self.v_retention, "Retention hours", 1, 10000)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        before = {k: self.settings[k] for k in ("auto_approve", "factory_target", "factory_max_videos",
                                                 "factory_sleep")}
        self.settings.update(
            auto_approve=bool(self.v_auto_approve.get()), factory_target=target, factory_max_videos=max_videos,
            factory_sleep=sleep, autostart_factory=bool(self.v_as_factory.get()),
            autostart_hub=bool(self.v_as_hub.get()), autostart_uploader=bool(self.v_as_uploader.get()),
            minimize_on_autostart=bool(self.v_as_min.get()), auto_restart=bool(self.v_auto_restart.get()),
        )
        save_settings(self.settings)
        try:
            cfg = load_config()
            cfg.setdefault("capture", {}).update(lookback_videos=lookback, download_format=self.v_format.get())
            cfg.setdefault("clipping", {}).update(min_viral_score=min_score, keep_top=keep_top)
            cfg.setdefault("retention", {})["raw_max_age_hours"] = retention
            save_config(cfg)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Could not save config.yaml:\n{exc}")
            return
        try:
            self._set_startup(bool(self.v_startup.get()))
        except OSError as exc:
            messagebox.showwarning(APP_NAME, f"Could not change Windows startup:\n{exc}")
        self.log_event("Settings saved", "ok")
        changed = any(self.settings[k] != v for k, v in before.items())
        if changed and self.procs().get("factory") and messagebox.askyesno(
                APP_NAME, "Settings saved.\n\nRestart the 24/7 factory now so the new factory settings apply?\n"
                          "(The video being clipped right now is dropped and picked up again later.)"):
            self.restart_service("factory")

    def _set_startup(self, on: bool) -> None:
        OLD_STARTUP_CMD.unlink(missing_ok=True)
        if not on:
            STARTUP_CMD.unlink(missing_ok=True)
            return
        if getattr(sys, "frozen", False):
            target = f'"{sys.executable}" --autostart'
        else:
            pyw = Path(sys.executable).with_name("pythonw.exe")
            target = f'"{pyw if pyw.exists() else sys.executable}" "{Path(__file__).resolve()}" --autostart'
        STARTUP_CMD.parent.mkdir(parents=True, exist_ok=True)
        STARTUP_CMD.write_text(f'@echo off\r\nstart "" {target}\r\n', encoding="utf-8")

    def clean_raw(self) -> None:
        hours = self.v_retention.get().strip() or "48"
        code = (
            "from pathlib import Path\n"
            "from speedclip.retention import cleanup_raw\n"
            f"print(cleanup_raw(Path(r'{ROOT}'), max_age_hours=float({float(hours)})))\n"
        )
        self.log_event(f"Deleting raw downloads older than {hours} h…")
        self.run_bg(lambda: run_snippet(code), "Raw cleanup finished: {result}")

    def copy_phone_link(self) -> None:
        link = f"http://{self.snapshot.get('ip') or lan_ip()}:{HUB_PORT}/approved"
        self.clipboard_clear()
        self.clipboard_append(link)
        self.log_event(f"Copied {link}", "ok")

    # ── logs ─────────────────────────────────────────────────────────────────

    def _current_log(self) -> Path:
        name = dict(LOG_CHOICES).get(self.log_choice.get(), LOG_CHOICES[0][1])
        return resolve_log(name)

    def _force_log_refresh(self) -> None:
        self._log_sig = None
        self._refresh_log()

    def _refresh_log(self) -> None:
        path = self._current_log()
        try:
            st = path.stat()
            sig = (str(path), st.st_size, st.st_mtime)
        except OSError:
            sig = (str(path), -1, 0)
        if sig == self._log_sig:
            return
        self._log_sig = sig
        text = tail_text(path, 200_000) if sig[1] >= 0 else f"(no log yet: {path.name})"
        self.log_info.config(text=f"{path.name} · {fmt_bytes(sig[1]) if sig[1] >= 0 else 'missing'}")
        at_bottom = self.log_text.yview()[1] > 0.98
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        for line in text.splitlines():
            tag: tuple[str, ...] = ()
            if "ERROR" in line or "Traceback" in line or "Exception" in line or "FAIL" in line:
                tag = ("error",)
            elif "WARNING" in line:
                tag = ("warn",)
            elif "approve →" in line or "DONE" in line or "Queued for review" in line:
                tag = ("good",)
            self.log_text.insert("end", line + "\n", tag)
        self.log_text.configure(state="disabled")
        if self.log_follow.get() or at_bottom:
            self.log_text.see("end")

    def _open_log_notepad(self) -> None:
        path = self._current_log()
        if path.exists():
            subprocess.Popen(["notepad.exe", str(path)])

    # ── lifecycle ────────────────────────────────────────────────────────────

    def _autostart(self) -> None:
        s = self.settings
        self.log_event("Windows sign-in: starting selected services")
        for key in ("hub", "factory", "uploader"):
            if s.get(f"autostart_{key}"):
                self.start_service(key)
        if s.get("minimize_on_autostart"):
            self.iconify()

    def _on_close(self) -> None:
        running = [s.title for s in SERVICES if self.procs().get(s.key)]
        if not running:
            self._quit()
            return
        dlg = tk.Toplevel(self)
        dlg.title(f"Close {APP_NAME}")
        dlg.configure(bg=C["card"])
        dlg.transient(self)
        dlg.resizable(False, False)
        body = tk.Frame(dlg, bg=C["card"], padx=26, pady=22)
        body.pack(fill="both", expand=True)
        label(body, "Jobs are still running", size=13, bold=True).pack(anchor="w")
        label(body, "\n".join(f"•  {t}" for t in running), size=10, justify="left").pack(anchor="w", pady=(8, 8))
        label(body, "Keep them running in the background (you can reopen this app any time), or stop "
                    "everything before closing?", muted=True, size=9, wraplength=420, justify="left").pack(anchor="w")
        status = label(body, "", muted=True, size=9)
        status.pack(anchor="w", pady=(8, 0))
        row = tk.Frame(body, bg=C["card"])
        row.pack(fill="x", pady=(14, 0))

        def stop_and_quit() -> None:
            status.config(text="Stopping everything…")
            for w in row.winfo_children():
                w.set_enabled(False)  # type: ignore[attr-defined]
            self.stop_everything(then=self._quit)

        Btn(row, "Cancel", dlg.destroy, "default").pack(side="right", padx=(6, 0))
        Btn(row, "Stop everything & exit", stop_and_quit, "danger").pack(side="right", padx=(6, 0))
        Btn(row, "Keep running & exit", self._quit, "primary").pack(side="right")
        dlg.grab_set()
        dlg.wait_visibility()
        dlg.geometry(f"+{self.winfo_rootx() + 380}+{self.winfo_rooty() + 220}")

    def _quit(self) -> None:
        self._closing = True
        self._wake.set()
        self.destroy()


def _single_instance() -> bool:
    if sys.platform != "win32":
        return True
    ctypes.windll.kernel32.CreateMutexW(None, False, "SplitPeakAutopilot_SingleInstance")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def _focus_existing() -> bool:
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, APP_NAME)
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    return True


def main() -> None:
    if sys.platform == "win32":
        if getattr(sys, "frozen", False):
            # The onefile bootloader points the DLL search path at its temp folder and child
            # processes inherit it; the uploader and factory then crash loading the wrong DLLs.
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SplitPeak.Autopilot")
        except Exception:
            pass
    if not _single_instance():
        if not _focus_existing():
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo(APP_NAME, f"{APP_NAME} is already open.")
            root.destroy()
        return
    app = App(autostart="--autostart" in sys.argv)
    app.mainloop()


if __name__ == "__main__":
    main()

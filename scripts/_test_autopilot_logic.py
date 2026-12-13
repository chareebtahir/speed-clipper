import sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "control_panel"))
import splitpeak_autopilot as ap  # noqa: E402

t = time.time()
s = ap.collect_stats()
print(f"collect_stats {time.time() - t:.2f}s")
for k in ("approved_total", "yt_scheduled", "tt_uploaded", "deleted", "need_yt", "need_tt", "left", "today",
          "yt_last", "uploader_line"):
    print(f"  {k}: {s[k]}")
print("  yt_failures", len(s["yt_failures"]), "tt_failures", len(s["tt_failures"]))
t = time.time()
s2 = ap.collect_stats()
print(f"collect_stats cached {time.time() - t:.2f}s")

procs = ap.scan_processes()
print("procs", {k: [p["pid"] for p in v] for k, v in procs.items()})
t = time.time()
for name, level, detail in ap.run_health_checks({"procs": procs}):
    print(f"  [{level:4}] {name}: {detail}")
print(f"health {time.time() - t:.1f}s")
print(ap.friendly_error("Studio UI helper returned no data: OutOfMemoryException"))
env = ap.child_env()
print("ffmpeg on child PATH:", bool(ap.shutil.which("ffmpeg", path=env["PATH"])))

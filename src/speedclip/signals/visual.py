"""Scene changes + optional YOLO motion/person spikes."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

log = logging.getLogger("speedclip.signals.visual")


def analyze_visual(
    media_path: str | Path,
    duration: float,
    window_seconds: float,
    hop_seconds: float,
    use_yolo: bool = False,
) -> dict[str, Any]:
    import numpy as np

    log.info("Visual analysis start (duration=%.0fs)", duration)
    # Long VODs: OpenCV seek/decode is too slow on CPU — keep visual weight via zeros
    # and rely on chat/audio/transcript (still combined downstream).
    # OpenCV seek/decode is too slow on CPU even for ~8–10 min VODs
    if duration > 240:
        log.info("Skipping dense visual for long VOD (%.0fs); using empty visual scores", duration)
        windows = []
        t = 0.0
        while t < duration:
            w_end = min(t + window_seconds, duration)
            windows.append(
                {
                    "start": t,
                    "end": w_end,
                    "scene_hits": 0,
                    "mean_motion": 0.0,
                    "yolo_hits": 0,
                    "peak_time": t,
                    "score": 0.0,
                }
            )
            t += hop_seconds
        return {"windows": windows, "scene_times": []}

    scene_times = detect_scene_changes(media_path)
    log.info("Scene changes: %d", len(scene_times))
    sample_every = 1.0
    motion = sample_frame_diff(media_path, sample_every=sample_every)
    log.info("Motion samples: %d", len(motion))
    yolo_spikes: list[float] = []
    if use_yolo:
        try:
            yolo_spikes = detect_yolo_activity(media_path)
        except Exception as e:
            log.warning("YOLO disabled after error: %s", e)

    windows = []
    t = 0.0
    while t < duration:
        w_end = min(t + window_seconds, duration)
        scene_hits = sum(1 for s in scene_times if t <= s < w_end)
        motion_vals = [m["diff"] for m in motion if t <= m["time"] < w_end]
        mean_motion = float(np.mean(motion_vals)) if motion_vals else 0.0
        yolo_hits = sum(1 for y in yolo_spikes if t <= y < w_end)
        peak_time = t
        if motion_vals:
            peak = max((m for m in motion if t <= m["time"] < w_end), key=lambda m: m["diff"])
            peak_time = float(peak["time"])
        windows.append(
            {
                "start": t,
                "end": w_end,
                "scene_hits": scene_hits,
                "mean_motion": mean_motion,
                "yolo_hits": yolo_hits,
                "peak_time": peak_time,
            }
        )
        t += hop_seconds

    motions = np.array([w["mean_motion"] for w in windows], dtype=float) if windows else np.array([0.0])
    mmax = float(motions.max()) if len(motions) else 1.0
    if mmax < 1e-9:
        mmax = 1.0
    for w in windows:
        scene_n = min(1.0, w["scene_hits"] / 3.0)
        motion_n = w["mean_motion"] / mmax
        yolo_n = min(1.0, w["yolo_hits"] / 3.0)
        w["score"] = float(0.40 * scene_n + 0.45 * motion_n + 0.15 * yolo_n)

    log.info("Visual windows scored: %d (scenes=%d)", len(windows), len(scene_times))
    return {"windows": windows, "scene_times": scene_times}


def detect_scene_changes(media_path: str | Path, max_duration_s: float = 900.0) -> list[float]:
    try:
        from scenedetect import SceneManager, open_video
        from scenedetect.detectors import ContentDetector
    except ImportError:
        log.warning("PySceneDetect not installed; skipping scene detection")
        return []

    video = open_video(str(media_path))
    # Long VODs: downscale + higher threshold to finish in reasonable time
    duration_hint = float(getattr(video, "duration", 0) or 0)
    if hasattr(video, "duration") and video.duration is not None:
        try:
            duration_hint = float(video.duration.get_seconds())
        except Exception:
            duration_hint = 0.0
    downscale = 2 if duration_hint and duration_hint > 600 else 1
    threshold = 30.0 if duration_hint and duration_hint > 600 else 27.0
    if duration_hint and duration_hint > max_duration_s:
        log.info(
            "Skipping full scene detect for long VOD (%.0fs > %.0fs); motion-only visual",
            duration_hint,
            max_duration_s,
        )
        return []

    sm = SceneManager()
    sm.add_detector(ContentDetector(threshold=threshold))
    sm.detect_scenes(video, show_progress=False)
    # Some PySceneDetect versions accept downscale via FrameTimecode path; ignore if unsupported
    scenes = sm.get_scene_list()
    times = []
    for start, _end in scenes[1:]:
        times.append(start.get_seconds())
    return times


def sample_frame_diff(media_path: str | Path, sample_every: float = 1.0) -> list[dict[str, float]]:
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(media_path))
    if not cap.isOpened():
        return []
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, int(fps * sample_every))
    prev = None
    out: list[dict[str, float]] = []
    # Seek by index instead of decoding every frame (critical for long VODs)
    for frame_i in range(0, max(frame_count, 1), step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_i)
        ret, frame = cap.read()
        if not ret:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, (160, 90))
        if prev is not None:
            diff = float(np.mean(cv2.absdiff(gray, prev)))
            out.append({"time": frame_i / fps, "diff": diff})
        prev = gray
    cap.release()
    return out


def detect_yolo_activity(media_path: str | Path, sample_every: float = 2.0) -> list[float]:
    """Return timestamps where person count jumps (optional ultralytics)."""
    from ultralytics import YOLO
    import cv2

    model = YOLO("yolov8n.pt")
    cap = cv2.VideoCapture(str(media_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, int(fps * sample_every))
    spikes: list[float] = []
    prev_count = 0
    frame_i = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_i % step == 0:
            res = model.predict(frame, verbose=False, classes=[0])  # person
            count = 0
            if res and res[0].boxes is not None:
                count = len(res[0].boxes)
            if abs(count - prev_count) >= 2 or count >= 4:
                spikes.append(frame_i / fps)
            prev_count = count
        frame_i += 1
    cap.release()
    return spikes

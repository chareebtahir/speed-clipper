"""Face-aware vertical reframing — MediaPipe (solutions or tasks) + blur/split layouts."""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("speedclip.edit.reframe")


def reframe_clip(
    in_path: Path,
    out_path: Path,
    layout: str = "blur_bg",
    target_size: tuple[int, int] = (1080, 1920),
) -> Path:
    """Reframe horizontal/square clip to 9:16 with face tracking or blur layout."""
    import os

    import cv2
    import numpy as np

    # Mass-render mode: pure ffmpeg blur fill (much faster than OpenCV Python loop)
    if os.environ.get("SPEEDCLIP_FAST_REFRAME", "").strip() in {"1", "true", "yes"}:
        log.info("FAST_REFRAME: ffmpeg blur/center 9:16")
        return _ffmpeg_blur_bg(in_path, out_path, target_size)

    detector = _build_face_detector()
    if detector is None:
        log.warning("No face detector available; using center crop / blur layout without faces")
        return _reframe_without_faces(in_path, out_path, layout, target_size)

    cap = cv2.VideoCapture(str(in_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {in_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    tw, th = target_size

    silent = out_path.with_suffix(".silent.mp4")
    writer = cv2.VideoWriter(
        str(silent),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (tw, th),
    )

    centers: list[tuple[float, float]] = []
    face_counts: list[int] = []
    frames: list[np.ndarray] = []

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
        count, cx, cy = detector(frame)
        face_counts.append(count)
        centers.append((cx if cx is not None else src_w / 2, cy if cy is not None else src_h / 2))
    cap.release()
    detector.close()

    avg_faces = float(np.mean(face_counts)) if face_counts else 0.0
    use_blur = layout == "blur_bg" and (avg_faces < 0.3 or src_w / max(1, src_h) > 1.6)
    use_split = layout == "split" or avg_faces >= 1.6

    smooth_cx, smooth_cy = src_w / 2, src_h / 2
    alpha = 0.18
    for i, frame in enumerate(frames):
        cx, cy = centers[i] if i < len(centers) else (src_w / 2, src_h / 2)
        smooth_cx = (1 - alpha) * smooth_cx + alpha * cx
        smooth_cy = (1 - alpha) * smooth_cy + alpha * cy
        if use_split and face_counts[i] >= 2:
            out = _split_layout(frame, tw, th)
        elif use_blur:
            out = _blur_bg_layout(frame, tw, th, smooth_cx, smooth_cy)
        else:
            out = _face_crop(frame, tw, th, smooth_cx, smooth_cy)
        writer.write(out)
    writer.release()
    _mux_audio(silent, in_path, out_path)
    silent.unlink(missing_ok=True)
    return out_path


class _FaceDetector:
    def __call__(self, frame) -> tuple[int, float | None, float | None]:
        raise NotImplementedError

    def close(self) -> None:
        pass


def _build_face_detector() -> _FaceDetector | None:
    # Fast local fallbacks first
    try:
        return _HaarFaceDetector()
    except Exception as e:
        log.debug("Haar face detector unavailable: %s", e)

    # Classic solutions API (older mediapipe wheels)
    try:
        import mediapipe as mp

        if hasattr(mp, "solutions"):
            return _SolutionsFaceDetector(mp)
    except Exception as e:
        log.debug("solutions face detector unavailable: %s", e)

    # New tasks API — only if model already cached (avoid blocking downloads mid-render)
    try:
        model_path = Path.home() / ".cache" / "speedclip" / "blaze_face_short_range.tflite"
        if model_path.exists() and model_path.stat().st_size > 1000:
            return _TasksFaceDetector()
        log.info(
            "MediaPipe face model not cached yet (%s). "
            "Using blur/center layout. Run scripts/fetch_face_model.py once to enable tracking.",
            model_path,
        )
    except Exception as e:
        log.warning("MediaPipe tasks face detector unavailable: %s", e)
    return None


class _SolutionsFaceDetector(_FaceDetector):
    def __init__(self, mp: Any):
        self._det = mp.solutions.face_detection.FaceDetection(
            model_selection=1, min_detection_confidence=0.5
        )

    def __call__(self, frame) -> tuple[int, float | None, float | None]:
        import cv2

        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = self._det.process(rgb)
        if not res.detections:
            return 0, None, None
        best = max(res.detections, key=lambda d: d.location_data.relative_bounding_box.width)
        box = best.location_data.relative_bounding_box
        cx = (box.xmin + box.width / 2) * w
        cy = (box.ymin + box.height / 2) * h
        return len(res.detections), float(cx), float(cy)

    def close(self) -> None:
        self._det.close()


class _TasksFaceDetector(_FaceDetector):
    """MediaPipe Tasks FaceDetector (downloads a small model once)."""

    def __init__(self):
        import urllib.request

        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        model_dir = Path.home() / ".cache" / "speedclip"
        model_dir.mkdir(parents=True, exist_ok=True)
        model_path = model_dir / "blaze_face_short_range.tflite"
        if not model_path.exists() or model_path.stat().st_size < 1000:
            url = (
                "https://storage.googleapis.com/mediapipe-models/face_detector/"
                "blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
            )
            log.info("Downloading MediaPipe face model…")
            urllib.request.urlretrieve(url, model_path)

        base = mp_python.BaseOptions(model_asset_path=str(model_path))
        options = vision.FaceDetectorOptions(
            base_options=base,
            min_detection_confidence=0.5,
        )
        self._det = vision.FaceDetector.create_from_options(options)
        self._Image = __import__("mediapipe").Image
        self._ImageFormat = __import__("mediapipe").ImageFormat

    def __call__(self, frame) -> tuple[int, float | None, float | None]:
        import cv2
        import numpy as np

        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = self._Image(image_format=self._ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._det.detect(mp_image)
        dets = result.detections or []
        if not dets:
            return 0, None, None
        best = max(
            dets,
            key=lambda d: (d.bounding_box.width if d.bounding_box else 0),
        )
        box = best.bounding_box
        cx = box.origin_x + box.width / 2
        cy = box.origin_y + box.height / 2
        return len(dets), float(cx), float(cy)

    def close(self) -> None:
        self._det.close()


class _HaarFaceDetector(_FaceDetector):
    def __init__(self):
        import cv2

        path = str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
        if not Path(path).exists():
            raise RuntimeError("Haar cascade XML missing")
        self._face = cv2.CascadeClassifier(path)
        if self._face.empty():
            raise RuntimeError("Haar cascade failed to load")

    def __call__(self, frame) -> tuple[int, float | None, float | None]:
        import cv2

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self._face.detectMultiScale(gray, 1.1, 4, minSize=(40, 40))
        if len(faces) == 0:
            return 0, None, None
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        return len(faces), float(x + w / 2), float(y + h / 2)


def _reframe_without_faces(
    in_path: Path,
    out_path: Path,
    layout: str,
    target_size: tuple[int, int],
) -> Path:
    import cv2
    import numpy as np

    tw, th = target_size
    cap = cv2.VideoCapture(str(in_path))
    if not cap.isOpened():
        return _center_crop_ffmpeg(in_path, out_path, target_size)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    silent = out_path.with_suffix(".silent.mp4")
    writer = cv2.VideoWriter(str(silent), cv2.VideoWriter_fourcc(*"mp4v"), fps, (tw, th))
    use_blur = layout == "blur_bg" and src_w / max(1, src_h) > 1.4
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if use_blur:
            writer.write(_blur_bg_layout(frame, tw, th, src_w / 2, src_h / 2))
        else:
            writer.write(_face_crop(frame, tw, th, src_w / 2, src_h / 2))
    cap.release()
    writer.release()
    _mux_audio(silent, in_path, out_path)
    silent.unlink(missing_ok=True)
    return out_path


def _face_crop(frame, tw, th, cx, cy):
    import cv2

    src_h, src_w = frame.shape[:2]
    target_ratio = tw / th
    if src_w / src_h > target_ratio:
        crop_h = src_h
        crop_w = int(crop_h * target_ratio)
    else:
        crop_w = src_w
        crop_h = int(crop_w / target_ratio)
    crop_w -= crop_w % 2
    crop_h -= crop_h % 2
    x0 = int(max(0, min(src_w - crop_w, cx - crop_w / 2)))
    y0 = int(max(0, min(src_h - crop_h, cy - crop_h / 2)))
    cropped = frame[y0 : y0 + crop_h, x0 : x0 + crop_w]
    return cv2.resize(cropped, (tw, th), interpolation=cv2.INTER_AREA)


def _blur_bg_layout(frame, tw, th, cx, cy):
    """Portrait subject over blurred full-frame background — good for gameplay."""
    import cv2

    bg = cv2.resize(frame, (tw, th))
    bg = cv2.GaussianBlur(bg, (51, 51), 0)
    fg = _face_crop(frame, int(tw * 0.92), int(th * 0.70), cx, cy)
    fh, fw = fg.shape[:2]
    y0 = (th - fh) // 2
    x0 = (tw - fw) // 2
    out = bg.copy()
    out[y0 : y0 + fh, x0 : x0 + fw] = fg
    return out


def _split_layout(frame, tw, th):
    """Simple top/bottom split of left/right halves for two-person scenes."""
    import cv2
    import numpy as np

    h, w = frame.shape[:2]
    left = frame[:, : w // 2]
    right = frame[:, w // 2 :]
    top = cv2.resize(left, (tw, th // 2))
    bot = cv2.resize(right, (tw, th - th // 2))
    return np.vstack([top, bot])


def _mux_audio(silent: Path, source: Path, out_path: Path) -> None:
    import subprocess

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(silent),
        "-i", str(source),
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k",
        "-map", "0:v:0", "-map", "1:a:0?",
        "-shortest",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)


def _center_crop_ffmpeg(in_path: Path, out_path: Path, target_size: tuple[int, int]) -> Path:
    import subprocess

    tw, th = target_size
    vf = f"crop=ih*{tw}/{th}:ih,scale={tw}:{th}"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(in_path),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    return out_path


def _ffmpeg_blur_bg(in_path: Path, out_path: Path, target_size: tuple[int, int]) -> Path:
    """Shorts-style blurred letterbox via ffmpeg filter_complex (fast CPU path)."""
    import subprocess

    tw, th = target_size
    fc = (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={tw}:{th}:force_original_aspect_ratio=increase,"
        f"crop={tw}:{th},gblur=sigma=18[back];"
        f"[fg]scale={tw}:{th}:force_original_aspect_ratio=decrease[fore];"
        f"[back][fore]overlay=(W-w)/2:(H-h)/2,format=yuv420p"
    )
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(in_path),
        "-filter_complex", fc,
        "-r", "30",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        str(out_path),
    ]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        log.warning("ffmpeg blur layout failed; falling back to center crop")
        return _center_crop_ffmpeg(in_path, out_path, target_size)
    return out_path

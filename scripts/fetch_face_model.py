"""Download MediaPipe BlazeFace model once for face-aware reframing."""
from __future__ import annotations

import urllib.request
from pathlib import Path

URL = (
    "https://storage.googleapis.com/mediapipe-models/face_detector/"
    "blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
)
DEST = Path.home() / ".cache" / "speedclip" / "blaze_face_short_range.tflite"


def main() -> int:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if DEST.exists() and DEST.stat().st_size > 1000:
        print("Already present:", DEST)
        return 0
    print("Downloading", URL)
    urllib.request.urlretrieve(URL, DEST)
    print("Saved", DEST, DEST.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

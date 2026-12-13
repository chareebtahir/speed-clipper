"""Smoke-test Speed Clipper hub endpoints."""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"


def get(path: str) -> tuple[int, bytes]:
    with urllib.request.urlopen(BASE + path, timeout=15) as r:
        return r.status, r.read()


def post(path: str, payload: dict) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        BASE + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            obj = json.loads(body)
        except json.JSONDecodeError:
            obj = {"error": body}
        return e.code, obj


def main() -> int:
    fails = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal fails
        if ok:
            print(f"PASS  {name}" + (f"  ({detail})" if detail else ""))
        else:
            fails += 1
            print(f"FAIL  {name}" + (f"  ({detail})" if detail else ""))

    code, body = get("/")
    check("GET / hub", code == 200 and b"Speed Clipper Hub" in body and b"Clip one YouTube URL" in body)

    code, body = get("/review")
    check("GET /review", code == 200 and b"Approve" in body)

    code, body = get("/api/status")
    st = json.loads(body.decode("utf-8"))
    check(
        "GET /api/status",
        code == 200 and all(k in st for k in ("review", "approved", "rejected", "pending", "by_channel", "jobs")),
        f"review={st.get('review')} approved={st.get('approved')}",
    )

    code, body = get("/api/clips")
    clips = json.loads(body.decode("utf-8"))
    check("GET /api/clips", code == 200 and "count" in clips and "clips" in clips, f"count={clips.get('count')}")

    if clips.get("clips"):
        item = clips["clips"][0]
        vurl = item.get("video_url") or ""
        if vurl.startswith("/"):
            code, _ = get(vurl)
            check("GET media sample", code in {200, 206}, vurl[:60])
        else:
            check("GET media sample", False, "missing video_url")

    code, obj = post("/api/action", {"action": "nope"})
    check("POST bad action", code >= 400 and "error" in obj)

    code, obj = post("/api/action", {"action": "open_approved"})
    check("POST open_approved", code == 200 and obj.get("ok") is True, obj.get("message", ""))

    code, obj = post("/api/action", {"action": "clip_url", "url": "not-a-url", "channel": "ishowspeed"})
    check("POST clip_url validates", code >= 400)

    print("---")
    print("FAILED" if fails else "ALL PASSED", f"({fails} failures)")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())

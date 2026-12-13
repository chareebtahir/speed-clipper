"""Queue window for posting Shorts to TikTok Studio (Chrome Profile 4)."""
from __future__ import annotations

import logging
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
for extra in (ROOT / "scripts", ROOT / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

try:
    import tiktok_ui_upload as tt  # noqa: E402
    import watch_studio_upload as studio  # noqa: E402
except Exception:
    import traceback

    (ROOT / "tiktok_uploader_crash.log").write_text(traceback.format_exc(), encoding="utf-8")
    raise

tt.ROOT = ROOT
tt.STATE_PATH = ROOT / "output" / "tiktok_state.json"
studio.ROOT = ROOT
studio.PS1 = ROOT / "scripts" / "studio_ui.ps1"

APPROVED = ROOT / "output" / "approved"
TREE_LIMIT = 120
LARGE_QUEUE = 400

BG = "#0c0e13"
CARD = "#161922"
LINE = "#2a3040"
TEXT = "#f4f6fb"
MUTED = "#8b93a7"
PINK = "#fe2c55"
CYAN = "#25f4ee"
GREEN = "#3dd68c"
AMBER = "#f5b942"
RED = "#ff5d73"


class QueueHandler(logging.Handler):
    def __init__(self, q: queue.Queue) -> None:
        super().__init__()
        self.q = q

    def emit(self, record: logging.LogRecord) -> None:
        self.q.put(self.format(record))


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Speed Clipper  ·  TikTok")
        self.geometry("920x680")
        self.minsize(800, 600)
        self.configure(bg=BG)

        self.items: list[Path] = []
        self.status_of: dict[str, str] = {}
        self.log_q: queue.Queue[str] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.stop_flag = threading.Event()
        self.session = {"total": 0, "uploaded": 0, "failed": 0, "left": 0}
        self._tree_start = 0
        self._scanning = False

        self._style_tree()
        self._build()

        handler = QueueHandler(self.log_q)
        handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
        log = logging.getLogger("speedclip.tiktok_ui")
        log.addHandler(handler)
        log.setLevel(logging.INFO)

        self._paint_stats("Ready — click Load approved")
        self._log("Queue not loaded yet (avoids freezing on thousands of files).")
        self.after(200, self._drain_log)

    def _style_tree(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Queue.Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=TEXT,
            borderwidth=0,
            rowheight=28,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Queue.Treeview.Heading",
            background="#1e2330",
            foreground=MUTED,
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Queue.Treeview", background=[("selected", "#2a3350")], foreground=[("selected", TEXT)])

    def _build(self) -> None:
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=22, pady=(18, 8))
        tk.Label(top, text="TikTok uploader", bg=BG, fg=TEXT, font=("Segoe UI", 22, "bold")).pack(anchor="w")
        tk.Label(
            top,
            text="Posts approved Shorts through TikTok Studio  ·  Chrome Profile 4",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(2, 0))

        stats = tk.Frame(self, bg=BG)
        stats.pack(fill="x", padx=22, pady=(10, 4))
        stats.columnconfigure(tuple(range(5)), weight=1, uniform="stat")
        self.cards: dict[str, tk.Label] = {}
        for col, (key, label) in enumerate(
            (
                ("total", "IN QUEUE"),
                ("uploaded", "UPLOADED"),
                ("left", "LEFT"),
                ("failed", "FAILED"),
                ("percent", "DONE"),
            )
        ):
            box = tk.Frame(stats, bg=CARD, highlightbackground=LINE, highlightthickness=1)
            box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 4, 0))
            tk.Label(box, text=label, bg=CARD, fg=MUTED, font=("Segoe UI", 7, "bold")).pack(anchor="w", padx=8, pady=(8, 0))
            value = tk.Label(box, text="0", bg=CARD, fg=TEXT, font=("Segoe UI", 17, "bold"))
            value.pack(anchor="w", padx=8, pady=(0, 8))
            self.cards[key] = value

        bar_wrap = tk.Frame(self, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar_wrap.pack(fill="x", padx=22, pady=8)
        head = tk.Frame(bar_wrap, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 6))
        self.now = tk.Label(head, text="Ready", bg=CARD, fg=TEXT, font=("Segoe UI", 11, "bold"))
        self.now.pack(side="left")
        self.pct_label = tk.Label(head, text="0%", bg=CARD, fg=CYAN, font=("Segoe UI", 11, "bold"))
        self.pct_label.pack(side="right")
        self.track = tk.Canvas(bar_wrap, height=10, bg="#232836", highlightthickness=0)
        self.track.pack(fill="x", padx=14, pady=(0, 12))
        self.track.bind("<Configure>", lambda _e: self._paint_bar())

        tools = tk.Frame(self, bg=BG)
        tools.pack(fill="x", padx=22, pady=(4, 6))
        self._btn(tools, "Load approved", self.load_approved).pack(side="left", padx=(0, 6))
        self._btn(tools, "Add videos", self.add_files).pack(side="left", padx=(0, 6))
        self._btn(tools, "Remove", self.remove_selected).pack(side="left")
        self.stop_btn = self._btn(tools, "Stop after current", self.request_stop, bg="#3a2430", fg=RED)
        self.stop_btn.pack(side="right")
        self.start_btn = self._btn(tools, "Start upload", self.start, bg=PINK)
        self.start_btn.pack(side="right", padx=(0, 8))

        cap = tk.Frame(self, bg=BG)
        cap.pack(fill="x", padx=22, pady=(0, 8))
        tk.Label(cap, text="Caption", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="left")
        self.caption = tk.Entry(
            cap, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat",
            highlightthickness=1, highlightbackground=LINE, highlightcolor=PINK, font=("Segoe UI", 10),
        )
        self.caption.pack(side="left", fill="x", expand=True, padx=(10, 0), ipady=6)

        self.queue_hint = tk.Label(self, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.queue_hint.pack(anchor="w", padx=22, pady=(0, 4))

        cols = ("file", "state")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", style="Queue.Treeview", selectmode="extended")
        self.tree.heading("file", text="VIDEO")
        self.tree.heading("state", text="STATUS")
        self.tree.column("file", width=640, anchor="w")
        self.tree.column("state", width=140, anchor="center")
        self.tree.tag_configure("queued", foreground=MUTED)
        self.tree.tag_configure("posting", foreground=CYAN)
        self.tree.tag_configure("done", foreground=GREEN)
        self.tree.tag_configure("failed", foreground=RED)
        self.tree.pack(fill="both", expand=True, padx=22, pady=(0, 8))

        self.log = tk.Text(
            self, height=7, bg="#090b10", fg="#c5cbe0", font=("Consolas", 9),
            relief="flat", state="disabled", padx=10, pady=8,
        )
        self.log.pack(fill="x", padx=22, pady=(0, 16))

    def _btn(self, parent: tk.Widget, text: str, cmd, bg: str = "#222838", fg: str = TEXT) -> tk.Button:
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=bg, activeforeground=fg, relief="flat",
            padx=14, pady=7, font=("Segoe UI", 10, "bold"), cursor="hand2",
        )

    def _already_uploaded(self) -> set[str]:
        return set(tt.load_state().get("uploaded") or [])

    def load_approved(self) -> None:
        if self._scanning:
            return
        if not APPROVED.exists():
            self._log("No output/approved folder yet")
            return
        self._scanning = True
        self.now.configure(text="Scanning approved folder…")

        def scan() -> tuple[list[Path], int]:
            done = self._already_uploaded()
            paths = sorted(APPROVED.rglob("*.mp4"))
            keep = [p for p in paths if p.stem not in done]
            return keep, len(paths) - len(keep)

        def finish(result: tuple[list[Path], int]) -> None:
            self._scanning = False
            items, skipped = result
            if not items:
                self._log("No new approved videos (all already in tiktok_state uploaded list).")
                self._paint_stats("Nothing new to upload")
                return
            if len(items) > LARGE_QUEUE:
                ok = messagebox.askyesno(
                    "Large queue",
                    f"Found {len(items)} videos to upload"
                    + (f" ({skipped} already posted, skipped)." if skipped else ".")
                    + "\n\nLoad this full queue?",
                )
                if not ok:
                    self._paint_stats("Load cancelled")
                    return
            self.items = items
            self.status_of = {str(p): "Queued" for p in self.items}
            self.session = {"total": len(self.items), "uploaded": 0, "failed": 0, "left": len(self.items)}
            self._refresh()
            self._paint_stats()
            msg = f"Loaded {len(self.items)} videos"
            if skipped:
                msg += f" · skipped {skipped} already uploaded"
            self._log(msg)

        def work() -> None:
            try:
                result = scan()
            except Exception as exc:
                self.after(0, lambda e=exc: self._scan_failed(e))
                return
            self.after(0, lambda r=result: finish(r))

        threading.Thread(target=work, daemon=True).start()

    def _scan_failed(self, exc: Exception) -> None:
        self._scanning = False
        self._log(f"Scan failed: {exc}")
        self._paint_stats("Scan failed")

    def add_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Videos to post",
            filetypes=[("Video", "*.mp4 *.mov *.webm"), ("All", "*.*")],
        )
        for p in paths:
            path = Path(p)
            if path not in self.items:
                self.items.append(path)
                self.status_of[str(path)] = "Queued"
        self.session["total"] = len(self.items)
        self.session["left"] = len(self.items) - self.session["uploaded"] - self.session["failed"]
        self._refresh()
        self._paint_stats()

    def remove_selected(self) -> None:
        for iid in reversed(self.tree.selection()):
            if "phantom" in self.tree.item(iid, "tags") or not str(iid).startswith("row"):
                continue
            idx = int(str(iid)[3:])
            if idx >= len(self.items):
                continue
            path = self.items.pop(idx)
            self.status_of.pop(str(path), None)
        self.session["total"] = len(self.items)
        done = self.session["uploaded"] + self.session["failed"]
        self.session["left"] = max(0, len(self.items) - done)
        self._refresh()
        self._paint_stats()

    def _tag_for(self, state: str) -> str:
        return {"Queued": "queued", "Posting": "posting", "Uploaded": "done", "Failed": "failed"}.get(state, "queued")

    def _refresh(self, focus_index: int | None = None) -> None:
        n = len(self.items)
        if n == 0:
            self.tree.delete(*self.tree.get_children())
            self.queue_hint.configure(text="")
            self._tree_start = 0
            return

        if n <= TREE_LIMIT:
            start = 0
            end = n
        else:
            anchor = 0 if focus_index is None else max(0, focus_index)
            start = max(0, min(anchor - 15, n - TREE_LIMIT))
            end = min(n, start + TREE_LIMIT)
            if end - start < TREE_LIMIT:
                start = max(0, end - TREE_LIMIT)
        self._tree_start = start

        self.tree.delete(*self.tree.get_children())
        if start > 0:
            self.tree.insert(
                "",
                "end",
                values=(f"… {start} earlier in queue", ""),
                tags=("phantom",),
            )
        for idx in range(start, end):
            p = self.items[idx]
            state = self.status_of.get(str(p), "Queued")
            self.tree.insert(
                "",
                "end",
                iid=f"row{idx}",
                values=(p.name, state),
                tags=(self._tag_for(state),),
            )
        tail = n - end
        if tail > 0:
            self.tree.insert("", "end", values=(f"… {tail} more in queue", ""), tags=("phantom",))
        self.tree.tag_configure("phantom", foreground="#5c6378")

        if focus_index is not None and start <= focus_index < end:
            self.tree.see(f"row{focus_index}")

        if n <= TREE_LIMIT:
            self.queue_hint.configure(text=f"Showing all {n} videos")
        else:
            self.queue_hint.configure(text=f"Showing {end - start} of {n} · scroll list follows current upload")

    def _set_row(self, index: int, state: str) -> None:
        if index < 0 or index >= len(self.items):
            return
        path = self.items[index]
        self.status_of[str(path)] = state
        iid = f"row{index}"
        if self._tree_start <= index < self._tree_start + TREE_LIMIT and self.tree.exists(iid):
            self.tree.item(iid, values=(path.name, state), tags=(self._tag_for(state),))
            self.tree.see(iid)
        else:
            self._refresh(focus_index=index)

    def _percent(self) -> int:
        total = self.session["total"]
        if total <= 0:
            return 0
        done = self.session["uploaded"] + self.session["failed"]
        return int(round(100 * done / total))

    def _paint_stats(self, current: str = "") -> None:
        pct = self._percent()
        colors = {
            "total": TEXT,
            "uploaded": GREEN,
            "left": AMBER,
            "failed": RED if self.session["failed"] else TEXT,
            "percent": CYAN,
        }
        values = {
            "total": str(self.session["total"]),
            "uploaded": str(self.session["uploaded"]),
            "left": str(self.session["left"]),
            "failed": str(self.session["failed"]),
            "percent": f"{pct}%",
        }
        for key, label in self.cards.items():
            label.configure(text=values[key], fg=colors[key])
        self.pct_label.configure(text=f"{pct}%")
        if current:
            self.now.configure(text=current)
        self._paint_bar()

    def _paint_bar(self) -> None:
        self.track.delete("all")
        w = max(self.track.winfo_width(), 10)
        h = 10
        self.track.create_rectangle(0, 0, w, h, fill="#232836", outline="")
        fill = int(w * self._percent() / 100)
        if fill > 0:
            self.track.create_rectangle(0, 0, fill, h, fill=PINK, outline="")

    def _log(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _drain_log(self) -> None:
        while True:
            try:
                self._log(self.log_q.get_nowait())
            except queue.Empty:
                break
        self.after(200, self._drain_log)

    def request_stop(self) -> None:
        self.stop_flag.set()
        self.now.configure(text="Stopping after the current video")

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        if not self.items:
            messagebox.showinfo("TikTok uploader", "Add at least one video.")
            return
        caption = self.caption.get().strip()
        batch = list(self.items)
        for p in batch:
            self.status_of[str(p)] = "Queued"
        self.session = {"total": len(batch), "uploaded": 0, "failed": 0, "left": len(batch)}
        self._refresh(focus_index=0)
        self._paint_stats("Starting…")
        self.stop_flag.clear()
        self.start_btn.configure(state="disabled")
        self.worker = threading.Thread(target=self._run, args=(batch, caption), daemon=True)
        self.worker.start()

    def _apply(self, index: int, state: str, current: str) -> None:
        if state == "Uploaded":
            self.session["uploaded"] += 1
            self.session["left"] = max(0, self.session["left"] - 1)
        elif state == "Failed":
            self.session["failed"] += 1
            self.session["left"] = max(0, self.session["left"] - 1)
        self._set_row(index, state)
        self._paint_stats(current)

    def _run(self, batch: list[Path], caption: str) -> None:
        for i, video in enumerate(batch):
            if self.stop_flag.is_set():
                self.log_q.put("Stopped before the next video.")
                break
            vname = video.name
            self.after(0, lambda n=i, nm=vname: self._apply(n, "Posting", f"Uploading  {nm}"))
            clip = {
                "clip_id": video.stem,
                "video": str(video),
                "title": caption or video.stem.replace("_", " "),
                "tags": [],
            }
            try:
                tt.upload_one_tiktok(clip)
                tt.mark_tiktok_ok(clip["clip_id"])
                self.log_q.put(f"Uploaded  {vname}")
                self.after(0, lambda n=i, nm=vname: self._apply(n, "Uploaded", f"Uploaded  {nm}"))
            except Exception as exc:
                tt.mark_tiktok_fail(clip["clip_id"], str(exc))
                self.log_q.put(f"Failed  {vname}: {exc}")
                err = str(exc)
                self.after(0, lambda n=i, nm=vname, e=err: self._apply(n, "Failed", f"Failed  {nm}"))
        self.after(0, self._finished)

    def _finished(self) -> None:
        self.start_btn.configure(state="normal")
        pct = self._percent()
        self._paint_stats(
            f"Finished  ·  {self.session['uploaded']} uploaded, {self.session['left']} left  ·  {pct}%"
        )


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    App().mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback

        (ROOT / "tiktok_uploader_crash.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise

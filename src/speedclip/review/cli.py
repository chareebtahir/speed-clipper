"""Interactive review CLI — score, reason, risk flags, titles; approve/reject."""
from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from ..config import load_config, project_root
from ..risk import PLATFORM_WARNING, summarize_flags, warning_text
from .queue import decide, list_pending

console = Console()


def run_review_session() -> None:
    cfg = load_config()
    root = project_root()
    review_root = root / "output" / "review"
    approved = root / "output" / "approved"
    rejected = root / "output" / "rejected"
    approved.mkdir(parents=True, exist_ok=True)
    rejected.mkdir(parents=True, exist_ok=True)

    pending = list_pending(review_root)
    if not pending:
        console.print("[yellow]No clips pending review.[/yellow]")
        return

    warn = warning_text(cfg)
    console.print(f"[bold]Review queue:[/bold] {len(pending)} clip(s)\n")
    if warn:
        console.print(f"[red]{warn}[/red]\n")

    for i, item in enumerate(pending, 1):
        titles = (item.get("packaging") or {}).get("title_options") or []
        flags = summarize_flags(item)
        table = Table(show_header=False, box=None)
        table.add_row("Score", str(item.get("viral_score", "?")))
        table.add_row("Type", str(item.get("moment_type", "?")))
        table.add_row("Reason", str(item.get("pick_reason", "")))
        table.add_row("Hook", str(item.get("hook_on_screen", "")))
        table.add_row("Preview", str(item.get("clip_path", "")))
        table.add_row("Thumb", str(item.get("thumb_path", "")))
        table.add_row("Live", "yes" if item.get("live") else "no")
        if flags:
            table.add_row("RISK FLAGS", ", ".join(flags))
            table.add_row("Warning", PLATFORM_WARNING)
        else:
            table.add_row("RISK FLAGS", "none")
        table.add_row("Signals", json.dumps(item.get("signal_scores") or {}, indent=0))
        for ti, t in enumerate(titles):
            table.add_row(f"Title {ti}", t)
        style = "red" if flags else "cyan"
        console.print(Panel(table, title=f"[{i}/{len(pending)}] {item.get('clip_id', '')}", border_style=style))

        action = Prompt.ask(
            "Decision",
            choices=["a", "r", "s", "q"],
            default="s",
        )
        if action == "q":
            break
        if action == "s":
            continue
        title_idx = 0
        if action == "a" and titles:
            title_idx = int(
                Prompt.ask("Title option index", default="0", choices=[str(x) for x in range(len(titles))])
            )
        decide(
            Path(item["_meta_path"]),
            "approve" if action == "a" else "reject",
            title_index=title_idx if action == "a" else None,
            approved_dir=approved,
            rejected_dir=rejected,
        )
        console.print("[green]Saved.[/green]\n" if action == "a" else "[red]Rejected.[/red]\n")


if __name__ == "__main__":
    run_review_session()

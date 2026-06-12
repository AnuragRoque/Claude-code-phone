#!/usr/bin/env python3
"""worklog — git-backed work journal for remote workers"""

import json
import sys
from datetime import datetime, date, timedelta
from pathlib import Path

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    HAS_RICH = True
except ImportError:
    HAS_RICH = False

ROOT = Path(__file__).parent
LOGS_DIR = ROOT / "logs"
STATE_FILE = ROOT / ".worklog_state.json"

console = Console() if HAS_RICH else None


# ── Storage helpers ──────────────────────────────────────────────────────────

def today_file():
    LOGS_DIR.mkdir(exist_ok=True)
    return LOGS_DIR / f"{date.today().isoformat()}.json"

def load_sessions(path=None):
    f = path or today_file()
    return json.loads(f.read_text()) if f.exists() else []

def save_sessions(sessions):
    today_file().write_text(json.dumps(sessions, indent=2))

def load_state():
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else None

def save_state(state):
    if state is None:
        STATE_FILE.unlink(missing_ok=True)
    else:
        STATE_FILE.write_text(json.dumps(state))


# ── Formatting ───────────────────────────────────────────────────────────────

def fmt(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}h {m}m" if h else f"{m}m {s}s"


# ── Commands ─────────────────────────────────────────────────────────────────

def cmd_start(task):
    state = load_state()
    if state:
        _print(f"[yellow]Already tracking:[/] {state['task']}")
        _print("Run [bold]worklog stop[/] first.")
        return

    save_state({"task": task, "started": datetime.now().isoformat()})
    _panel(f"[green]Started:[/] {task}\n[dim]Run [bold]worklog stop[/] when done[/]", color="green")


def cmd_stop():
    state = load_state()
    if not state:
        _print("[red]No active session.[/] Run [bold]worklog start <task>[/] first.")
        return

    ended = datetime.now()
    started = datetime.fromisoformat(state["started"])
    duration = int((ended - started).total_seconds())

    session = {
        "task": state["task"],
        "started": state["started"],
        "ended": ended.isoformat(),
        "duration_seconds": duration,
    }
    sessions = load_sessions()
    sessions.append(session)
    save_sessions(sessions)
    save_state(None)

    _panel(f"[green]Done:[/] {session['task']}\n[dim]Duration:[/] [bold]{fmt(duration)}[/]", color="blue")


def cmd_today():
    sessions = load_sessions()
    state = load_state()

    if not sessions and not state:
        _print("[dim]No sessions today. Run [bold]worklog start <task>[/] to begin.[/]")
        return

    if HAS_RICH:
        table = Table(
            title=f"Work Log — {date.today().strftime('%A, %B %d')}",
            header_style="bold cyan",
        )
        table.add_column("Time", style="dim", width=6)
        table.add_column("Task", min_width=32)
        table.add_column("Duration", justify="right", style="green")
        table.add_column("", width=2)

        total = 0
        for s in sessions:
            t = datetime.fromisoformat(s["started"]).strftime("%H:%M")
            total += s["duration_seconds"]
            table.add_row(t, s["task"], fmt(s["duration_seconds"]), "✓")

        if state:
            elapsed = int((datetime.now() - datetime.fromisoformat(state["started"])).total_seconds())
            t = datetime.fromisoformat(state["started"]).strftime("%H:%M")
            table.add_row(t, f"[yellow]{state['task']}[/]", f"[yellow]{fmt(elapsed)}...[/]", "[yellow]▶[/]")
            total += elapsed

        console.print(table)
        console.print(f"\n[dim]Total:[/] [bold]{fmt(total)}[/]")
    else:
        for s in sessions:
            t = datetime.fromisoformat(s["started"]).strftime("%H:%M")
            print(f"{t}  {s['task']}  {fmt(s['duration_seconds'])}")
        if state:
            elapsed = int((datetime.now() - datetime.fromisoformat(state["started"])).total_seconds())
            print(f"▶  {state['task']}  {fmt(elapsed)}...")


def cmd_standup():
    today = load_sessions()
    state = load_state()
    yesterday_file = LOGS_DIR / f"{(date.today() - timedelta(days=1)).isoformat()}.json"
    yesterday = load_sessions(yesterday_file)

    if HAS_RICH:
        console.print(Panel.fit("[bold cyan]Daily Standup[/]"))

        def section(title, sessions, active=None):
            if not sessions and not active:
                console.print(f"\n[bold]{title}:[/] [dim]Nothing logged[/]")
                return
            console.print(f"\n[bold]{title}:[/]")
            for s in sessions:
                console.print(f"  • {s['task']} [dim]({fmt(s['duration_seconds'])})[/]")
            if active:
                elapsed = int((datetime.now() - datetime.fromisoformat(active["started"])).total_seconds())
                console.print(f"  • {active['task']} [yellow](in progress — {fmt(elapsed)})[/]")

        section("Yesterday", yesterday)
        section("Today", today, state)
        console.print(f"\n[bold]Blockers:[/] [dim]None[/]\n")
    else:
        print("Yesterday:", ", ".join(s["task"] for s in yesterday) or "Nothing")
        print("Today:", ", ".join(s["task"] for s in today) or "Nothing")
        print("Blockers: None")


def cmd_log():
    if not LOGS_DIR.exists():
        _print("[dim]No logs yet.[/]")
        return

    files = sorted(LOGS_DIR.glob("*.json"), reverse=True)[:7]
    if not files:
        _print("[dim]No logs yet.[/]")
        return

    if HAS_RICH:
        table = Table(title="Recent Work", header_style="bold cyan", show_lines=True)
        table.add_column("Day", style="bold", min_width=16)
        table.add_column("Sessions", min_width=10, justify="center")
        table.add_column("Total", justify="right", style="green")
        table.add_column("Tasks")

        for f in files:
            d = date.fromisoformat(f.stem)
            sessions = json.loads(f.read_text())
            total = sum(s["duration_seconds"] for s in sessions)
            label = "[yellow]Today[/]" if d == date.today() else d.strftime("%a %b %d")
            tasks = ", ".join(s["task"] for s in sessions) or "—"
            table.add_row(label, str(len(sessions)), fmt(total), tasks)

        console.print(table)
    else:
        for f in files:
            sessions = json.loads(f.read_text())
            total = sum(s["duration_seconds"] for s in sessions)
            print(f"{f.stem}  {fmt(total)}  {', '.join(s['task'] for s in sessions)}")


def cmd_status():
    state = load_state()
    if state:
        elapsed = int((datetime.now() - datetime.fromisoformat(state["started"])).total_seconds())
        _panel(f"[yellow]▶ Active:[/] {state['task']}\n[dim]Elapsed:[/] [bold]{fmt(elapsed)}[/]", color="yellow")
    else:
        _print("[dim]No active session.[/]")


# ── Output helpers ───────────────────────────────────────────────────────────

def _print(msg):
    if HAS_RICH:
        console.print(msg)
    else:
        print(msg)

def _panel(msg, color="cyan"):
    if HAS_RICH:
        console.print(Panel(msg, title="[bold]worklog[/]", border_style=color))
    else:
        print(msg)


# ── Entry point ──────────────────────────────────────────────────────────────

HELP = [
    ("start <task>", "begin a work session"),
    ("stop / done",  "end the current session"),
    ("status",       "show active session"),
    ("today",        "show today's sessions and total time"),
    ("standup",      "generate daily standup summary"),
    ("log",          "show last 7 days"),
]

def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "help"

    if cmd in ("-h", "--help", "help"):
        if HAS_RICH:
            rows = "\n".join(
                f"  [green]{c:<18}[/][dim]{d}[/]" for c, d in HELP
            )
            console.print(Panel(rows, title="[bold]worklog[/] — git-backed work journal", border_style="cyan"))
        else:
            print("worklog — git-backed work journal")
            for c, d in HELP:
                print(f"  {c:<18} {d}")
        return

    dispatch = {
        "start":   lambda: cmd_start(" ".join(args[1:])) if len(args) > 1 else _print("[red]Usage:[/] worklog start <task>"),
        "stop":    cmd_stop,
        "done":    cmd_stop,
        "status":  cmd_status,
        "today":   cmd_today,
        "standup": cmd_standup,
        "log":     cmd_log,
    }

    if cmd not in dispatch:
        _print(f"[red]Unknown command:[/] {cmd}. Run [bold]worklog help[/].")
        return

    dispatch[cmd]()


if __name__ == "__main__":
    main()

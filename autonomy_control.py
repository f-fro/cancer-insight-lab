#!/usr/bin/env python3
import argparse
import json
import os
import signal
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PID_FILE = ROOT / ".watchtower.pid"
LOG_FILE = ROOT / ".watchtower.log"
STOP_FILE = ROOT / ".watchtower.stop"
DISCOVERY_LEDGER = Path(os.getenv("CIL_DISCOVERY_LEDGER_PATH", str(ROOT / "discovery-ledger.jsonl")))
BREAKTHROUGH_LEDGER = Path(os.getenv("CIL_BREAKTHROUGH_LEDGER_PATH", str(ROOT / "breakthrough-ledger.jsonl")))

FAST_DEFAULTS = {
    "CIL_WATCHTOWER_INTERVAL_MIN": "10",
    "CIL_MAX_INTERESTING_PER_CYCLE": "5",
    "CIL_WATCHTOWER_MAX_CYCLES": "0",
    "CIL_MAX_TOTAL_RUNTIME_MIN": "0",
}


def is_pid_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def get_running_pid() -> int | None:
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except ValueError:
        return None
    if is_pid_running(pid):
        return pid
    try:
        PID_FILE.unlink()
    except FileNotFoundError:
        pass
    return None


def count_jsonl_rows(path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                count += 1
    return count


def load_recent_events(path: Path, hours: float) -> list[dict]:
    if not path.exists():
        return []
    now = datetime.now()
    cutoff = now - timedelta(hours=max(0.0, hours))
    events = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = obj.get("timestamp")
            if not ts:
                continue
            try:
                event_time = datetime.fromisoformat(ts)
            except ValueError:
                continue
            if event_time >= cutoff:
                events.append(obj)
    return events


def start_watchtower(fast: bool = False, workday_hours: float | None = None) -> int:
    running_pid = get_running_pid()
    if running_pid:
        print(f"✅ Watchtower already running (PID {running_pid}).")
        return 0

    env = os.environ.copy()
    env["CIL_WATCHTOWER_STOP_FILE"] = str(STOP_FILE)
    if fast:
        env.update(FAST_DEFAULTS)
    if workday_hours is not None:
        env["CIL_MAX_TOTAL_RUNTIME_MIN"] = str(max(1, int(workday_hours * 60)))

    if STOP_FILE.exists():
        STOP_FILE.unlink()

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as log_handle:
        proc = subprocess.Popen(
            [sys.executable, "watchtower.py", "--loop"],
            cwd=str(ROOT),
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            env=env,
            start_new_session=True,
        )

    PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    print(f"🚀 Started watchtower loop (PID {proc.pid}).")
    print(f"📝 Log file: {LOG_FILE}")
    if fast:
        print("⚡ Fast mode enabled with env defaults:")
        for key, value in FAST_DEFAULTS.items():
            print(f"   - {key}={value}")
    if workday_hours is not None:
        print(f"🕒 Workday mode: auto-stop after ~{workday_hours:g}h.")
    return 0


def stop_watchtower() -> int:
    pid = get_running_pid()
    STOP_FILE.write_text("stop\n", encoding="utf-8")
    if not pid:
        print("ℹ️ Watchtower is not running; stop signal file created.")
        return 0

    try:
        os.kill(pid, signal.SIGTERM)
        print(f"🛑 Sent SIGTERM to watchtower process (PID {pid}).")
    except ProcessLookupError:
        print("ℹ️ Process no longer exists; cleaned up PID state.")
    try:
        PID_FILE.unlink()
    except FileNotFoundError:
        pass
    return 0


def status_watchtower() -> int:
    pid = get_running_pid()
    print("=== Autonomy Control Status ===")
    print(f"Running: {'yes' if pid else 'no'}")
    print(f"PID: {pid if pid else '-'}")
    print(f"PID file: {PID_FILE}")
    print(f"Stop file: {STOP_FILE} ({'present' if STOP_FILE.exists() else 'absent'})")
    print(f"Log file: {LOG_FILE} ({'present' if LOG_FILE.exists() else 'absent'})")

    discovery_count = count_jsonl_rows(DISCOVERY_LEDGER)
    breakthrough_count = count_jsonl_rows(BREAKTHROUGH_LEDGER)
    print(f"Discoveries logged: {discovery_count}")
    print(f"Breakthroughs logged: {breakthrough_count}")
    return 0


def report_watchtower(hours: float = 12.0, max_items: int = 5) -> int:
    discoveries = load_recent_events(DISCOVERY_LEDGER, hours)
    breakthroughs = load_recent_events(BREAKTHROUGH_LEDGER, hours)

    print(f"=== Lab Report (last {hours:g}h) ===")
    print(f"Discoveries: {len(discoveries)}")
    print(f"Breakthroughs: {len(breakthroughs)}")

    if discoveries:
        status_counts: dict[str, int] = {}
        for item in discoveries:
            status = str(item.get("status", "unknown"))
            status_counts[status] = status_counts.get(status, 0) + 1
        print("Status breakdown:")
        for key in sorted(status_counts.keys()):
            print(f"- {key}: {status_counts[key]}")

    if breakthroughs:
        print(f"Top breakthroughs (up to {max_items}):")
        ranked = sorted(
            breakthroughs,
            key=lambda x: float((x.get("scores") or {}).get("total", 0.0)),
            reverse=True,
        )
        for idx, item in enumerate(ranked[:max(1, max_items)], start=1):
            total = float((item.get("scores") or {}).get("total", 0.0))
            conf = float(item.get("confidence", 0.0))
            question = str(item.get("question", "-")).strip()
            hypothesis = str(item.get("refined_hypothesis", "-")).strip()
            print(f"{idx}. score={total:.3f} conf={conf:.2f} | {question[:80]}")
            print(f"   ↳ {hypothesis[:140]}")
    else:
        print("No breakthroughs in selected window yet.")

    print(f"\nLedgers: {DISCOVERY_LEDGER} | {BREAKTHROUGH_LEDGER}")
    return 0


def run_once() -> int:
    print("▶️ Running one watchtower cycle...", flush=True)
    env = os.environ.copy()
    env["CIL_WATCHTOWER_STOP_FILE"] = str(STOP_FILE)
    result = subprocess.run([sys.executable, "watchtower.py"], cwd=str(ROOT), env=env, check=False)
    return result.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Control watchtower autonomous loop.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    start_parser = subparsers.add_parser("start", help="Start watchtower continuous mode in the background.")
    start_parser.add_argument("--fast", action="store_true", help="Apply aggressive defaults for faster discovery cadence.")
    start_parser.add_argument("--workday-hours", type=float, default=None, help="Auto-stop after N hours (phone-friendly day run).")

    subparsers.add_parser("stop", help="Request graceful stop and send SIGTERM to watchtower loop.")
    subparsers.add_parser("status", help="Show watchtower process status and ledger counters.")
    subparsers.add_parser("once", help="Run a single watchtower cycle now.")

    report_parser = subparsers.add_parser("report", help="Show discoveries/breakthroughs summary for recent hours.")
    report_parser.add_argument("--hours", type=float, default=12.0, help="Lookback window in hours.")
    report_parser.add_argument("--max-items", type=int, default=5, help="Max breakthroughs to display.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "start":
        return start_watchtower(fast=args.fast, workday_hours=args.workday_hours)
    if args.command == "stop":
        return stop_watchtower()
    if args.command == "status":
        return status_watchtower()
    if args.command == "once":
        return run_once()
    if args.command == "report":
        return report_watchtower(hours=args.hours, max_items=args.max_items)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Discover interactive Hermes conversations from local, read-only WSL records."""
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(os.environ.get("HERMES_PET_HOME", Path.home() / ".hermes"))
SESSION_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def read_record(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def live_sessions():
    homes = {"default": ROOT}
    homes.update({p.name: p for p in (ROOT / "profiles").glob("*") if p.is_dir()})
    sessions = set()
    for profile, home in homes.items():
        registry = read_record(home / "runtime/active_sessions.json")
        for entry in registry.get("entries", []):
            if entry.get("surface") not in ("cli", "tui"):
                continue
            pid = entry.get("pid")
            sid = entry.get("session_id", "")
            if isinstance(pid, int) and SESSION_ID.fullmatch(sid or ""):
                try:
                    stat = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
                    if stat[0] == "Z" or not Path(f"/proc/{pid}").stat().st_uid == os.getuid():
                        continue
                    started = entry.get("process_start_time")
                    if started:
                        with open("/proc/stat") as f:
                            boot = next(int(line.split()[1]) for line in f if line.startswith("btime "))
                        if abs(boot + int(stat[19]) / os.sysconf("SC_CLK_TCK") - started) > 2:
                            continue
                    sessions.add((profile, sid))
                except (OSError, ValueError, IndexError):
                    continue

    # Gateway CLI records its real session ID per terminal, including before its first turn.
    # Require a matching live Hermes terminal AND its open profile database.
    databases = {str(home / "state.db"): profile for profile, home in homes.items()}
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid != os.getuid() or (proc / "comm").read_text().strip() != "hermes":
                continue
            tty = os.readlink(proc / "fd/0")
            if not re.fullmatch(r"/dev/pts/\d+", tty):
                continue
            profiles = set()
            for fd in (proc / "fd").iterdir():
                try:
                    profile = databases.get(os.readlink(fd))
                except FileNotFoundError:
                    continue
                if profile:
                    profiles.add(profile)
            for profile in profiles:
                path = homes[profile] / "terminal-sessions" / ("tty-" + tty.strip("/").replace("/", "-"))
                crumb = read_record(path)
                sid = crumb.get("session_id", "")
                if SESSION_ID.fullmatch(sid) and crumb.get("ts", 0) >= proc.stat().st_ctime - 1:
                    sessions.add((profile, sid))
        except (OSError, ValueError):
            continue
    return sorted(sessions)


def profile_home(profile):
    """Home directory of a profile: '' / 'default' -> ROOT, else ROOT/profiles/<name>."""
    if profile in ("", "default"):
        return ROOT
    path = ROOT / "profiles" / profile
    return path if path.is_dir() else ROOT


def session_tag(profile, sid):
    return hashlib.sha256((profile + "/" + sid).encode()).hexdigest()[:8].upper()

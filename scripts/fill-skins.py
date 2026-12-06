#!/usr/bin/env python3
"""Bring the local Windows skin pool up to a requested size."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("HERMES_PET_WIN_DIR", "/mnt/c/Users/dmytr/hermes-pet"))
# Reuse the Hermes environment: its gallery fetcher imports the runtime's HTTP and YAML libraries.
if sys.prefix == sys.base_prefix:
    runtime = Path.home() / ".hermes/hermes-agent/venv/bin/python3"
    if not runtime.is_file():
        raise SystemExit("Hermes runtime Python is unavailable")
    os.execv(runtime, [str(runtime), __file__, *sys.argv[1:]])
sys.path.insert(0, str(Path.home() / ".hermes/hermes-agent"))
from agent.pet.manifest import fetch_manifest
from agent.pet.store import install_pet, PetStoreError
from agent.pet.manifest import ManifestError
SLICER = Path(__file__).resolve().parents[1] / "src/slice_pet.py"
PREFERRED = ["orbitron", "dalek", "homelander", "mecha-xiaobai", "lulu-capybara-2", "jill-stingray"]
ROWS = {"idle", "rright", "rleft", "running", "waiting", "review", "failed", "waving", "jumping"}


def complete(folder):
    return ROWS <= {p.stem.rpartition("_")[0] for p in (folder / "frames").glob("*_*.png")}


def fill(target):
    pets = ROOT / "pets"
    pets.mkdir(parents=True, exist_ok=True)
    ready = {p.name for p in pets.iterdir() if complete(p)}
    if len(ready) >= target:
        return
    local = Path.home() / ".hermes/pets"
    def candidates():
        yield from PREFERRED
        yield from sorted(p.name for p in local.glob("*") if p.is_dir())
        yield from (entry.slug for entry in fetch_manifest())
    python = os.environ.get("HERMES_PET_PY", sys.executable)
    if subprocess.run([python, "-c", "import PIL"], capture_output=True).returncode:
        python = str(next((Path.home()/".hermes/installs").glob("*/environments/*/venv/bin/python3")))
    attempts = 0
    seen = set()
    for slug in candidates():
        if slug in seen:
            continue
        seen.add(slug)
        if slug in ready or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", slug):
            continue
        dest = pets / slug
        if dest.exists():
            continue
        try:
            if not (local / slug / "spritesheet.webp").is_file():
                install_pet(slug)
            with tempfile.TemporaryDirectory(dir=ROOT, prefix=".skin-build-") as stage:
                subprocess.run([python, str(SLICER), slug], check=True, timeout=120,
                               env={**os.environ, "HERMES_PET_WIN_DIR": stage})
                built = Path(stage, "pets", slug)
                if not complete(built):
                    raise ValueError(f"{slug}: missing animation rows")
                built.rename(dest)
            ready.add(slug)
            if len(ready) >= target:
                return
        except (ValueError, OSError, subprocess.SubprocessError, ManifestError, PetStoreError) as error:
            print(error, file=sys.stderr)
            attempts += 1
            if attempts >= 5:
                break
    raise SystemExit("Unable to fill the skin pool")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("count", type=int)
    args = parser.parse_args()
    with (ROOT / ".skin-pool.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        fill(args.count)

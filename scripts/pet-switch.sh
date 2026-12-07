#!/usr/bin/env bash
# Switch the Windows desktop pet to another petdex character.
# Usage: pet-switch.sh <slug>            e.g. pet-switch.sh orbitron
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
slug="${1:?usage: pet-switch.sh <slug>}"

if [ ! -f "$HOME/.hermes/pets/$slug/spritesheet.webp" ]; then
  hermes pets install "$slug"
fi

PY="${HERMES_PET_PY:-python3}"
# default PIL-capable python: Hermes runtime venv if discoverable
if ! "$PY" -c "import PIL" 2>/dev/null; then
  PY="$(ls -d "$HOME"/.hermes/installs/*/environments/*/venv/bin/python3 2>/dev/null | head -1)"
  : "${PY:?no python with PIL found}"
fi
PET_ROOT="${HERMES_PET_WIN_DIR:-/mnt/c/Users/dmytr/hermes-pet}"

# 1. slice into per-character folder (original + frames + compare.png)
"$PY" "$HERE/../src/slice_pet.py" "$slug"

# 2. make this character active: pet.py renders from assets/, so drop the
#    previous pet's frames first, then copy the new character's frames in.
rm -f "$PET_ROOT"/assets/*.png
cp "$PET_ROOT/pets/$slug"/frames/*.png "$PET_ROOT/assets/"
printf '%s\n' "$slug" > "$PET_ROOT/primary-skin.txt"
echo "active frames -> $PET_ROOT/assets"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(wslpath -w "$PET_ROOT/kill-pet.ps1")" >/dev/null 2>&1 || true
sleep 1
powershell.exe -NoProfile -Command "Start-Process pythonw -ArgumentList '$(wslpath -w "$PET_ROOT/pet.py")'" >/dev/null
echo "pet switched to: $slug"

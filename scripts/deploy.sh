#!/usr/bin/env bash
# Deploy hermes-pet from this repo to the live locations on OMEN-MAX:
#   1. Hermes plugin  src/plugin/* -> ~/.hermes/plugins/win-notify/
#   2. toast script   src/win-toast.sh -> ~/.hermes/bin/win-toast.sh
#   3. helper scripts -> ~/.hermes/bin symlinks (slice_pet.py, pet-switch.sh)
#   4. broker         systemd --user unit -> hermes-pet-broker.service (restart)
#   5. Windows pet    src/pet.py -> %USERPROFILE%\hermes-pet\pet.py (runtime copy)
# Idempotent. Source of truth is this repo; edit here, then re-run.
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
P="$(dirname "$HERE")"
BIN="$HOME/.hermes/bin"
WIN_PET="${HERMES_PET_WIN_DIR:-/mnt/c/Users/dmytr/hermes-pet}"

echo "[1/5] plugin"
mkdir -p "$HOME/.hermes/plugins/win-notify"
install -m 0644 "$P/src/plugin/plugin.yaml" "$P/src/plugin/__init__.py" "$HOME/.hermes/plugins/win-notify/"

echo "[2/5] win-toast.sh"
mkdir -p "$BIN"
install -m 0755 "$P/src/win-toast.sh" "$BIN/win-toast.sh"

echo "[3/5] bin symlinks"
ln -sfn "$P/src/slice_pet.py" "$BIN/slice_pet.py"
ln -sfn "$P/scripts/pet-switch.sh" "$BIN/pet-switch.sh"

echo "[4/5] broker service"
install -Dm 0644 "$P/systemd/hermes-pet-broker.service" "$HOME/.config/systemd/user/hermes-pet-broker.service"
systemctl --user daemon-reload
systemctl --user enable --now hermes-pet-broker.service
systemctl --user restart hermes-pet-broker.service
sleep 1
curl -sf http://127.0.0.1:8645/health >/dev/null && echo "  broker: healthy" || echo "  broker: NOT RESPONDING"

echo "[5/5] Windows pet.py"
if [ -d "$WIN_PET" ]; then
  install -m 0644 "$P/src/pet.py" "$P/src/windows_tray.py" "$P/src/orbitron.ico" "$WIN_PET/"
  echo "  copied -> $WIN_PET/pet.py (restart pet via stop-pet.bat/start-pet.bat)"
else
  echo "  SKIP: $WIN_PET not mounted"
fi
echo "done."

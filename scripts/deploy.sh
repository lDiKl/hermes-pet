#!/usr/bin/env bash
# Deploy hermes-pet from this repo to the live locations on OMEN-MAX:
#   1. Hermes plugin  src/plugin/* -> ~/.hermes/plugins/win-notify/
#   2. toast script   src/win-toast.sh -> ~/.hermes/bin/win-toast.sh
#   3. broker         systemd --user unit -> hermes-pet-broker.service (restart)
#   4. Windows vector pet  src/webpet/* + characters -> %USERPROFILE%\hermes-pet\webpet\
#      (+ venv bootstrap, win launchers, legacy raster copies archived)
# Idempotent. Source of truth is this repo; edit here, then re-run.
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
P="$(dirname "$HERE")"
BIN="$HOME/.hermes/bin"
WIN_PET="${HERMES_PET_WIN_DIR:-/mnt/c/Users/dmytr/hermes-pet}"
WEBPET="$WIN_PET/webpet"

echo "[1/4] plugin"
mkdir -p "$HOME/.hermes/plugins/win-notify"
install -m 0644 "$P/src/plugin/plugin.yaml" "$P/src/plugin/__init__.py" "$HOME/.hermes/plugins/win-notify/"

echo "[2/4] win-toast.sh"
mkdir -p "$BIN"
install -m 0755 "$P/src/win-toast.sh" "$BIN/win-toast.sh"

echo "[3/4] broker service"
install -Dm 0644 "$P/systemd/hermes-pet-broker.service" "$HOME/.config/systemd/user/hermes-pet-broker.service"
systemctl --user daemon-reload
systemctl --user enable --now hermes-pet-broker.service
systemctl --user restart hermes-pet-broker.service
sleep 1
curl -sf http://127.0.0.1:8645/health >/dev/null && echo "  broker: healthy" || echo "  broker: NOT RESPONDING"

echo "[4/4] Windows vector pet"
if [ -d "$WIN_PET" ]; then
  mkdir -p "$WEBPET"
  install -m 0644 "$P/src/webpet/host.py" "$WEBPET/host.py"
  rm -rf "$WEBPET/web" "$WEBPET/characters"
  cp -a "$P/src/webpet/web" "$WEBPET/web"
  cp -a "$P/src/webpet/characters" "$WEBPET/characters"
  install -m 0644 "$P/src/orbitron.ico" "$WEBPET/orbitron.ico"
  install -m 0644 "$P/scripts/win/start-pet.bat" "$P/scripts/win/stop-pet.bat" \
                  "$P/scripts/win/kill-pet.ps1" "$P/scripts/win/make-startup.ps1" "$WIN_PET/"

  # Create the venv if needed, then install dependencies for new and existing clients.
  if [ ! -x "$WIN_PET/.venv/Scripts/python.exe" ]; then
    echo "  creating venv..."
    WIN_PY=""
    for cand in "/mnt/c/Users/dmytro/AppData/Roaming/uv/python/cpython-3.11-windows-x86_64-none/python.exe" \
                "/mnt/c/Program Files/PyManager/python.exe"; do
      [ -f "$cand" ] && { WIN_PY="$cand"; break; }
    done
    if [ -n "$WIN_PY" ]; then
      VENV_WIN="$(wslpath -w "$WIN_PET/.venv")"
      powershell.exe -NoProfile -Command "& '$(wslpath -w "$WIN_PY")' -m venv '$VENV_WIN'"
    else
      echo "  WARN: no Windows python found; create .venv manually"
    fi
  fi
  if [ -x "$WIN_PET/.venv/Scripts/python.exe" ]; then
    powershell.exe -NoProfile -Command "& '$(wslpath -w "$WIN_PET/.venv/Scripts/python.exe")' -m pip install --quiet --disable-pip-version-check 'pywebview[pyside6]>=6.2.1' pystray pillow"
  fi

  # archive legacy raster runtime copies (sources stay in repo + git history)
  if [ -f "$WIN_PET/pet.py" ] || [ -d "$WIN_PET/pets" ] || [ -d "$WIN_PET/webtest" ]; then
    mkdir -p "$WIN_PET/legacy-raster"
    for item in pet.py windows_tray.py pets assets session-skins.json __pycache__ \
                orbitron-vector.svg orbitron-vector-animated.svg orbitron-states.svg webtest; do
      [ -e "$WIN_PET/$item" ] && mv "$WIN_PET/$item" "$WIN_PET/legacy-raster/"
    done
    echo "  legacy raster copies moved to legacy-raster/"
  fi
  echo "  deployed -> $WEBPET (start via start-pet.bat)"
else
  echo "  SKIP: $WIN_PET not mounted"
fi
echo "done."

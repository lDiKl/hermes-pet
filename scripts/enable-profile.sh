#!/usr/bin/env bash
# Install the notification observer in an existing named Hermes profile.
set -euo pipefail
name="${1:?usage: enable-profile.sh PROFILE}"
[[ "$name" =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ ]] || exit 2
home="$HOME/.hermes/profiles/$name"
[[ -d "$home" && -f "$home/config.yaml" ]] || { echo "Unknown profile: $name" >&2; exit 1; }
source_dir="$(dirname "$(readlink -f "$0")")/../src/plugin"
install -d "$home/plugins/win-notify"
install -m 0644 "$source_dir/__init__.py" "$source_dir/plugin.yaml" "$home/plugins/win-notify/"
hermes -p "$name" plugins enable win-notify

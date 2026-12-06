#!/usr/bin/env bash
# Windows toast + optional sound from WSL. Works without a gateway or bot token.
# Usage: win-toast.sh "Title" "Message" [--silent]
#
# Why base64: PowerShell 5.1 reads a BOM-less UTF-8 .ps1 in the ANSI code page, so any
# non-ASCII text (Cyrillic, CJK) turns into mojibake and Show() fails silently.
set -u

title="${1:-Hermes}"
message="${2:-}"
flag="${3:-}"

b64() { printf '%s' "$1" | base64 -w0; }
title_b64="$(b64 "$title")"
message_b64="$(b64 "$message")"

ps1="$(mktemp /tmp/hermes-toast.XXXXXX.ps1)"
cat > "$ps1" <<PS
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
function FromB64([string]\$s) { [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String(\$s)) }
\$title = FromB64 '$title_b64'
\$message = FromB64 '$message_b64'
\$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
\$texts = \$t.GetElementsByTagName('text')
\$texts.Item(0).AppendChild(\$t.CreateTextNode(\$title)) | Out-Null
\$texts.Item(1).AppendChild(\$t.CreateTextNode(\$message)) | Out-Null
\$n = [Windows.UI.Notifications.ToastNotification]::new(\$t)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Hermes Agent').Show(\$n)
PS

powershell="/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
toast_ok=0
if [ -x "$powershell" ]; then
  for attempt in 1 2; do   # first call after a cold start can lose the COM init race
    if timeout 25 "$powershell" -NoProfile -ExecutionPolicy Bypass \
        -File "$(wslpath -w "$ps1")" >/dev/null 2>&1; then
      toast_ok=1
      break
    fi
    sleep 1
  done
fi
rm -f "$ps1"

if [ "$flag" != "--silent" ] && [ -f "$HOME/.hermes/notify.wav" ]; then
  aplay -q "$HOME/.hermes/notify.wav" >/dev/null 2>&1 || true
fi

echo "toast=$toast_ok"
exit 0

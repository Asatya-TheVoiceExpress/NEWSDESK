#!/usr/bin/env bash
# ./"Voice Express Office.sh"            open office
# ./"Voice Express Office.sh" --install  menu + desktop icon
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
SELF="$DIR/$(basename "$0")"

if [ "${1:-}" = "--install" ]; then
  APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
  mkdir -p "$APPS"
  F="$APPS/voice-express-office.desktop"
  cat >"$F" <<EOF
[Desktop Entry]
Type=Application
Name=Voice Express Office
Comment=Start and open the desk tools
Exec="$SELF"
Path=$DIR
Icon=$DIR/logo-ve.png
Terminal=false
Categories=Office;
StartupWMClass=Voice_express_office
EOF
  chmod +x "$F" "$SELF"
  if [ -d "$DESK" ]; then
    cp "$F" "$DESK/"
    D="$DESK/voice-express-office.desktop"
    chmod +x "$D"
    # xfce/gnome trust
    gio set "$D" metadata::xfce-exe-checksum "$(sha256sum "$D" | cut -d' ' -f1)" 2>/dev/null || true
    gio set "$D" metadata::trusted true 2>/dev/null || true
  fi
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "installed: $F"
  exit 0
fi

cd "$DIR"
nohup python3 voice_express_office.py >/dev/null 2>&1 &

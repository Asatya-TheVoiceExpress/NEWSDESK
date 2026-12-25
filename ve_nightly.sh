#!/bin/bash
# nightly publish: popup, no answer = go
cd "$(dirname "$(readlink -f "$0")")" || exit 1
WAIT=${VE_WAIT:-300}
CMD=${VE_CMD:-"python3 -u ve_pipeline.py publish"}
LOG=${VE_LOG:-logs/nightly.log}
export DISPLAY=${DISPLAY:-:0}
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
export DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}
mkdir -p logs

ans=$(timeout $((WAIT + 15)) zenity --question --switch --title="Voice Express" --width=380 \
  --text="Publish both sites now?\n\nNo answer in $((WAIT / 60)) minutes = publishes." \
  --extra-button="Skip tonight" --extra-button="Publish now" --timeout="$WAIT" 2>/dev/null)

{
  echo "=== $(date '+%F %T') answer: ${ans:-none}"
  if [ "$ans" = "Skip tonight" ]; then echo "skipped"; exit 0; fi
  $CMD
  code=$?
  echo "=== $(date '+%F %T') exit $code"
} >> "$LOG" 2>&1

if [ "$code" = 0 ]; then notify-send "Voice Express" "Published." 2>/dev/null
else notify-send -u critical "Voice Express" "Publish failed. See $PWD/$LOG" 2>/dev/null; fi
exit "$code"

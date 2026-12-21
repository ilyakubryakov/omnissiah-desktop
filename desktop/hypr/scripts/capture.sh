#!/bin/sh
export OMASNAP_SCREENSHOT_DIR="$HOME/Pictures/Screenshots"

case "${1:-}" in
--editor) exec omasnap ;;
--instant) exec omasnap --capture-fullscreen --copy ;;
--instant-save) exec omasnap --capture-fullscreen --copy --save ;;
--scroll)
    exec omasnap --scroll
    ;;
--region)
    exec omasnap --capture-region
    ;;
--window)
    exec omasnap --capture-window
    ;;
--full)
    exec omasnap --capture-fullscreen
    ;;
colour)
    oninix-shell ipc call colorPicker open >/dev/null 2>&1 \
        || hyprpicker -a -f hex
    ;;
text)
    geom=$(slurp) || exit 0
    text=$(grim -g "$geom" - | tesseract -l eng+rus - - 2>/dev/null)
    [ -n "$text" ] || { notify-send -a Capture "No text found"; exit 1; }
    printf '%s' "$text" | wl-copy --sensitive || { notify-send -a Capture "Copy failed"; exit 1; }
    notify-send -a Capture -- "Text copied"
    ;;
qr)
    geom=$(slurp) || exit 0
    code=$(grim -g "$geom" - | zbarimg --raw -q - 2>/dev/null)
    [ -n "$code" ] || { notify-send -a Capture "No QR code found"; exit 1; }
    printf '%s' "$code" | wl-copy --sensitive || { notify-send -a Capture "Copy failed"; exit 1; }
    notify-send -a Capture -- "QR copied"
    ;;
*)
    echo "usage: capture.sh colour|text|qr|--scroll|--region|--window|--full" >&2
    exit 2
    ;;
esac

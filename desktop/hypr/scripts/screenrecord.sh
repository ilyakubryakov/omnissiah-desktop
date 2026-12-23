#!/bin/sh
set -u

unit=oninix-screenrecord.service
active() { systemctl --user is-active --quiet "$unit"; }
stop() { active && systemctl --user stop --no-block "$unit"; }

case "${1:-}" in
    status) active; exit $? ;;
    stop)
        if [ "$#" -gt 1 ]; then
            # A stop requested from the panel belongs to one systemd invocation.
            active || exit 1
            id=$(systemctl --user show -P InvocationID "$unit") || exit 1
            [ -n "$id" ] && [ "$id" = "$2" ] || exit 1
            exec systemctl --user stop --no-block "$unit"
        fi
        stop; exit $? ;;
    --start-only) shift; if active; then exit 0; fi ;;
    *) if stop; then exit 0; fi ;;
esac

conf="${XDG_STATE_HOME:-$HOME/.local/state}/oninix/capture.conf"
audio=yes mic=no pointer=no
if [ -r "$conf" ]; then
    while IFS='=' read -r key value; do
        case "$key=$value" in
            audio=yes|audio=no) audio=$value ;;
            mic=yes|mic=no) mic=$value ;;
            pointer=yes|pointer=no) pointer=$value ;;
        esac
    done < "$conf"
fi

case "${1:-}" in
    region) geom=$(slurp) || exit 0 ;;
    video) geom=$(slurp -o -d) || exit 0 ;;
    *) geom= ;;
esac
monitor=$(hyprctl -j monitors | jq -r '.[] | select(.focused) | .name')
if [ -z "$geom" ] && [ -z "$monitor" ]; then
    notify-send -a Screencast "No active display to record"
    exit 1
fi
dir="$HOME/Videos/Screencasts"
mkdir -p "$dir" || exit 1
out="$dir/Screencast $(date '+%Y-%m-%d %H.%M.%S.%N').mp4"

if command -v gpu-screen-recorder >/dev/null 2>&1; then
    if [ -n "$geom" ]; then
        region=$(printf '%s\n' "$geom" | awk '{ split($1, start, ","); print $2 "+" start[1] "+" start[2] }')
        set -- -w region -region "$region"
    else
        set -- -w "$monitor"
    fi
    set -- gpu-screen-recorder "$@" -f 60 -k h264 -cursor "$pointer" -o "$out"
    sources=
    [ "$audio" = yes ] && sources=default_output
    [ "$mic" = yes ] && sources="${sources:+$sources|}default_input"
    [ -z "$sources" ] || set -- "$@" -a "$sources"
else
    if [ "$pointer" = yes ] || { [ "$audio" = yes ] && [ "$mic" = yes ]; }; then
        notify-send -a Screencast "Capture options unavailable" "Turn off Show pointer and select one audio source for software recording."
        exit 1
    fi
    if [ -n "$geom" ]; then
        set -- -g "$geom"
    else
        set -- -o "$monitor"
    fi
    set -- wf-recorder --no-dmabuf --no-damage --framerate 30 -f "$out" "$@"
    if [ "$audio" = yes ]; then
        sink=$(wpctl inspect @DEFAULT_AUDIO_SINK@ | awk -F '"' '/node.name = / {print $2; exit}')
        if [ -n "$sink" ]; then set -- "$@" "--audio=$sink.monitor"; fi
    elif [ "$mic" = yes ]; then
        source=$(wpctl inspect @DEFAULT_AUDIO_SOURCE@ | awk -F '"' '/node.name = / {print $2; exit}')
        if [ -n "$source" ]; then set -- "$@" "--audio=$source"; fi
    fi
fi

notify-send -a Screencast "Recording" "Press the capture key again to stop"
if systemd-run --user --quiet --wait --collect --unit="$unit" --service-type=exec \
    --property=PartOf=graphical-session.target --property=KillSignal=SIGINT -- "$@" && [ -s "$out" ]; then
    (
        action=$(oninix-notify wait --timeout 120 -a Screencast -A default="Open folder" -A play=Play -- "Recording saved" "${out##*/}")
        case "$action" in
            default) xdg-open "$dir" ;;
            play) xdg-open "$out" ;;
        esac
    ) >/dev/null 2>&1 &
else
    notify-send -a Screencast -- "Recording failed" "See the oninix-screenrecord journal"
    exit 1
fi

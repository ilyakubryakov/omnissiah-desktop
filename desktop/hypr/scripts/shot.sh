#!/bin/sh
set -u
conf="${XDG_STATE_HOME:-$HOME/.local/state}/oninix/capture.conf"
shots="$HOME/Pictures/Screenshots"
mode=region pointer=no backdrop=no
if [ -r "$conf" ]; then
    while IFS='=' read -r key value; do
        case "$key=$value" in
            mode=region|mode=screen|mode=video) mode=$value ;;
            pointer=yes|pointer=no) pointer=$value ;;
            backdrop=yes|backdrop=no) backdrop=$value ;;
        esac
    done < "$conf"
fi
# Delayed panel actions must never toggle a newer recording.
start_only=no
if [ "${1:-}" = --start-only ]; then start_only=yes; shift; fi
case "${1:-}" in region|screen|video|instant) mode=$1; shift ;; esac
save=${1:-}
stamp=$(date '+%Y-%m-%d %H.%M.%S')

record="$(dirname "$0")/screenrecord.sh"
if [ "$start_only" = no ] && [ "$mode" != instant ] && "$record" stop; then exit 0; fi
if [ "$mode" = video ]; then exec "$record" --start-only video; fi

have() { command -v "$1" >/dev/null 2>&1; }

if [ "${ONINIX_CAPTURE_BACKEND:-omasnap}" = omasnap ] && have omasnap; then
    export ONINIX_SHOT_SAVE=0 ONINIX_SHOT_POINTER=0 ONINIX_SHOT_BACKDROP=0
    [ "$save" = save ] && ONINIX_SHOT_SAVE=1
    [ "$pointer" = yes ] && ONINIX_SHOT_POINTER=1
    [ "$backdrop" = yes ] && ONINIX_SHOT_BACKDROP=1
    case "$mode" in
        instant) action=--instant ;;
        screen) action=--full ;;
        *) action=--editor ;;
    esac
    exec "${0%/*}/capture.sh" "$action"
fi
[ "$mode" != instant ] || mode=screen

windows() {
    hyprctl -j monitors | jq -r '.[].activeWorkspace.id' > "${XDG_RUNTIME_DIR:?}/shot-ws"
    hyprctl -j clients | jq -r --slurpfile ws "$XDG_RUNTIME_DIR/shot-ws" \
        '.[] | select(.workspace.id as $w | $ws | index($w)) | "\(.at[0]),\(.at[1]) \(.size[0])x\(.size[1])"'
}

shot_name="Screenshot $stamp.png"
preview_dir="${XDG_RUNTIME_DIR:?}/oninix-shot-preview"
(umask 077 && mkdir -p "$preview_dir") || exit 1
chmod 700 "$preview_dir" 2>/dev/null || true
find "$preview_dir" -maxdepth 1 -type f -name 'shot-*.png' -mmin +10 -delete 2>/dev/null || true
file=$(mktemp "$preview_dir/shot-XXXXXX.png") || exit 1
chmod 600 "$file"
trap 'rm -f "$file"' EXIT INT TERM
cursor=
[ "$pointer" = yes ] && cursor=-c
output=$(hyprctl -j monitors | jq -r '.[] | select(.focused) | .name' 2>/dev/null || true)
if [ "$mode" = screen ]; then
    grim $cursor -o "$output" "$file" || exit 1
else
    geom=$(windows | slurp -d) || exit 0
    grim $cursor -g "$geom" "$file" || exit 1
    reg_out=$(hyprctl -j monitors | jq -r --arg g "$geom" '
        ($g | capture("^(?<x>-?[0-9]+),(?<y>-?[0-9]+) (?<w>[0-9]+)x(?<h>[0-9]+)$")) as $r |
        (($r.x | tonumber) + (($r.w | tonumber) / 2)) as $cx |
        (($r.y | tonumber) + (($r.h | tonumber) / 2)) as $cy |
        .[] | (if ((.transform // 0) % 2) == 1 then [.height, .width] else [.width, .height] end) as [$mw, $mh] |
        select($cx >= .x and $cx < (.x + $mw / .scale) and $cy >= .y and $cy < (.y + $mh / .scale)) | .name
    ' 2>/dev/null | head -n 1 || true)
    [ -n "$reg_out" ] && output="$reg_out"
fi
if [ "$backdrop" = yes ] && have oninix-shot-backdrop; then
    oninix-shot-backdrop "$file" "$file" >/dev/null 2>&1 || true
fi
wl-copy --type image/png < "$file"
oninix-desktop shelf-add --copy "$file" >/dev/null 2>&1 || true

save_shot() {
    if have oninix-shot-edit; then
        oninix-shot-edit --save-only "$1"
        return $?
    fi
    mkdir -p "$shots" || return 1
    tmp_saved=$(mktemp "$shots/.shot.XXXXXX.png") || return 1
    if ! cp "$1" "$tmp_saved" || ! chmod 644 "$tmp_saved"; then
        rm -f "$tmp_saved"
        return 1
    fi
    n=1
    while :; do
        if [ "$n" -eq 1 ]; then
            dest="$shots/$shot_name"
        else
            dest="$shots/Screenshot $stamp ($n).png"
        fi
        if ln -T "$tmp_saved" "$dest" 2>/dev/null; then
            rm -f "$tmp_saved"
            printf '%s\n' "$dest"
            return 0
        fi
        n=$((n + 1))
        if [ "$n" -gt 99 ]; then
            rm -f "$tmp_saved"
            return 1
        fi
    done
}

saved=
if [ "$save" = save ]; then
    saved=$(save_shot "$file") || saved=
fi
reply=$(oninix-shell ipc call -- screenshotPreview show "$file" "${saved:-}" "${output:-}" 2>/dev/null) || reply=
case "$reply" in
    ok|'"ok"')
        trap - EXIT INT TERM
        exit 0
        ;;
esac

trap - EXIT INT TERM
(
    trap 'rm -f "$file"' EXIT INT TERM
    if [ -n "$saved" ] && [ "$backdrop" != yes ]; then
        action=$(oninix-notify wait --timeout 120 -a Screenshot -i "$saved" -A default=Edit -A backdrop=Backdrop -A folder="Open folder" -- "Screenshot saved and copied" "${saved##*/}")
    elif [ -n "$saved" ]; then
        action=$(oninix-notify wait --timeout 120 -a Screenshot -i "$saved" -A default=Edit -A folder="Open folder" -- "Screenshot saved and copied" "${saved##*/}")
    elif [ "$backdrop" != yes ]; then
        action=$(oninix-notify wait --timeout 120 -a Screenshot -i "$file" -A default=Edit -A backdrop=Backdrop -A save=Save -- "Screenshot copied" "Click to edit")
    else
        action=$(oninix-notify wait --timeout 120 -a Screenshot -i "$file" -A default=Edit -A save=Save -- "Screenshot copied" "Click to edit")
    fi
    case "$action" in
        default)
            if have oninix-shot-edit; then
                if [ -n "$saved" ]; then
                    oninix-shot-edit --saved "$saved" "$file"
                else
                    oninix-shot-edit "$file"
                fi
            elif [ -n "$saved" ]; then
                swappy -f "$saved" -o "$saved"
            else
                edited=$(mktemp "$preview_dir/edited-XXXXXX.png")
                swappy -f "$file" -o "$edited"
                [ -s "$edited" ] && wl-copy --type image/png < "$edited" && save_shot "$edited" >/dev/null || true
                rm -f "$edited"
            fi
            ;;
        backdrop)
            if have oninix-shot-backdrop && oninix-shot-backdrop "$file" "$file" >/dev/null 2>&1; then
                wl-copy --type image/png < "$file"
                if [ -n "$saved" ]; then
                    tmp_saved=$(mktemp "$shots/.shot.XXXXXX.png") && cp "$file" "$tmp_saved" && chmod 644 "$tmp_saved" && mv -fT "$tmp_saved" "$saved" || rm -f "${tmp_saved:-}"
                fi
            fi
            ;;
        save) save_shot "$file" >/dev/null || true ;;
        folder) xdg-open "$shots" ;;
    esac
) >/dev/null 2>&1 &

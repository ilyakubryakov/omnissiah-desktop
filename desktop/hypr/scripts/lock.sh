#!/bin/sh
set -eu

exec 9>"${XDG_RUNTIME_DIR:?}/oninix-hyprlock.lock"
flock -n 9 || exit 0

scripts=$(dirname -- "$0")
hypr=$(dirname -- "$scripts")
share=$(dirname -- "$hypr")
state=${XDG_STATE_HOME:-$HOME/.local/state}
palette=$state/theme/current/hyprlock-colors.conf
runtime=$(mktemp -d "$XDG_RUNTIME_DIR/oninix-hyprlock.XXXXXX")
marker="$XDG_RUNTIME_DIR/oninix-desktop/locked"
mkdir -p "${marker%/*}"
viz=
cleanup() {
    printf 0 > "$marker"
    exec 9>&-
    if [ -n "$viz" ]; then
        kill "$viz" 2>/dev/null || :
        wait "$viz" 2>/dev/null || :
    fi
    rm -rf -- "$runtime"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
trap 'exit 129' HUP
printf 1 > "$marker"

levels="$runtime/levels"
if [ "${ONINIX_MUSIC_VISUALIZER:-1}" = 1 ] && command -v cava >/dev/null 2>&1; then
    "$scripts/lock-viz" "$$" "$levels" 9>&- &
    viz=$!
fi

main_output=$(oninix-display output main 2>/dev/null || :)
wp=$(python3 "$share/lib/oninix_wallpaper.py" shown "$main_output" 2>/dev/null || :)
[ -z "$wp" ] && wp=$(oninix-theme wallpaper-path 2>/dev/null || :)
case "$wp" in "~"*) wp="$HOME${wp#\~}" ;; esac

wallpaper=
if [ -f "$wp" ] && [ -r "$wp" ]; then
    wallpaper=$runtime/wallpaper
    ln -s -- "$wp" "$wallpaper"
fi

{
    printf 'source = %s/hyprlock-colors.conf\n' "$hypr"
    if [ -f "$palette" ] && [ -r "$palette" ]; then
        printf 'source = %s\n' "$palette"
    fi
    printf '$lock_wallpaper = %s\n$lock_summary = %s/lock-summary\n' "$wallpaper" "$scripts"
    printf 'source = %s/hyprlock-metrics.conf\n' "$hypr"
    if [ -r "$state/theme/current/hyprlock-metrics.conf" ]; then
        printf 'source = %s/hyprlock-metrics.conf\n' "$state/theme/current"
    fi
    printf 'source = %s/hyprlock.conf\n' "$hypr"
    if [ -n "$viz" ]; then
        printf '$lock_levels = %s\nsource = %s/lock-viz.conf\n' "$levels" "$hypr"
    fi
} > "$runtime/hyprlock.conf"

hyprlock --config "$runtime/hyprlock.conf"

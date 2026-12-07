#!/bin/sh
set -eu
scripts=$(dirname -- "$0")
conf="${XDG_STATE_HOME:-$HOME/.local/state}/oninix/idle.conf"
out="${XDG_RUNTIME_DIR:?}/hypridle.conf"

if [ "${ONINIX_LAPTOP:-}" = 1 ]; then lock=5 screen=6 suspend=0 bscreen=3 bsuspend=15; else lock=20 screen=0 suspend=0 bscreen=0 bsuspend=0; fi
laptop=${ONINIX_LAPTOP_POWER:-}
if [ -r "$conf" ]; then
    while IFS='=' read -r key value; do
        case "$value" in ''|*[!0-9]*) continue ;; esac
        [ "$value" -le 720 ] || continue
        case "$key" in
            lock) lock=$value ;; screen) screen=$value ;; suspend) suspend=$value ;;
            battery_screen) bscreen=$value ;; battery_suspend) bsuspend=$value ;;
        esac
    done < "$conf"
fi

dpms() { printf "hyprctl eval 'hl.dispatch(hl.dsp.dpms({ action = \"%s\" }))'" "$1"; }
{
    printf 'general {\n    ignore_systemd_inhibit = false\n    inhibit_sleep = 3\n'
    printf '    lock_cmd = "%s/lock.sh"\n' "$scripts"
    printf '    before_sleep_cmd = loginctl lock-session\n'
    printf '    on_unlock_cmd = %s\n' "$(dpms enable)"
    printf '    after_sleep_cmd = %s\n}\n' "$(dpms enable)"
    [ "$lock" -gt 0 ] && printf 'listener {\n    timeout = %s\n    on-timeout = loginctl lock-session\n}\n' $((lock * 60))
    [ "$screen" -gt 0 ] && printf 'listener {\n    timeout = %s\n    on-timeout = %s\n    on-resume = %s\n}\n' \
        $((screen * 60)) "$(dpms disable)" "$(dpms enable)"
    [ "$suspend" -gt 0 ] && printf 'listener {\n    timeout = %s\n    on-timeout = systemctl suspend\n}\n' $((suspend * 60))
    if [ "$laptop" = 1 ]; then
        battery="oninix-battery idle"
        if [ "$bscreen" -gt 0 ] && { [ "$screen" -eq 0 ] || [ "$bscreen" -lt "$screen" ]; }; then
            printf 'listener {\n    timeout = %s\n    on-timeout = %s screen-off\n    on-resume = %s screen-on\n}\n' \
                $((bscreen * 60)) "$battery" "$battery"
        fi
        if [ "$bsuspend" -gt 0 ] && { [ "$suspend" -eq 0 ] || [ "$bsuspend" -lt "$suspend" ]; }; then
            printf 'listener {\n    timeout = %s\n    on-timeout = %s suspend\n    on-resume = %s resume\n}\n' \
                $((bsuspend * 60)) "$battery" "$battery"
        fi
    fi
    :
} > "$out.tmp"
mv "$out.tmp" "$out"
exec hypridle -c "$out"

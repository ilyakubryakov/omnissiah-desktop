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
        while [ "${value#0}" != "$value" ] && [ "${#value}" -gt 1 ]; do value=${value#0}; done
        [ "$value" -le 720 ] || continue
        case "$key" in
            lock) lock=$value ;; screen) screen=$value ;; suspend) suspend=$value ;;
            battery_screen) bscreen=$value ;; battery_suspend) bsuspend=$value ;;
        esac
    done < "$conf"
fi

dpms() { printf "hyprctl eval 'hl.dispatch(hl.dsp.dpms({ action = \"%s\" }))'" "$1"; }
locked_file='$XDG_RUNTIME_DIR/oninix-desktop/locked'
lock_guard="$scripts/idle-lock-guard"
battery_bin=oninix-battery
is_locked="[ \"\$(cat \"$locked_file\" 2>/dev/null)\" = 1 ]"
not_locked="[ \"\$(cat \"$locked_file\" 2>/dev/null)\" != 1 ]"

{
    # Only visible windows and explicit systemd inhibitors may defer auto-lock.
    printf 'general {\n    ignore_systemd_inhibit = true\n    ignore_dbus_inhibit = true\n'
    printf '    inhibit_sleep = 3\n    lock_cmd = "%s/lock.sh"\n' "$scripts"
    printf '    before_sleep_cmd = loginctl lock-session\n'
    printf '    on_unlock_cmd = %s; printf 0 > "%s"\n' "$(dpms enable)" "$locked_file"
    printf '    after_sleep_cmd = %s\n}\n' "$(dpms enable)"
    if [ "$lock" -gt 0 ]; then
        lock_sec=$((lock * 60))
        printf 'listener {\n    timeout = %s\n    ignore_inhibit = true\n    condition_cmd = "%s"\n    condition_retry = 60\n    on-timeout = loginctl lock-session\n}\n' \
            "$lock_sec" "$lock_guard"
    fi
    if [ "$screen" -gt 0 ]; then
        screen_sec=$((screen * 60))
        [ "$lock" -gt 0 ] && [ "$screen" -eq "$lock" ] && screen_sec=$((screen_sec + 10))
        ac_suffix=""
        if [ "$laptop" = 1 ]; then
            ac_suffix=" && systemd-ac-power"
        fi
        if [ "$lock" -eq 0 ] || [ "$screen" -lt "$lock" ]; then
            printf 'listener {\n    timeout = %s\n    ignore_inhibit = true\n    condition_cmd = %s && "%s"%s\n    condition_retry = 60\n    on-timeout = %s\n    on-resume = %s\n}\n' \
                "$screen_sec" "$not_locked" "$lock_guard" "$ac_suffix" "$(dpms disable)" "$(dpms enable)"
        fi
        locked_cond="$is_locked && \"$lock_guard\" --allow-locked$ac_suffix"
        printf 'listener {\n    timeout = %s\n    ignore_inhibit = true\n    condition_cmd = %s\n    condition_retry = 60\n    on-timeout = %s\n    on-resume = %s\n}\n' \
            "$screen_sec" "$locked_cond" "$(dpms disable)" "$(dpms enable)"
    fi
    if [ "$suspend" -gt 0 ]; then
        suspend_cond="\"$lock_guard\" --allow-locked"
        suspend_cond="$suspend_cond && $battery_bin idle suspend-check"
        if [ "$laptop" = 1 ]; then
            suspend_cond="systemd-ac-power && $suspend_cond && systemd-ac-power"
        fi
        printf 'listener {\n    timeout = %s\n    ignore_inhibit = true\n    condition_cmd = %s\n    condition_retry = 30\n    on-timeout = systemctl suspend\n    on-resume = %s idle resume-ac\n}\n' \
            $((suspend * 60)) "$suspend_cond" "$battery_bin"
    fi
    if [ "$laptop" = 1 ]; then
        if [ "$bscreen" -gt 0 ]; then
            bscreen_sec=$((bscreen * 60))
            [ "$lock" -gt 0 ] && [ "$bscreen" -eq "$lock" ] && bscreen_sec=$((bscreen_sec + 10))
            bcond="! systemd-ac-power && \"$lock_guard\" --allow-locked"
            if [ "$lock" -gt 0 ] && [ "$bscreen" -ge "$lock" ]; then
                bcond="$bcond && $is_locked"
            fi
            printf 'listener {\n    timeout = %s\n    ignore_inhibit = true\n    condition_cmd = %s\n    condition_retry = 60\n    on-timeout = %s idle screen-off\n    on-resume = %s idle screen-on\n}\n' \
                "$bscreen_sec" "$bcond" "$battery_bin" "$battery_bin"
        fi
        if [ "$bsuspend" -gt 0 ]; then
            printf 'listener {\n    timeout = %s\n    ignore_inhibit = true\n    condition_cmd = ! systemd-ac-power && "%s" --allow-locked\n    condition_retry = 60\n    on-timeout = %s idle suspend\n    on-resume = %s idle resume\n}\n' \
                $((bsuspend * 60)) "$lock_guard" "$battery_bin" "$battery_bin"
        fi
    fi
    :
} > "$out.tmp"
mv "$out.tmp" "$out"
exec hypridle -c "$out"

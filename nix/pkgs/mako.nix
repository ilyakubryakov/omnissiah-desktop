{ writeShellScriptBin, coreutils, mako }:
writeShellScriptBin "oninix-mako" ''
  set -eu
  umask 077
  dir="''${XDG_RUNTIME_DIR:?}"
  state="''${XDG_STATE_HOME:-$HOME/.local/state}"
  config=$(${coreutils}/bin/mktemp "$dir/oninix-mako.XXXXXX")
  trap '${coreutils}/bin/rm -f -- "$config"' EXIT
  {
    if [ -r "$state/theme/mako.conf" ]; then
      printf 'include=%s/theme/mako.conf\n' "$state"
    else
      printf '%s\n' 'max-history=50'
    fi
    printf '%s\n' \
      '[actionable=0]' \
      'on-notify=exec ${coreutils}/bin/touch -- "$XDG_RUNTIME_DIR/oninix-mako-notify"' \
      'invisible=1' \
      '[actionable=1]' \
      'on-notify=exec ${coreutils}/bin/touch -- "$XDG_RUNTIME_DIR/oninix-mako-notify"' \
      'invisible=1'
  } > "$config"
  ${coreutils}/bin/mv -fT -- "$config" "$dir/oninix-mako.conf"
  exec ${mako}/bin/mako --config="$dir/oninix-mako.conf"
''

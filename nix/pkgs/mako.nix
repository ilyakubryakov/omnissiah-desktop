{ writeShellScriptBin, bash, coreutils, mako }:
writeShellScriptBin "oninix-mako" ''
  set -eu
  umask 077
  dir="''${XDG_RUNTIME_DIR:?}"
  state="''${XDG_STATE_HOME:-$HOME/.local/state}"
  config=$(${coreutils}/bin/mktemp "$dir/oninix-mako.XXXXXX")
  theme="$state/theme/mako.conf"
  trap '${coreutils}/bin/rm -f -- "$config"' EXIT
  if [ ! -e "$theme" ] && [ ! -L "$theme" ]; then
    (
      ${coreutils}/bin/mkdir -p "$state/theme" || exit
      fallback=$(${coreutils}/bin/mktemp "$state/theme/.mako-default.XXXXXX") || exit
      trap '${coreutils}/bin/rm -f -- "$fallback"' EXIT
      printf '%s\n' 'max-history=50' > "$fallback" || exit
      ${coreutils}/bin/ln -T -- "$fallback" "$theme"
    ) 2>/dev/null || true
  fi
  {
    if [ -f "$theme" ] && [ -r "$theme" ]; then
      printf 'include=%s\n' "$theme"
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
  export PATH="${bash}/bin''${PATH:+:$PATH}"
  exec ${mako}/bin/mako --config="$dir/oninix-mako.conf"
''

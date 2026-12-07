{ lib, writeShellScript, writeShellScriptBin, coreutils, gnused, unityhub }:
let
  fonts = writeShellScript "oninix-unity-fonts" ''
    set -eu
    dir=$(${coreutils}/bin/mktemp -d "''${XDG_RUNTIME_DIR:-/tmp}/oninix-unity-fonts.XXXXXX")
    cache="''${XDG_CACHE_HOME:-$HOME/.cache}/oninix-unity-fontconfig"
    confd=$(${coreutils}/bin/readlink -f /etc/fonts/conf.d)
    escape_xml() {
      printf '%s' "$1" | ${gnused}/bin/sed 's/\&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g'
    }
    printf '%s\n' '<?xml version="1.0"?>' '<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">' \
      "<fontconfig><include>$(escape_xml "$confd")</include><cachedir>$(escape_xml "$cache")</cachedir></fontconfig>" \
      > "$dir/fonts.conf"
    trap '${coreutils}/bin/rm -rf -- "$dir"' EXIT
    FONTCONFIG_FILE="$dir/fonts.conf" "$@"
  '';
  hub = lib.hiPrio (writeShellScriptBin "unityhub" ''
    exec ${fonts} ${unityhub}/bin/unityhub "$@"
  '');
  editor = writeShellScriptBin "unity-editor" ''
    set -eu
    editors="''${UNITY_EDITORS:-$HOME/Unity/Hub/Editor}"
    version="''${UNITY_VERSION:-}"
    prev=
    for arg in "$@"; do
      if [ "$prev" = "-projectPath" ] && [ -f "$arg/ProjectSettings/ProjectVersion.txt" ]; then
        selected=$(${gnused}/bin/sed -n '/^m_EditorVersion:/ { s/^m_EditorVersion:[[:space:]]*//; s/[[:space:]]*$//; p; q; }' "$arg/ProjectSettings/ProjectVersion.txt")
        if [ -n "$selected" ]; then version="$selected"; fi
      fi
      prev=$arg
    done
    if [ -z "$version" ]; then
      version=$(
        for dir in "$editors"/*; do
          if [ -x "$dir/Editor/Unity" ] && [ -f "$dir/Editor/Unity" ]; then printf '%s\n' "''${dir##*/}"; fi
        done | ${coreutils}/bin/sort -V | ${coreutils}/bin/tail -n1
      )
    fi
    case "$version" in ""|*/*|.|..) echo "unity-editor: no valid editor version" >&2; exit 127 ;; esac
    editor="$editors/$version/Editor/Unity"
    if [ ! -f "$editor" ] || [ ! -x "$editor" ]; then
      echo "unity-editor: $version is not installed. Install it with Unity Hub." >&2
      exit 127
    fi
    exec ${fonts} ${unityhub.fhsEnv}/bin/unityhub-fhs-env "$editor" "$@"
  '';
in
[ unityhub hub editor ]

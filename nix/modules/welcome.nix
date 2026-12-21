{ config, lib, pkgs, ... }:
let
  welcome = pkgs.writeShellApplication {
    name = "oninix-welcome";
    runtimeInputs = [ pkgs.coreutils pkgs.quickshell ];
    text = ''
      state="''${XDG_STATE_HOME:-$HOME/.local/state}/oninix/welcome"
      umask 077
      mkdir -p "$state"
      case "''${1:-}" in
        auto)
          [[ ! -e "$state/complete" ]] || exit 0
          [[ $(cat /etc/oninix/welcome) == "$(id -un)" ]] || exit 0
          ;;
        save)
          case "''${2:-}" in classic|omarchy|beos|plasma|keep) ;; *) exit 2 ;; esac
          printf '%s\n' "$2" > "$state/layout"
          exit 0
          ;;
        finish)
          touch "$state/complete"
          if [[ "''${2:-}" == settings ]]; then
            timeout 5 oninix-shell ipc call desktop control controls || true
          fi
          exit 0
          ;;
        "") ;;
        *) exit 2 ;;
      esac
      if [[ -f "$state/layout" && ! -e "$state/complete" ]]; then
        ONINIX_WELCOME_LAYOUT=$(cat "$state/layout")
        export ONINIX_WELCOME_LAYOUT
      fi
      exec quickshell -p ${../setup}/Welcome.qml
    '';
  };
  entry = pkgs.makeDesktopItem {
    name = "oninix-welcome";
    desktopName = "Welcome to OniNix";
    exec = "oninix-welcome";
    icon = "preferences-desktop";
    categories = [ "Settings" ];
  };
in {
  config = lib.mkIf config.oninix.enable {
    environment.systemPackages = [ welcome entry ];
    systemd.user.services.oninix-welcome = {
      description = "Set up the OniNix desktop on first sign-in";
      wantedBy = [ "oninix-panel.service" ];
      unitConfig.ConditionEnvironment = "WAYLAND_DISPLAY";
      path = [ "/run/current-system/sw" ];
      after = [ "oninix-panel.service" "oninix-theme.service" ];
      partOf = [ "graphical-session.target" ];
      unitConfig.ConditionPathExists = "/etc/oninix/welcome";
      serviceConfig = { ExecStart = "${welcome}/bin/oninix-welcome auto"; };
    };
  };
}

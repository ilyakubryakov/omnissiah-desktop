{ config, lib, pkgs, ... }:
let
  cfg = config.oninix;
  qs = cfg.greeter.quickshell;
  share = pkgs.callPackage ../pkgs/share.nix { inherit (cfg.desktop) monoIcons; };
  autoLogin = config.services.displayManager.autoLogin;
  keyboardLayout = config.services.xserver.xkb.layout;
  checkGraphics = pkgs.writeShellScript "oninix-check-graphics" ''
    for attempt in 1 2 3 4 5 6; do
      for card in /dev/dri/card[0-9]*; do
        if [ -c "$card" ]; then exit 0; fi
      done
      if [ "$attempt" -lt 6 ]; then sleep 1; fi
    done
    message="OniNix: No DRM graphics device found. Use a text console (Ctrl+Alt+F2) or SSH if configured."
    if [ -x /run/current-system/sw/bin/oninix-installer ]; then
      message="$message Run oninix-installer to install OniNix."
    fi
    printf '%s\n' "$message" | tee /dev/console
    exit 1
  '';
  sessionArgs = [
    (lib.getExe config.programs.uwsm.package)
    "start" "-F" "-e" "-D" "Hyprland" "--"
    "/run/current-system/sw/bin/start-hyprland" "--"
    "--config" "${share}/share/oninix/hypr/hyprland.lua"
  ];
  sessionCommand = lib.escapeShellArgs sessionArgs;
  session = pkgs.writeTextFile {
    name = "oninix-uwsm";
    destination = "/share/wayland-sessions/oninix-uwsm.desktop";
    text = ''
      [Desktop Entry]
      Name=OniNix (UWSM)
      Comment=Hyprland with the OniNix desktop
      Exec=${sessionCommand}
      Type=Application
      DesktopNames=Hyprland
    '';
    derivationArgs.passthru.providedSessions = [ "oninix-uwsm" ];
  };
  greeter = config.services.displayManager.regreet;
  greeterDataDirs = lib.makeSearchPath "share" (
    [ session greeter.iconTheme.package greeter.cursorTheme.package pkgs.glycin-loaders pkgs.shared-mime-info ]
    ++ lib.optional (greeter.theme.package != null) greeter.theme.package
  );
  palette = builtins.fromTOML (builtins.readFile ../boot/brand-colors.toml);
  paletteNames = builtins.filter (n: n != "mode") (builtins.attrNames palette);
  greeterCss = lib.replaceStrings
    (map (name: "@${name}@") paletteNames)
    (map (name: palette.${name}) paletteNames)
    (builtins.readFile ../greeter/style.css.in);
  cage = pkgs.cage.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [
      ../greeter/cage-last-output-teardown.patch
      ../greeter/cage-output-present-guard.patch
    ];
  });
  ui = ../greeter/quickshell;
  guard = "${pkgs.python3}/bin/python3 ${../greeter/greeter-guard.py}";
  greeterFonts = pkgs.makeFontsConf {
    fontDirectories = [ pkgs.inter pkgs.nerd-fonts.jetbrains-mono pkgs.dejavu_fonts ];
  };
  guardState = "/run/oninix-greeter";
  fallback = pkgs.writeShellScript "oninix-greeter-fallback" ''
    exec ${pkgs.tuigreet}/bin/tuigreet \
      --greeting 'Reset: reboot or clear /run/oninix-greeter/failures and restart greetd.' \
      --cmd ${lib.escapeShellArg sessionCommand}
  '';
  client = pkgs.writeShellScript "oninix-greeter-client" ''
    exec ${config.systemd.package}/bin/systemd-cat --identifier=oninix-greeter ${guard} client --run "$ONINIX_GREETER_RUN" -- ${pkgs.quickshell}/bin/quickshell -p ${ui}/shell.qml
  '';
  hyprland = config.programs.hyprland.package;
  primaryLayout = builtins.head (lib.filter (s: s != "") (lib.splitString "," keyboardLayout) ++ [ "us" ]);
  primaryVariant = builtins.head (lib.splitString "," (config.services.xserver.xkb.variant or "") ++ [ "" ]);
  normalUsers =
    let
      others = lib.filter (u: u != cfg.user.name)
        (lib.sort lib.lessThan (lib.attrNames (lib.filterAttrs (_: u: u.isNormalUser) config.users.users)));
    in
    [ cfg.user.name ] ++ others;
  guardLimit = lib.optionalString autoLogin.enable "--limit 1 ";
  hostCommand = {
    cage = ''
      export ONINIX_GREETER_HOST=cage
      export ONINIX_GREETER_PRESENT_FILE="$run/presented"
      export LIBSEAT_BACKEND=logind
      export XKB_DEFAULT_LAYOUT=${lib.escapeShellArg primaryLayout}
      ${lib.optionalString (primaryVariant != "") "export XKB_DEFAULT_VARIANT=${lib.escapeShellArg primaryVariant}"}
      exec ${guard} run ${guardLimit}--state ${guardState} --run "$run" --fallback ${fallback} --check-greetd --check-wayland --check-present -- \
        ${lib.getExe' pkgs.dbus "dbus-run-session"} ${lib.getExe cage} -s -d -m last -- ${client}
    '';
    hyprland = ''
      export ONINIX_GREETER_HOST=hyprland
      export ONINIX_GREETER_LAYOUTS=${lib.escapeShellArg (lib.concatStringsSep "," qs.layouts)}
      export ONINIX_GREETER_HYPRCTL=${hyprland}/bin/hyprctl
      export ONINIX_GREETER_CLIENT=${client}
      export LIBSEAT_BACKEND=logind
      exec ${guard} run ${guardLimit}--state ${guardState} --run "$run" --fallback ${fallback} --check-greetd --check-wayland -- \
        ${lib.getExe' pkgs.dbus "dbus-run-session"} ${hyprland}/bin/Hyprland --config ${ui}/hyprland.lua
    '';
  };
  launcher = pkgs.writeShellScript "oninix-greeter" ''
    run="''${XDG_RUNTIME_DIR:-${guardState}}/oninix-greeter"
    export HOME="$run" XDG_CACHE_HOME="$run/cache" XDG_CONFIG_HOME="$run/config"
    export XDG_DATA_HOME="$run/data" XDG_STATE_HOME="$run/state"
    export ONINIX_GREETER_RUN="$run"
    export ONINIX_GREETER_THEME=${../greeter/greeter-theme.json}
    export ONINIX_GREETER_EMBLEM=${../boot/plymouth-emblem.png}
    export ONINIX_GREETER_USER=${lib.escapeShellArg cfg.user.name}
    export ONINIX_GREETER_USERS=${lib.escapeShellArg (builtins.toJSON normalUsers)}
    export ONINIX_GREETER_SESSION=${lib.escapeShellArg (builtins.toJSON sessionArgs)}
    export ONINIX_GREETER_IPC=${lib.escapeShellArg (builtins.toJSON [ "${pkgs.python3}/bin/python3" "${../greeter/greeter-guard.py}" "ipc" ])}
    export ONINIX_GREETER_SYSTEMCTL=${config.systemd.package}/bin/systemctl
    export FONTCONFIG_FILE=${greeterFonts}
    export QT_QPA_PLATFORM=wayland QT_QUICK_BACKEND=software QT_WAYLAND_DISABLE_WINDOWDECORATION=1
    export XKB_DEFAULT_OPTIONS=grp:caps_toggle
    ${hostCommand.${qs.host}}
  '';
in
{
  options.oninix.greeter.quickshell = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Use the Quickshell login screen instead of ReGreet.";
    };
    host = lib.mkOption {
      type = lib.types.enum [ "cage" "hyprland" ];
      default = "cage";
      description = "Compositor under the login screen: patched Cage with one window on the last output, or a minimal Hyprland with one layer surface per screen.";
    };
    layouts = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = lib.filter (s: s != "") (lib.splitString "," config.services.xserver.xkb.layout);
      defaultText = lib.literalExpression ''lib.filter (s: s != "") (lib.splitString "," config.services.xserver.xkb.layout)'';
      description = "XKB layouts of the Hyprland host, first one active; CapsLock switches. Cage always runs one layout.";
    };
  };

  config = lib.mkIf cfg.enable {
    services.displayManager.sessionPackages = [ session ];
    services.displayManager.regreet = {
      enable = !qs.enable;
      font = { package = pkgs.inter; name = "Inter"; size = 16; };
      iconTheme = { package = pkgs.papirus-icon-theme; name = "Papirus-Dark"; };
      cageArgs = [ "-s" "-d" "-m" "last" ];
      extraCss = greeterCss;
      settings = {
        skip_selection = false;
        background = { path = "${../greeter/login-dark.png}"; fit = "Cover"; };
        GTK.application_prefer_dark_theme = true;
        appearance.greeting_msg = "OniNix Relay · Sign in";
        widget.clock = { format = "%H:%M · %A, %e %B"; resolution = "1s"; };
      };
    };
    services.greetd = {
      enable = true;
      restart = !autoLogin.enable;
      settings = {
        initial_session = lib.mkIf autoLogin.enable {
          command = sessionCommand;
          user = autoLogin.user;
        };
        default_session.command = if qs.enable then "${launcher}" else lib.concatStringsSep " " [
          "${lib.getExe' pkgs.coreutils "env"} XDG_DATA_DIRS=${greeterDataDirs}"
          "PATH=${lib.makeBinPath [ pkgs.bubblewrap ]}:$PATH"
          "GTK_USE_PORTAL=0 GDK_DEBUG=no-portals GSK_RENDERER=cairo LIBSEAT_BACKEND=logind XKB_DEFAULT_OPTIONS=grp:caps_toggle"
          "XKB_DEFAULT_LAYOUT=${lib.escapeShellArg keyboardLayout}"
          "${lib.getExe' pkgs.dbus "dbus-run-session"} ${lib.getExe cage}"
          "${lib.escapeShellArgs greeter.cageArgs} -- ${lib.getExe greeter.package}"
        ];
      };
    };
    systemd.tmpfiles.rules = lib.optional qs.enable "d ${guardState} 0700 greeter greeter -";
    systemd.services.greetd = {
      after = [ "systemd-udev-trigger.service" ];
      serviceConfig = {
        ExecCondition = checkGraphics;
        RestartSec = "1s";
      } // lib.optionalAttrs (!autoLogin.enable) {
        Restart = lib.mkForce "always";
      };
    };
    environment.systemPackages = [ session pkgs.tuigreet ];
  };
}

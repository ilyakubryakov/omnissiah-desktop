{ pkgs, lib, buildEnv, callPackage, makeWrapper, runCommand, writeText, extraPackages ? [ ] }:
let
  share = callPackage ../pkgs/share.nix { softwareRendering = true; };
  apps = callPackage ../pkgs/desktop-apps.nix { };
  inherit (apps) folio;
  retrosmartIcons = callPackage ../pkgs/retrosmart-icon-theme.nix { };
  fonts = with pkgs; [ inter nerd-fonts.jetbrains-mono nerd-fonts.symbols-only noto-fonts-color-emoji ];
  fontConfig = writeText "oninix-layer-fonts.conf" ''
    <?xml version="1.0"?>
    <!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
    <fontconfig>
      <include>/etc/fonts/fonts.conf</include>
      ${lib.concatMapStringsSep "\n" (font: "<dir>${font}/share/fonts</dir>") fonts}
    </fontconfig>
  '';
  terminal = pkgs.symlinkJoin {
    name = "oninix-layer-kitty";
    paths = [ pkgs.kitty ];
    nativeBuildInputs = [ makeWrapper ];
    postBuild = ''
      wrapProgram "$out/bin/kitty" \
        --set-default __EGL_VENDOR_LIBRARY_FILENAMES "${pkgs.mesa}/share/glvnd/egl_vendor.d/50_mesa.json" \
        --set-default LIBGL_DRIVERS_PATH "${pkgs.mesa}/lib/dri" \
        --set-default LIBGL_ALWAYS_SOFTWARE 1
    '';
  };
  launch = "%S/oninix/layer/profile/bin/oninix-layer-run";
  service = description: command: extra: ''
    [Unit]
    Description=${description}
    PartOf=oninix-layer.target
    After=graphical-session.target

    [Service]
    ExecStart=${launch} ${command}
    ${extra}
  '';
  units = {
    "oninix-layer.target" = ''
      [Unit]
      Description=OniNix desktop layer
      PartOf=graphical-session.target
      Wants=oninix-theme.service oninix-panel.service oninix-notify-log.service
      Wants=oninix-idle.service oninix-dictation.service oninix-voice-profile.service oninix-notebook-reminders.service
      Wants=oninix-update-check.timer oninix-theme-schedule.timer caldash.timer
    '';
    "oninix-panel.service" = ''
      [Unit]
      Description=OniNix panels and Control Station
      ConditionEnvironment=WAYLAND_DISPLAY
      StartLimitIntervalSec=300
      StartLimitBurst=20
      PartOf=oninix-layer.target
      Conflicts=mako.service
      After=graphical-session.target oninix-theme.service mako.service

      [Service]
      Type=exec
      KillMode=control-group
      Environment=ONINIX_SINGLE_SHELL=1
      ExecStart=${launch} oninix-shell -n
      MemoryMax=4G
      Restart=on-failure
      RestartSec=3
    '';
    "oninix-theme.service" = service "Apply the OniNix desktop palette" "oninix-theme" ''
      Type=oneshot
      RemainAfterExit=yes
    '';
    "oninix-idle.service" = service "OniNix idle and lock actions" "sh -c 'exec \"$$ONINIX_SHARE/hypr/scripts/idle.sh\"'" ''
      Restart=always
      RestartSec=3s
    '';
    "oninix-notify-log.service" = service "Log notification arrivals and actions" "oninix-notify-log --watch" ''
      UMask=0077
      NoNewPrivileges=true
      Restart=on-failure
      RestartSec=5s
    '';
    "oninix-keep-awake.service" = service "Suspend automatic idle actions while the desktop is in use"
      "systemd-inhibit --what=idle --who=OniNix --why=Keep-awake sleep infinity" "";
    "oninix-dictation.service" = service "Hold-to-talk OniNix dictation" "oninix-dictation --serve" ''
      MemoryHigh=2G
      MemoryMax=4G
      UMask=0077
      NoNewPrivileges=yes
      Restart=on-failure
      RestartSec=3
    '';
    "oninix-voice-profile.service" = ''
      [Unit]
      Description=Pick a Whisper model for OniNix
      ConditionPathExists=!%S/oninix/voice.json
      PartOf=oninix-layer.target

      [Service]
      Type=oneshot
      ExecStart=${launch} oninix-voice-profile
      Nice=10
    '';
    "oninix-update-check.service" = service "Check for OniNix layer updates" "oninix-maintenance daily" ''
      Type=oneshot
      Nice=15
      IOSchedulingClass=idle
    '';
    "oninix-update-check.timer" = ''
      [Unit]
      Description=Check for OniNix layer updates
      PartOf=oninix-layer.target

      [Timer]
      OnActiveSec=15min
      OnUnitActiveSec=1h
      RandomizedDelaySec=10min
    '';
    "oninix-notebook-reminders.service" = service "Deliver OniNix Notebook reminders and timers" "oninix-notebook --watch" ''
      Restart=on-failure
      RestartSec=2
    '';
    "caldash.service" = service "Sync OniNix calendars" "oninix-calendar --sync" "Type=oneshot";
    "caldash.timer" = ''
      [Unit]
      Description=Refresh OniNix calendars
      PartOf=oninix-layer.target

      [Timer]
      OnActiveSec=5s
      OnUnitActiveSec=10min
    '';
    "oninix-theme-schedule.service" = service "Apply scheduled OniNix palette and night light" "oninix-theme-schedule" "Type=oneshot";
    "oninix-theme-schedule.timer" = ''
      [Unit]
      Description=Apply scheduled OniNix palette and night light
      PartOf=oninix-layer.target

      [Timer]
      OnActiveSec=1min
      OnUnitActiveSec=1min
      AccuracySec=1s
    '';
  };
  idleOverride = writeText "oninix-layer-idle.conf" ''
    [Service]
    ExecCondition=/usr/bin/flock -n %t/oninix-layer-session.lock /usr/bin/true
  '';
  portalsConf = writeText "hyprland-portals.conf" ''
    [preferred]
    default=hyprland;gtk
    org.freedesktop.impl.portal.FileChooser=folio;gtk
  '';
  mimeDefaults = writeText "hyprland-mimeapps.list" ''
    [Default Applications]
    inode/directory=folio.desktop
  '';
  integration = runCommand "oninix-layer-integration" { } ''
    mkdir -p "$out/bin" "$out/share/oninix-layer/systemd/user"
    cp ${./oninix-layer-session} "$out/bin/oninix-layer-session"
    cp ${./oninix-layer-compositor} "$out/bin/oninix-layer-compositor"
    cp ${./oninix-layer-ready} "$out/bin/oninix-layer-ready"
    cp ${./oninix-layer-run} "$out/bin/oninix-layer-run"
    cp ${./oninix-layer-dbus} "$out/bin/oninix-layer-dbus"
    cp ${../../oninix-install} "$out/bin/oninix-install"
    cp ${./environment} "$out/share/oninix-layer/environment"
    ln -s ${idleOverride} "$out/share/oninix-layer/hypridle.conf"
    ln -s ${fontConfig} "$out/share/oninix-layer/fonts.conf"
    chmod +x "$out/bin/"*
    mkdir -p "$out/share/oninix-layer/dbus-1/services" "$out/share/xdg-desktop-portal" "$out/share/applications"
    cp ${folio}/share/dbus-1/services/org.omarchy.folio.FileManager1.service \
      "$out/share/oninix-layer/dbus-1/services/org.freedesktop.FileManager1.service"
    cp ${folio}/share/dbus-1/services/org.freedesktop.impl.portal.desktop.folio.service \
      "$out/share/oninix-layer/dbus-1/services/org.freedesktop.impl.portal.desktop.folio.service"
    cp ${portalsConf} "$out/share/xdg-desktop-portal/hyprland-portals.conf"
    cp ${mimeDefaults} "$out/share/applications/hyprland-mimeapps.list"
    ${lib.concatStringsSep "\n" (lib.mapAttrsToList (file: content:
      "cp ${writeText file content} \"$out/share/oninix-layer/systemd/user/${file}\""
    ) units)}
  '';
in
buildEnv {
  name = "oninix-layer";
  paths = [ share terminal integration ] ++ apps.packages ++ (with pkgs; [
    quickshell fuzzel tmux xdg-utils imagemagick wl-clipboard cliphist grim slurp swappy wf-recorder
    hyprpicker (tesseract.override { enableLanguages = [ "eng" "rus" ]; }) zbar
    brightnessctl playerctl pavucontrol hyprsunset satty papirus-icon-theme cava libcanberra sound-theme-freedesktop
    libnotify glib jq bubblewrap gum nvd pciutils whisper-cpp ffmpeg-headless btop
  ]) ++ lib.optional (pkgs.config.allowUnfree or false) retrosmartIcons ++ extraPackages;
  pathsToLink = [ "/bin" "/share" ];
}

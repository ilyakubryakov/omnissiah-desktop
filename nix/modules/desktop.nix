{ config, lib, pkgs, ... }:
let
  cfg = config.oninix;
  share = pkgs.callPackage ../pkgs/share.nix { inherit (cfg.desktop) monoIcons; };
  apps = pkgs.callPackage ../pkgs/desktop-apps.nix { };
  inherit (apps) folio;
  retrosmartIcons = pkgs.callPackage ../pkgs/retrosmart-icon-theme.nix { };
  keyboardLayout = config.services.xserver.xkb.layout;
  browserThemeInput = "${config.users.users.${cfg.user.name}.home}/.local/state/theme/chrome-policy.json";
  browserThemePath = "opt/chrome/policies/recommended/oninix-theme.json";
in
lib.mkIf cfg.enable {
  programs.hyprland = {
    enable = true;
    withUWSM = true;
    package = lib.mkDefault (if cfg.titlebars.x11MoveResizePatch then pkgs.hyprland.overrideAttrs (old: {
      patches = (old.patches or [ ]) ++ [ ../pkgs/hyprland-x11-moveresize.patch ];
    }) else pkgs.hyprland);
  };
  services.xserver.xkb.layout = lib.mkDefault "us,ru";
  systemd.tmpfiles.rules = [ "x /tmp/.X11-unix/X*" "r! /tmp/.X11-unix/X*" ];
  environment.pathsToLink = [ "/share/oninix" "/share/hunspell" "/share/gsettings-schemas" ];
  environment.profileRelativeSessionVariables.XDG_DATA_DIRS = [
    "/share/gsettings-schemas/${pkgs.gsettings-desktop-schemas.name}"
  ];
  environment.sessionVariables = {
    ONINIX_SHARE = "/run/current-system/sw/share/oninix";
    ONINIX_DESKTOP_STYLE = cfg.desktop.defaultStyle;
    ONINIX_HYPR_EFFECTS = cfg.desktop.defaultEffects;
    DICPATH = "/run/current-system/sw/share/hunspell";
    ONINIX_XKB_LAYOUT = keyboardLayout;
    ONINIX_LAPTOP = if cfg.hardware.laptop then "1" else "0";
    ONINIX_LAPTOP_POWER = if cfg.laptopPower.enable then "1" else "0";
    ONINIX_MUSIC_VISUALIZER = if cfg.desktop.musicVisualizer then "1" else "0";
  };
  environment.extraInit = lib.mkAfter ''
    case ":$PATH:" in
      *":$HOME/.local/bin:"*) ;;
      *) export PATH="$PATH:$HOME/.local/bin" ;;
    esac
  '';
  environment.etc."environment.d/95-oninix-path.conf".text = ''
    PATH=$PATH:$HOME/.local/bin
  '';
  programs.hyprlock.enable = true;
  programs.gpu-screen-recorder.enable = lib.mkDefault cfg.desktop.gpuRecording;
  services.hypridle.enable = true;
  programs.dconf.enable = lib.mkDefault true;
  systemd.user.services.hypridle = {
    environment = {
      inherit (config.environment.sessionVariables) ONINIX_LAPTOP ONINIX_LAPTOP_POWER ONINIX_MUSIC_VISUALIZER;
    };
    path = [ config.services.hypridle.package pkgs.python3 pkgs.util-linux pkgs.procps pkgs.systemd "/run/current-system/sw" ];
    serviceConfig = {
      ExecStart = [ "" "${share}/share/oninix/hypr/scripts/idle.sh" ];
      Restart = "always";
      RestartSec = "3s";
    };
  };
  services.dbus.packages = [
    (pkgs.writeTextDir "share/dbus-1/services/org.freedesktop.Notifications.service" ''
      [D-BUS Service]
      Name=org.freedesktop.Notifications
      Exec=${pkgs.coreutils}/bin/false
      SystemdService=oninix-panel.service
    '')
    (pkgs.writeTextDir "share/dbus-1/services/org.freedesktop.FileManager1.service" ''
      [D-BUS Service]
      Name=org.freedesktop.FileManager1
      Exec=${folio}/bin/folio --file-manager-service
    '')
  ];
  systemd.user.services.oninix-notify-log = {
    description = "Log notification arrivals and actions";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    after = [ "graphical-session.target" ];
    path = [ config.systemd.package ];
    serviceConfig = {
      ExecStart = "${share}/bin/oninix-notify-log --watch";
      UMask = "0077";
      NoNewPrivileges = true;
      MemoryHigh = "128M";
      MemoryMax = "256M";
      Restart = "on-failure";
      RestartSec = "5s";
    };
  };
  qt = {
    enable = lib.mkDefault true;
    platformTheme = lib.mkDefault "qt5ct";
    style = lib.mkDefault "breeze";
  };
  xdg.portal.extraPortals = [ folio pkgs.xdg-desktop-portal-gtk ];
  xdg.portal.config = {
    common."org.freedesktop.impl.portal.FileChooser" = [ "folio" "gtk" ];
    hyprland = {
      default = [ "hyprland" "gtk" ];
      "org.freedesktop.impl.portal.FileChooser" = [ "folio" "gtk" ];
    };
  };
  xdg.mime.defaultApplications = {
    "inode/directory" = "folio.desktop";
    "application/pdf" = "signed.desktop";
  } // lib.genAttrs [
    "image/vnd.microsoft.icon" "video/vnd.avi" "audio/x-opus+ogg" "application/vnd.ms-asf"
    "image/jpeg" "image/png" "image/gif" "image/webp" "image/bmp" "image/tiff"
    "image/svg+xml" "image/x-icon" "image/x-tga" "image/x-portable-pixmap"
    "image/x-portable-graymap" "image/x-portable-bitmap" "image/x-xbitmap"
    "image/x-xpixmap" "image/heif" "image/heic" "image/avif" "image/jxl"
    "video/mp4" "video/x-matroska" "video/webm" "video/quicktime" "video/x-msvideo"
    "video/mpeg" "video/ogg" "video/x-flv" "video/x-ms-wmv" "video/3gpp" "video/3gpp2"
    "video/x-ms-asf" "video/x-ogm+ogg" "video/x-theora+ogg" "video/mp2t" "video/x-m4v"
    "application/ogg" "audio/mpeg" "audio/flac" "audio/ogg" "audio/x-wav" "audio/wav"
    "audio/mp4" "audio/aac" "audio/opus" "audio/x-vorbis+ogg" "audio/x-matroska"
  ] (_: "omaview.desktop");

  systemd.user.services.oninix-panel = {
    description = "OniNix panels, Control Station and desktop overlays";
    unitConfig = {
      ConditionEnvironment = "WAYLAND_DISPLAY";
      StartLimitIntervalSec = 300;
      StartLimitBurst = 20;
    };
    partOf = [ "graphical-session.target" ];
    after = [ "graphical-session.target" "oninix-theme.service" ];
    wants = [ "oninix-theme.service" ];
    path = [ "/run/wrappers" "/run/current-system/sw" ];
    environment = {
      inherit (config.environment.sessionVariables)
        ONINIX_DESKTOP_STYLE ONINIX_LAPTOP ONINIX_LAPTOP_POWER ONINIX_MUSIC_VISUALIZER;
      ONINIX_SINGLE_SHELL = "1";
    };
    serviceConfig = {
      Type = "exec";
      KillMode = "control-group";
      ExecStart = "${share}/bin/oninix-shell -n";
      MemoryHigh = "2G";
      MemoryMax = "4G";
      Restart = "on-failure";
      RestartSec = 3;
    };
  };
  systemd.user.services.oninix-vram-guard = lib.mkIf cfg.desktop.vramGuard {
    description = "Protect desktop VRAM from local models and recover a damaged panel";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    after = [ "wayland-session-waitenv.service" ];
    path = [ "/run/wrappers" "/run/current-system/sw" ];
    serviceConfig = {
      ExecStart = "${share}/bin/oninix-vram-guard";
      Restart = "on-failure";
      RestartSec = 5;
      Nice = 10;
      MemoryMax = "128M";
      NoNewPrivileges = true;
    };
  };
  systemd.user.services.oninix-theme = {
    description = "Apply the OniNix desktop palette";
    partOf = [ "graphical-session.target" ];
    after = [ "graphical-session.target" ];
    path = [ "/run/wrappers" "/run/current-system/sw" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    script = ''
      oninix-theme
      oninix-theme-schedule
    '';
  };
  systemd.user.services.oninix-notebook-reminders = {
    description = "Deliver OniNix Notebook reminders and timers";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    path = [ pkgs.libnotify ];
    serviceConfig = {
      ExecStart = "${share}/bin/oninix-notebook --watch";
      Restart = "on-failure";
      RestartSec = "2s";
    };
  };
  systemd.user.services.caldash = {
    description = "Sync OniNix calendars";
    partOf = [ "graphical-session.target" ];
    path = [ "/run/current-system/sw" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${share}/bin/oninix-calendar --sync";
    };
  };
  systemd.user.timers.caldash = {
    description = "Refresh OniNix calendars";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    timerConfig = {
      OnActiveSec = "5s";
      OnUnitActiveSec = "10min";
    };
  };
  systemd.user.services.oninix-keep-awake = {
    description = "Suspend automatic idle actions while the desktop is in use";
    partOf = [ "graphical-session.target" ];
    after = [ "graphical-session.target" ];
    serviceConfig.ExecStart = "${lib.getExe' pkgs.systemd "systemd-inhibit"} --what=idle --who=OniNix --why=Keep-awake ${lib.getExe' pkgs.coreutils "sleep"} infinity";
  };
  systemd.user.services.oninix-theme-schedule = {
    description = "Apply scheduled OniNix palette and night light";
    after = [ "oninix-theme.service" ];
    path = [ "/run/wrappers" "/run/current-system/sw" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${share}/bin/oninix-theme-schedule";
    };
  };
  systemd.user.timers.oninix-theme-schedule = {
    partOf = [ "graphical-session.target" ];
    timerConfig = {
      OnActiveSec = "1min";
      OnUnitActiveSec = "1min";
      AccuracySec = "1s";
    };
  };

  security.rtkit.enable = true;
  services.pipewire = {
    enable = true;
    alsa = {
      enable = true;
      support32Bit = lib.mkDefault pkgs.stdenv.hostPlatform.isx86_64;
    };
    pulse.enable = true;
  };

  security.polkit.enable = true;
  systemd.user.services.oninix-polkit-agent = {
    description = "OniNix desktop authorization prompts";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    after = [ "wayland-session-waitenv.service" ];
    before = [ "oninix-panel.service" ];
    serviceConfig = {
      ExecStart = "${pkgs.kdePackages.polkit-kde-agent-1}/libexec/polkit-kde-authentication-agent-1";
      Restart = "on-failure";
      RestartSec = "2s";
    };
  };

  services.avahi = {
    enable = lib.mkDefault true;
    nssmdns4 = lib.mkDefault true;
  };
  services.printing.enable = lib.mkDefault true;
  programs.system-config-printer.enable = lib.mkDefault config.services.printing.enable;
  hardware.sane = {
    enable = lib.mkDefault true;
    extraBackends = [ pkgs.sane-airscan ];
  };
  services.udisks2.enable = lib.mkDefault true;
  services.gvfs.enable = lib.mkDefault true;
  systemd.user.services.oninix-automount = lib.mkIf (cfg.hardware.autoMount && config.services.udisks2.enable) {
    description = "Mount removable media in the OniNix session";
    wantedBy = [ "graphical-session.target" ];
    partOf = [ "graphical-session.target" ];
    after = [ "wayland-session-waitenv.service" ];
    serviceConfig = {
      ExecStart = "${lib.getExe pkgs.udiskie} --automount --no-notify --no-tray";
      Restart = "on-failure";
      RestartSec = "2s";
    };
  };
  services.flatpak.enable = lib.mkDefault true;
  programs.chromium = {
    enable = true;
    extraOptsRecommended = {
      SpellcheckEnabled = true;
      SpellcheckLanguage = [ "en-US" "ru" ];
    };
  };

  environment.etc."${browserThemePath}".source = "/run/oninix-browser-theme/theme.json";
  systemd.paths.oninix-browser-theme = {
    wantedBy = [ "multi-user.target" ];
    pathConfig.PathChanged = browserThemeInput;
  };
  systemd.services.oninix-browser-theme = {
    description = "Publish the desktop palette as a recommended Chrome theme";
    wantedBy = [ "multi-user.target" ];
    path = [ pkgs.coreutils pkgs.diffutils pkgs.jq pkgs.util-linux ];
    serviceConfig = {
      Type = "oneshot";
      RuntimeDirectory = "oninix-browser-theme";
      RuntimeDirectoryPreserve = true;
      NoNewPrivileges = true;
    };
    script = ''
      input=$(timeout 2 runuser -u ${lib.escapeShellArg cfg.user.name} -- head -c 512 -- ${lib.escapeShellArg browserThemeInput} 2>/dev/null) || exit 0
      color=$(printf '%s' "$input" | jq -esr 'select(length == 1) | .[0].BrowserThemeColor | strings | select(test("^#[0-9A-Fa-f]{6}$"))') || exit 0
      file="$RUNTIME_DIRECTORY/theme.json"
      temp=$(mktemp "$RUNTIME_DIRECTORY/.theme.XXXXXX")
      trap 'rm -f "$temp"' EXIT
      jq -n --arg color "$color" '{BrowserThemeColor: $color}' > "$temp"
      if ! cmp -s "$temp" "$file"; then
        chmod 0644 "$temp"
        mv -f "$temp" "$file"
        touch -h /etc/${browserThemePath}
      fi
    '';
  };

  networking.networkmanager.plugins = [ pkgs.networkmanager-openvpn ];
  hardware.bluetooth.enable = true;
  services.blueman.enable = true;
  services.power-profiles-daemon.enable = true;
  services.upower.enable = true;

  fonts = {
    packages = with pkgs; [
      inter
      nerd-fonts.jetbrains-mono
      nerd-fonts.symbols-only
      noto-fonts
      noto-fonts-cjk-sans
      noto-fonts-color-emoji
      carlito
      caladea
      liberation_ttf
    ];
    fontconfig.defaultFonts = {
      sansSerif = [ "Inter" "Noto Sans" ];
      monospace = [ "JetBrainsMono Nerd Font" ];
      emoji = [ "Noto Color Emoji" ];
    };
  };

  environment.systemPackages = with pkgs; [
    share
    quickshell
    hyprsunset
    kitty
    fuzzel
    imagemagick
    wl-clipboard
    cliphist
    grim
    slurp
    hyprpicker
    (tesseract.override { enableLanguages = [ "eng" "rus" ]; })
    zbar
    brightnessctl
    playerctl
    alsa-utils
    pipewire.jack
    pavucontrol
    hunspell
    hunspellDicts.en_US
    hunspellDicts.ru_RU
    hyphenDicts.en_US
    networkmanagerapplet
    kdePackages.kio-extras
    kdePackages.breeze
    kdePackages.breeze-icons
    kdePackages.breeze-gtk
    kdePackages.kconfig
    papirus-icon-theme
    retrosmartIcons
    (symlinkJoin {
      name = "rofi-without-menu-entries";
      paths = [ rofi ];
      postBuild = "rm -r $out/share/applications";
    })
    libnotify
    glib
    gsettings-desktop-schemas
    libcanberra
    sound-theme-freedesktop
    satty
    swappy
    wf-recorder
  ] ++ apps.packages ++ lib.optional cfg.desktop.musicVisualizer pkgs.cava
    ++ lib.optional config.hardware.sane.enable pkgs.kdePackages.skanpage;
  environment.etc."oninix/brand-icons.json" = lib.mkIf cfg.desktop.monoIcons {
    source = "${share}/share/oninix/brand-icons.json";
  };
  environment.etc."oninix/mono-icons-python" = lib.mkIf cfg.desktop.monoIcons {
    source = "${share}/libexec/mono-icons-python";
  };
  environment.etc."oninix/mono-icons-magick" = lib.mkIf cfg.desktop.monoIcons {
    source = "${share}/libexec/mono-icons-magick";
  };
}

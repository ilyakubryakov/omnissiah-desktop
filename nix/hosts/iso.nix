{ config, lib, modulesPath, oninixSource, pkgs, ... }:
let
  installer = pkgs.callPackage ../installer {
    source = oninixSource;
  };
  gui = pkgs.writeShellScriptBin "oninix-install-gui" ''
    export ONINIX_INSTALLER=${installer}/bin/oninix-installer
    exec ${pkgs.quickshell}/bin/quickshell -p ${../setup}/Install.qml
  '';
  installerEntry = pkgs.makeDesktopItem {
    name = "oninix-installer";
    desktopName = "Install OniNix";
    comment = "Install OniNix to a local disk";
    exec = "oninix-install-gui";
    icon = "system-software-install";
    categories = [ "System" ];
  };
  partitionTools = with pkgs; [
    gparted ntfs3g exfatprogs dosfstools btrfs-progs e2fsprogs xfsprogs f2fs-tools mtools hdparm util-linux parted
  ];
  partitionEditor = pkgs.writeShellApplication {
    name = "oninix-gparted";
    runtimeInputs = partitionTools ++ [ pkgs.coreutils ];
    text = ''
      if [ "$(id -u)" -ne 0 ]; then
        exec /run/wrappers/bin/sudo --preserve-env=WAYLAND_DISPLAY,DISPLAY,XDG_RUNTIME_DIR,XAUTHORITY -- "$0" "$@"
      fi
      runtime=''${XDG_RUNTIME_DIR:-}
      if [ -z "$runtime" ] || [ "$runtime" = /run/user/0 ]; then
        runtime=/run/user/''${SUDO_UID:-1000}
      fi
      export XDG_RUNTIME_DIR=$runtime
      if [ -z "''${WAYLAND_DISPLAY:-}" ]; then
        WAYLAND_DISPLAY=$(basename "$(find "$runtime" -maxdepth 1 -name 'wayland-*' ! -name '*.lock' -print -quit)")
        export WAYLAND_DISPLAY
      fi
      export GDK_BACKEND=wayland,x11 GSETTINGS_BACKEND=memory NO_AT_BRIDGE=1
      exec gparted "$@"
    '';
  };
  partitionEditorEntry = pkgs.makeDesktopItem {
    name = "oninix-gparted";
    desktopName = "GParted";
    comment = "Partition editor for preparing OniNix next to another system";
    exec = "oninix-gparted";
    icon = "gparted";
    categories = [ "System" ];
  };
in
{
  imports = [ "${modulesPath}/installer/cd-dvd/installation-cd-base.nix" ];

  oninix = {
    enable = true;
    user = {
      name = "nixos";
      description = "OniNix Live";
    };
  };

  system.nixos.distroName = "OniNix";
  networking.hostName = "oninix-live";
  services.displayManager.autoLogin.user = "nixos";
  services.udisks2.enable = true;

  environment.systemPackages = [ gui installerEntry installer partitionEditor partitionEditorEntry ] ++ partitionTools;

  image.baseName = lib.mkForce "oninix-${config.system.nixos.label}-${pkgs.stdenv.hostPlatform.system}";
  isoImage = {
    # The live session must work offline. Ship the exact output the deferred
    # service will realise, without adding build dependencies to the ISO.
    storeContents = lib.optional config.oninix.titlebars.enable
      (pkgs.callPackage ../pkgs/hyprland-titlebars.nix {
        hyprland = config.programs.hyprland.package;
      });
    volumeID = "oninix-${config.system.nixos.release}-${pkgs.stdenv.hostPlatform.uname.processor}";
    grubTheme = config.boot.loader.grub.theme;
    squashfsCompression = "zstd -Xcompression-level 15";
  };

  boot.supportedFilesystems.zfs = lib.mkForce false;

  boot.initrd.systemd.services.oninix-boot-source = {
    description = "Record the live boot medium";
    requiredBy = [ "initrd.target" ];
    before = [ "copytoram.service" "initrd-switch-root.target" ];
    unitConfig.RequiresMountsFor = "/sysroot/iso";
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    path = [ pkgs.coreutils pkgs.gnused config.boot.initrd.systemd.package.util-linux config.boot.initrd.systemd.package ];
    script = ''
      record=/sysroot/var/lib/oninix-boot-source
      mkdir -p /sysroot/var/lib
      : > "$record"
      resolve() {
        name=$1
        base=/sys/class/block/$name
        [ -e "$base" ] || return 0
        if [ -e "$base/partition" ]; then
          resolve "$(basename "$(dirname "$(readlink -f "$base")")")"
          return 0
        fi
        if [ -e "$base/loop/backing_file" ]; then
          file=$(cat "$base/loop/backing_file")
          dev=$(findmnt -n -o SOURCE --target "$file" | cut -d'[' -f1)
          case $dev in /dev/*) resolve "$(basename "$(readlink -f "$dev")")" ;; esac
          return 0
        fi
        if [ -n "$(ls "$base/slaves" 2>/dev/null)" ]; then
          for slave in "$base"/slaves/*; do resolve "$(basename "$slave")"; done
          return 0
        fi
        seq=$(cat "$base/diskseq" 2>/dev/null || true)
        size=$(cat "$base/size")
        props=$(udevadm info -q property -n "/dev/$name" 2>/dev/null || true)
        serial=$(printf '%s\n' "$props" | sed -n 's/^ID_SERIAL_SHORT=//p' | head -n 1)
        wwn=$(printf '%s\n' "$props" | sed -n 's/^ID_WWN=//p' | head -n 1)
        if [ -n "$seq" ]; then printf '%s\t%s\t%s\t%s\n' "$seq" "$size" "$serial" "$wwn" >> "$record"; fi
      }
      source=$(findmnt -n -o SOURCE --target /sysroot/iso)
      resolve "$(basename "$(readlink -f "$source")")"
      if [ ! -s "$record" ]; then readlink -f "$source" > "$record" || echo "$source" > "$record"; fi
    '';
  };

  system.installer.channel.enable = false;
  documentation.enable = lib.mkForce false;
  documentation.nixos.enable = lib.mkForce false;
  nixpkgs.overlays = [ (_final: prev: {
    gparted = prev.symlinkJoin {
      name = "gparted-without-launcher-${prev.gparted.version}";
      paths = [ prev.gparted ];
      postBuild = "rm -rf $out/share/applications";
      meta.mainProgram = "gparted";
    };
    speechd = prev.speechd.override {
      espeak = prev.espeak.override { mbrolaSupport = false; };
    };
  }) ];
  nix.settings.auto-optimise-store = lib.mkForce false;
  services.fwupd.enable = lib.mkForce false;
  services.fstrim.enable = lib.mkForce false;
  systemd.user.timers.oninix-update-check.enable = false;
}

{ config, lib, pkgs, ... }:
let
  cfg = config.oninix;
  power = cfg.laptopPower;
  helper = pkgs.runCommand "oninix-charge-helper" { } ''
    install -Dm755 ${../scripts/oninix-charge-helper.py} "$out/libexec/oninix-charge-helper.py"
    substituteInPlace "$out/libexec/oninix-charge-helper.py" \
      --replace-fail "'@iw@'" "'${pkgs.iw}/bin/iw'" \
      --replace-fail "'@framework_tool@'" "'${pkgs.framework-tool}/bin/framework_tool'"
    mkdir -p "$out/bin"
    cat > "$out/bin/oninix-charge-helper" <<SCRIPT
    #!${pkgs.runtimeShell}
    exec ${pkgs.python3}/bin/python3 -I "$out/libexec/oninix-charge-helper.py" "\$@"
    SCRIPT
    chmod 0755 "$out/bin/oninix-charge-helper"
  '';
  gate = pkgs.writeShellScript "oninix-power-gate" ''
    ${config.systemd.package}/bin/systemd-ac-power && exit 0
    [ "$3" -gt 0 ] || exit 1
    dir="$1/oninix-power"
    stamp="$dir/gate-$2"
    now=$(${pkgs.coreutils}/bin/date +%s)
    last=$(${pkgs.coreutils}/bin/cat "$stamp" 2>/dev/null || echo 0)
    case "$last" in ""|*[!0-9]*) last=0 ;; esac
    [ $((now - last)) -ge "$3" ] || exit 1
    ${pkgs.coreutils}/bin/mkdir -p -m 0700 "$dir"
    printf '%s\n' "$now" > "$stamp"
  '';
  batteryIntervals = {
    caldash = 1800;
    oninix-theme-schedule = 1800;
    oninix-doctor = 3600;
    oninix-update-check = 0;
  };
in
{
  options.oninix.laptopPower = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = cfg.hardware.laptop;
      defaultText = lib.literalExpression "config.oninix.hardware.laptop";
      description = "Apply battery power policy and enable local charge controls.";
    };
    runtimePM = lib.mkEnableOption "runtime power management for additional PCI and USB devices";
  };

  config = lib.mkIf (cfg.enable && power.enable) {
    environment.systemPackages = [ helper pkgs.iw pkgs.power-profiles-daemon ]
      ++ lib.optional config.hardware.i2c.enable pkgs.ddcutil;
    security.polkit.enablePkexecWrapper = true;
    security.polkit.extraConfig = ''
      polkit.addRule(function(action, subject) {
        if (action.id !== "org.freedesktop.policykit.exec" || !subject.local || !subject.active
            || subject.user !== ${builtins.toJSON cfg.user.name}) return;
        const program = action.lookup("program");
        if (program === "${helper}/bin/oninix-charge-helper"
            || program === "/run/current-system/sw/bin/oninix-charge-helper")
          return polkit.Result.YES;
      });
    '';

    services.udev.extraRules = lib.mkIf power.runtimePM ''
      ACTION!="add", GOTO="oninix_rpm_end"
      SUBSYSTEM=="pci", ATTR{class}=="0x0108*|0x0280*|0x03*", GOTO="oninix_rpm_end"
      SUBSYSTEM=="pci", TEST=="power/control", ATTR{power/control}="auto", GOTO="oninix_rpm_end"
      SUBSYSTEM!="usb", GOTO="oninix_rpm_end"
      ENV{DEVTYPE}!="usb_device", GOTO="oninix_rpm_end"
      ENV{ID_USB_INTERFACES}=="*:03????:*|*:01????:*|*:0e????:*|*:e00101:*", GOTO="oninix_rpm_end"
      TEST=="power/control", ATTR{power/control}="auto"
      LABEL="oninix_rpm_end"
    '';
    networking.networkmanager.settings.connection."wifi.powersave" = lib.mkDefault 1;

    systemd.user.services = lib.mapAttrs (name: seconds: {
      serviceConfig.ExecCondition = [ "${gate} %t ${name} ${toString seconds}" ];
    }) batteryIntervals // {
      oninix-power-policy = {
        description = "Laptop power policy and battery history";
        wantedBy = [ "graphical-session.target" ];
        partOf = [ "graphical-session.target" ];
        after = [ "wayland-session-waitenv.service" ];
        path = [ "/run/wrappers" "/run/current-system/sw" ];
        serviceConfig = {
          ExecStart = "/run/current-system/sw/bin/oninix-battery daemon";
          RuntimeDirectory = "oninix-power";
          RuntimeDirectoryMode = "0700";
          RuntimeDirectoryPreserve = "yes";
          Restart = "on-failure";
          RestartSec = "5s";
          UMask = "0077";
          Nice = 5;
          MemoryMax = "128M";
        };
      };
    };
    systemd.services = lib.genAttrs [ "nix-gc" "fwupd-refresh" "fstrim" ] (_: {
      unitConfig.ConditionACPower = true;
    });
  };
}

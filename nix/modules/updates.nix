{ config, lib, pkgs, ... }:
let
  share = pkgs.callPackage ../pkgs/share.nix { inherit (config.oninix.desktop) monoIcons; };
in
lib.mkIf config.oninix.enable {
  systemd.tmpfiles.rules = [ "f /run/oninix-system-update.lock 0666 root root -" ];

  systemd.services.oninix-migrate = {
    description = "Run OniNix system state migrations";
    wantedBy = [ "multi-user.target" ];
    after = [ "local-fs.target" ];
    restartTriggers = [ share ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = "${share}/bin/oninix-migrate system";
      SuccessExitStatus = "0 1";
      Nice = 15;
    };
  };
  systemd.user.services.oninix-migrate = {
    description = "Run OniNix per-user state migrations";
    wantedBy = [ "default.target" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${share}/bin/oninix-migrate user";
      SuccessExitStatus = "0 1";
      Nice = 15;
    };
  };

  systemd.user.services.oninix-update-check = {
    description = "Daily OniNix update check";
    path = [ "/run/wrappers" "/run/current-system/sw" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "/run/current-system/sw/bin/oninix-maintenance daily";
      Nice = 15;
      IOSchedulingClass = "idle";
    };
  };
  systemd.user.timers.oninix-update-check = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnStartupSec = "15min";
      OnUnitActiveSec = "1h";
      RandomizedDelaySec = "10min";
    };
  };
}

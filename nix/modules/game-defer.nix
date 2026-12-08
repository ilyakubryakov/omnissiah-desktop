{ config, lib, pkgs, utils, ... }:
let
  cfg = config.oninix;
  systemState = "/var/lib/oninix-game-deferred";
  userState = "%S/oninix-game-deferred";
  systemctl = "${config.systemd.package}/bin/systemctl";
  gameActive = pkgs.writeScript "oninix-game-active" ''
    #!${lib.getExe pkgs.python3}
    import json
    import os
    import pwd
    import stat
    import sys
    from contextlib import ExitStack

    try:
        uid = pwd.getpwnam(sys.argv[1]).pw_uid if len(sys.argv) > 1 else os.getuid()
        with ExitStack() as stack:
            path = f"/run/user/{uid}/oninix-desktop"
            directory = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, directory)
            fd = os.open("mode.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            limit = 1024 * 1024
            if not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_size > limit:
                sys.exit(1)
            mode = json.loads(os.read(fd, limit + 1))
            sys.exit(0 if isinstance(mode, dict) and mode.get("name") == "game" else 1)
    except (OSError, KeyError, ValueError, RecursionError):
        sys.exit(1)
  '';
  systemGame = "${gameActive} ${lib.escapeShellArg cfg.user.name}";
  queue = scope: state: check: units: retired:
    let
      ctl = "${systemctl}${lib.optionalString (scope == "user") " --user"}";
      defer = pkgs.writeShellScript "oninix-defer-${scope}" ''
        if ${check}; then
          umask 077
          mkdir -p -- "$1" || exit 255
          (
            ${pkgs.util-linux}/bin/flock 9 || exit 255
            : > "$1/$2" || exit 255
          ) 9>"$1.lock" || exit 255
          printf '%s waits until Game mode ends.\n' "$2"
          exit 1
        fi
      '';
      result = pkgs.writeShellScript "oninix-result-${scope}" ''
        case "''${SERVICE_RESULT:-}" in exec-condition|"") exit 0 ;; esac
        [ -d "$1" ] || exit 0
        (
          ${pkgs.util-linux}/bin/flock 9 || exit 1
          marker="$1/$2"
          [ -f "$marker" ] || exit 0
          if [ "$SERVICE_RESULT" = success ]; then
            ${pkgs.coreutils}/bin/rm -f -- "$marker"
          else
            printf 'failed\n' >> "$marker"
            if [ "$(${pkgs.coreutils}/bin/wc -l < "$marker")" -ge 3 ]; then
              ${pkgs.coreutils}/bin/rm -f -- "$marker"
              printf '<4>%s failed three times after Game mode. Waiting for the regular timer.\n' "$2"
            fi
          fi
        ) 9>"$1.lock"
      '';
      catchUp = pkgs.writeShellScript "oninix-catch-up-${scope}" ''
        disarm() {
          (
            ${pkgs.util-linux}/bin/flock 9 || exit
            shopt -s nullglob
            set -- "$queue"/*
            if [ "$#" -eq 0 ]; then
              ${ctl} --no-block stop oninix-game-catch-up.timer
            fi
          ) 9>"$queue.lock"
        }
        queue="$1"
        trap disarm EXIT
        (
          ${pkgs.util-linux}/bin/flock 9 || exit
          for name in ${lib.escapeShellArgs retired}; do
            ${pkgs.coreutils}/bin/rm -f -- "$queue/$name"
          done
        ) 9>"$queue.lock"
        for unit in ${lib.escapeShellArgs units}; do
          [[ -f "$queue/$unit" ]] || continue
          if ${check}; then exit 0; fi
          case "$unit" in
            btrfs-scrub@*|oninix-backup-check)
              ${ctl} start --no-block -- "$unit.service" || true
              ;;
            *)
              ${ctl} start --wait -- "$unit.service" ||
                printf '<4>%s failed after Game mode\n' "$unit"
              ;;
          esac
        done
      '';
      privileged = lib.optionalString (scope == "system") "+";
    in
    {
      condition = name: lib.mkBefore [ "${privileged}${defer} \"${state}\" ${name}" ];
      result = name: lib.mkAfter [ "${privileged}${result} \"${state}\" ${name}" ];
      service = {
        description = "Run ${scope} maintenance deferred by Game mode";
        serviceConfig = {
          Type = "oneshot";
          ExecStart = "${catchUp} \"${state}\"";
          TimeoutStartSec = "infinity";
          LogLevelMax = "notice";
        };
      };
      path = {
        wantedBy = [ "paths.target" ];
        pathConfig = {
          DirectoryNotEmpty = state;
          Unit = "oninix-game-catch-up.timer";
        };
      };
      timer.timerConfig = {
        OnActiveSec = "1min";
        OnUnitInactiveSec = "5min";
        AccuracySec = "10s";
      };
    };
  backups = lib.optionals cfg.backup.enable [ "oninix-backup" "oninix-backup-check" ];
  scheduled = backups
    ++ lib.optional config.nix.gc.automatic "nix-gc"
    ++ lib.optional config.nix.optimise.automatic "nix-optimise"
    ++ lib.optional config.services.fstrim.enable "fstrim"
    ++ lib.optional config.services.fwupd.enable "fwupd-refresh";
  scrub = config.services.btrfs.autoScrub;
  scrubUnits = lib.optionals scrub.enable (map (fs: "btrfs-scrub@${utils.escapeSystemdPath fs}") scrub.fileSystems);
  knownSystemJobs = [ "oninix-backup" "oninix-backup-check" "nix-gc" "nix-optimise" "fstrim" "fwupd-refresh" ];
  systemQueue = queue "system" systemState systemGame (scheduled ++ scrubUnits) (lib.subtractLists scheduled knownSystemJobs);
  agentJobs = lib.optionals cfg.agents.enable [ "fleetwright-ledger" "fleetwright-search" ];
  userJobs = [ "oninix-update-check" ] ++ agentJobs;
  retiredJobs = lib.optionals (!cfg.agents.enable) [ "fleetwright-ledger" "fleetwright-search" ];
  userQueue = queue "user" userState "${gameActive}" userJobs retiredJobs;
in
lib.mkIf cfg.enable {
  systemd.services = lib.genAttrs scheduled (name: {
    serviceConfig = {
      ExecCondition = systemQueue.condition name;
      ExecStopPost = systemQueue.result name;
    } // lib.optionalAttrs (name == "nix-optimise") {
      Type = lib.mkDefault "oneshot";
    };
  }) // lib.optionalAttrs scrub.enable {
    "btrfs-scrub@".serviceConfig = {
      ExecCondition = systemQueue.condition "btrfs-scrub@%i";
      ExecStopPost = systemQueue.result "btrfs-scrub@%i";
    };
  } // {
    oninix-game-catch-up = systemQueue.service;
  };
  systemd.paths.oninix-game-catch-up = systemQueue.path;
  systemd.timers.oninix-game-catch-up = systemQueue.timer;

  systemd.user.services = lib.genAttrs userJobs (name: {
    serviceConfig = {
      ExecCondition = userQueue.condition name;
      ExecStopPost = userQueue.result name;
    };
  }) // {
    oninix-game-catch-up = userQueue.service;
  };
  systemd.user.paths.oninix-game-catch-up = userQueue.path // { wantedBy = [ "default.target" ]; };
  systemd.user.timers.oninix-game-catch-up = userQueue.timer;
}

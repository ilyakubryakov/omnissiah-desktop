{ config, lib, pkgs, ... }:
let
  cfg = config.oninix;
  agents = cfg.agents;
  forgebraid = cfg.forgebraid.package;
  fleetwright = pkgs.callPackage ../pkgs/fleetwright.nix { };
  tool = pkgs.callPackage ../pkgs/oninix-agents.nix {
    inherit fleetwright;
    vaultPath = agents.vaultPath;
    configDocs = ../template;
  };
  instructions = ../agents;
  system = "/etc/oninix/agents";
  referenceFiles = [ "system.md" "reference/options.md" "reference/safe-change.md" "reference/tools.md" "reference/fleetwright.md" ];
  skills = [ "oninix-system-change" "oninix-fleet-workflow" ];
  toml = pkgs.formats.toml { };
  codexPointer = "This is an OniNix computer. Before you change the system or use the notes vault, read ${system}/system.md. It is managed by the system and updated with OniNix.";
  job = name: description: command: {
    inherit description;
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${fleetwright}/bin/${command}";
      UMask = "0077";
      TimeoutStartSec = "10min";
      Nice = 10;
      IOSchedulingClass = "idle";
      StandardOutput = "journal";
      StandardError = "journal";
    };
  };
  timer = description: {
    inherit description;
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnCalendar = "hourly";
      Persistent = true;
      RandomizedDelaySec = 60;
    };
  };
in
{
  options.oninix.forgebraid.package = lib.mkOption {
    type = lib.types.package;
    description = "ForgeBraid package for this host. The OniNix flake supplies the pinned release.";
  };

  options.oninix.agents = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = cfg.features.ai;
      defaultText = lib.literalExpression "config.oninix.features.ai";
      description = ''
        Set up the Fleetwright config, starter notes and hourly search and ledger timers.
        The base OS includes ForgeBraid and Fleetwright even when this option is off.
        User units left by an earlier Fleetwright install.sh shadow the units of this
        module; remove them with ./install.sh --uninstall.
      '';
    };
    instructions.enable = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = ''
        System-wide instruction files for coding agents. Off by default, so that updating never takes over
        machine-wide agent policy: the installer writes `oninix.agents.instructions.enable = true;` when you choose
        the AI set, and anyone else turns it on with that line. With this on, OniNix owns
        /etc/claude-code/CLAUDE.md, the skills oninix-system-change and oninix-fleet-workflow under
        /etc/claude-code/.claude/skills and /etc/codex/skills, and /etc/codex/config.toml. A hand-made file at
        one of those paths is replaced at activation and is not restored when this is turned off.
        To keep your own, set this to false, or define the same environment.etc entry in settings.nix:
        your definition wins over OniNix's. An override that supplies only `text` or `source` still gets mode
        0444, so the file is installed as a read-only copy; set `mode` in your entry to change that. A developer_instructions value in a user's ~/.codex/config.toml
        replaces the OniNix pointer.
      '';
    };
    vaultPath = lib.mkOption {
      type = lib.types.strMatching "(~|/)[^\n\r\"\\\\]*";
      default = "~/Vault";
      description = "Where the first seed creates the notes folder, with the starter notes, if no Fleetwright config exists yet. Later changes belong in ~/.config/fleetwright/config.toml; changing this option does not move anything.";
    };
  };

  config = lib.mkIf cfg.enable (lib.mkMerge [
    {
      environment.systemPackages = [ forgebraid fleetwright ];
      environment.etc = lib.listToAttrs (map (file: {
        name = "oninix/agents/${baseNameOf file}";
        value = { source = lib.mkDefault "${instructions}/${file}"; mode = lib.mkDefault "0444"; };
      }) referenceFiles);
    }

    (lib.mkIf agents.instructions.enable {
      environment.etc = {
        "claude-code/CLAUDE.md" = { source = lib.mkDefault "${instructions}/system.md"; mode = lib.mkDefault "0444"; };
        "codex/config.toml" = {
          source = lib.mkDefault (toml.generate "oninix-codex-config.toml" { developer_instructions = codexPointer; });
          mode = lib.mkDefault "0444";
        };
      } // lib.listToAttrs (lib.concatMap (name: map (root: {
        name = "${root}/${name}/SKILL.md";
        value = { source = lib.mkDefault "${instructions}/skills/${name}/SKILL.md"; mode = lib.mkDefault "0444"; };
      }) [ "claude-code/.claude/skills" "codex/skills" ]) skills);
    })

    (lib.mkIf agents.enable {
      environment.systemPackages = [ tool ];
      systemd.user.services = {
        oninix-agents-seed = {
          description = "Create the per-user agent files that are missing";
          wantedBy = [ "default.target" ];
          serviceConfig = {
            Type = "oneshot";
            TimeoutStartSec = "2min";
            ExecStart = "${tool}/bin/oninix-agents seed";
            RemainAfterExit = true;
          };
        };
        fleetwright-ledger = job "ledger" "Fleetwright ledger import" "agent-ledger import";
        fleetwright-search = job "search" "Fleetwright search index" "fleet-search index";
      };
      systemd.user.timers = {
        fleetwright-ledger = timer "Hourly Fleetwright ledger import";
        fleetwright-search = timer "Hourly Fleetwright search index";
      };
    })
  ]);
}

{ config, lib, pkgs, ... }:
let
  cfg = config.oninix;
  agents = cfg.agents;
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
    after = [ "oninix-agents-seed.service" ];
    wants = [ "oninix-agents-seed.service" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = "${fleetwright}/bin/${command}";
      UMask = "0077";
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
  options.oninix.agents = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = cfg.features.ai;
      defaultText = lib.literalExpression "config.oninix.features.ai";
      description = ''
        The Fleetwright agent harness (agent launcher, note search, usage ledger, review and budget tools),
        system-wide instructions for Claude Code and Codex, and a starter notes vault. It follows the AI set
        because that set installs the agent CLIs.
      '';
    };
    vaultPath = lib.mkOption {
      type = lib.types.strMatching "(~|/)[^\n\r\"\\\\]*";
      default = "~/Vault";
      description = "Notes folder that fleet-search indexes. The starter vault is copied there once if the folder is empty or missing.";
    };
  };

  config = lib.mkIf (cfg.enable && agents.enable) {
    environment.systemPackages = [ fleetwright tool ];

    environment.etc = lib.listToAttrs (map (file: {
      name = "oninix/agents/${baseNameOf file}";
      value = { source = "${instructions}/${file}"; mode = "0444"; };
    }) referenceFiles) // {
      "claude-code/CLAUDE.md" = { source = "${instructions}/system.md"; mode = "0444"; };
      "codex/config.toml" = { source = toml.generate "oninix-codex-config.toml" { developer_instructions = codexPointer; }; mode = "0444"; };
    } // lib.listToAttrs (map (name: {
      name = "claude-code/.claude/skills/${name}/SKILL.md";
      value = { source = "${instructions}/skills/${name}/SKILL.md"; mode = "0444"; };
    }) skills);

    systemd.user.services = {
      oninix-agents-seed = {
        description = "Create the per-user agent files that are missing";
        wantedBy = [ "default.target" ];
        serviceConfig = {
          Type = "oneshot";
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
  };
}

{
  description = "OniNix: a Hyprland desktop distribution on NixOS";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    disko = {
      url = "github:nix-community/disko";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { self, nixpkgs, disko, ... }:
    let
      system = "x86_64-linux";
      lib = nixpkgs.lib;
      pkgs = nixpkgs.legacyPackages.${system};
      gamingTitlebars = (lib.nixosSystem {
        inherit system;
        modules = [
          self.nixosModules.default
          {
            oninix = {
              enable = true;
              user.name = "demo";
              features.gaming = true;
              titlebars.enable = true;
            };
          }
        ];
      }).config;
      patchedHyprland = gamingTitlebars.programs.hyprland.package;
      agentSystem = ai: extra: lib.nixosSystem {
        inherit system;
        modules = [
          self.nixosModules.default
          { oninix = { enable = true; user.name = "demo"; features.ai = ai; }; }
          extra
        ];
      };
      agentsOn = agentSystem true { };
      agentsOff = agentSystem false { };
      agentsForced = agentSystem false { oninix.agents.enable = true; };
      agentsExplicitOff = agentSystem true { oninix.agents.enable = false; };
      optionPaths = prefix: set: lib.concatLists (lib.mapAttrsToList (name: value:
        if lib.isOption value then [ (lib.concatStringsSep "." (prefix ++ [ name ])) ]
        else if lib.isAttrs value then optionPaths (prefix ++ [ name ]) value
        else [ ]) set);
      documentedOptions = lib.concatMap (span:
        let found = builtins.match "(oninix\\.[A-Za-z0-9.]+)" span; in lib.optional (found != null) (builtins.head found))
        (lib.splitString "`" (builtins.readFile ./nix/agents/reference/options.md));
      hasUnit = config: kind: name: builtins.hasAttr name config.systemd.user.${kind};
    in
    {
      nixosModules.default = import ./nix/modules;
      nixosModules.oninix = self.nixosModules.default;

      templates.default = {
        path = ./nix/template;
        description = "An OniNix machine";
      };

      nixosConfigurations.demo = lib.nixosSystem {
        inherit system;
        modules = [
          disko.nixosModules.disko
          self.nixosModules.default
          ./nix/hosts/demo.nix
        ];
      };

      nixosConfigurations.iso = lib.nixosSystem {
        inherit system;
        specialArgs = {
          inherit disko;
          oninixSource = self.outPath;
        };
        modules = [
          self.nixosModules.default
          ./nix/hosts/iso.nix
        ];
      };

      packages.${system} = {
        iso = self.nixosConfigurations.iso.config.system.build.isoImage;
        layer = nixpkgs.legacyPackages.${system}.callPackage ./nix/layer/package.nix { };
        fleetwright = pkgs.callPackage ./nix/pkgs/fleetwright.nix { };
      };
      checks.${system} = {
        demo = self.nixosConfigurations.demo.config.system.build.toplevel;
        tests = pkgs.callPackage ./nix/checks.nix { };
        fleetwright = self.packages.${system}.fleetwright;
        agents-module =
          let
            on = agentsOn.config;
            etc = on.environment.etc;
            jobs = [ "fleetwright-ledger" "fleetwright-search" ];
            sorted = lib.sort lib.lessThan;
          in
          assert on.oninix.agents.enable;
          assert !agentsOff.config.oninix.agents.enable;
          assert agentsForced.config.oninix.agents.enable;
          assert !agentsExplicitOff.config.oninix.agents.enable;
          assert lib.all (name: etc ? ${name}) [
            "claude-code/CLAUDE.md"
            "codex/config.toml"
            "claude-code/.claude/skills/oninix-system-change/SKILL.md"
            "claude-code/.claude/skills/oninix-fleet-workflow/SKILL.md"
            "oninix/agents/system.md"
            "oninix/agents/options.md"
            "oninix/agents/safe-change.md"
            "oninix/agents/tools.md"
            "oninix/agents/fleetwright.md"
          ];
          assert lib.all (name: hasUnit on "services" name && hasUnit on "timers" name) jobs;
          assert hasUnit on "services" "oninix-agents-seed";
          assert lib.all (name: on.systemd.user.services.${name}.serviceConfig ? ExecCondition) jobs;
          assert lib.all (config: !(lib.any (name: hasUnit config "services" name || hasUnit config "timers" name) jobs)) [ agentsOff.config agentsExplicitOff.config ];
          assert lib.all (config: !(builtins.hasAttr "claude-code/CLAUDE.md" config.environment.etc || builtins.hasAttr "codex/config.toml" config.environment.etc)) [ agentsOff.config agentsExplicitOff.config ];
          assert lib.all (name: hasUnit agentsForced.config "timers" name) jobs;
          assert sorted (lib.unique documentedOptions) == sorted (optionPaths [ "oninix" ] agentsOn.options.oninix);
          pkgs.writeText "oninix-agents-module-evaluated" (builtins.concatStringsSep "\n" (sorted documentedOptions));
        gaming-titlebars =
          assert gamingTitlebars.oninix.titlebars.x11MoveResizePatch;
          assert builtins.elem ./nix/pkgs/hyprland-x11-moveresize.patch patchedHyprland.patches;
          pkgs.writeText "oninix-gaming-titlebars-evaluated" (builtins.unsafeDiscardStringContext patchedHyprland.drvPath);
      };
    };
}

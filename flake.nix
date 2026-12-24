{
  description = "OniNix: a Hyprland desktop distribution on NixOS";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    forgebraid = {
      url = "github:ilyakubryakov/forgebraid/00e4c908f6a901b51512de011f369a33b3474b53";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    disko = {
      url = "github:nix-community/disko";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { self, nixpkgs, disko, forgebraid, ... }:
    let
      system = "x86_64-linux";
      lib = nixpkgs.lib;
      pkgs = nixpkgs.legacyPackages.${system};
      # Removal plans include the process scan result. Avoid unrelated test
      # subprocesses entering and leaving /proc between review and confirmation.
      forgeBraidFor = host: forgebraid.packages.${host}.forgebraid.overrideAttrs (old: {
        dontUseCargoParallelTests = true;
        # The Iced layout tests use the default font at fixed pixel widths.
        # Expose only DejaVu Sans so fallback order cannot select a monospace face.
        preCheck = ''
          export HOME="$TMPDIR"
          mkdir -p "$HOME/.fonts"
          fonts=${nixpkgs.legacyPackages.${host}.dejavu_fonts}/share/fonts/truetype
          for face in DejaVuSans.ttf DejaVuSans-Bold.ttf; do
            test -r "$fonts/$face"
            ln -s "$fonts/$face" "$HOME/.fonts/"
          done
          export FONTCONFIG_FILE="$HOME/check-fonts.conf"
          echo "<fontconfig><dir>$HOME/.fonts</dir></fontconfig>" > "$FONTCONFIG_FILE"
        '';
        # The CLI explains a rejected confirmation on stdout.
        patches = (old.patches or [ ]) ++ [ ./nix/pkgs/forgebraid-remove-diagnostics.patch ];
      });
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
      agentsOn = agentSystem true { oninix.agents.instructions.enable = true; };
      agentsAiDefault = agentSystem true { };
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
      agentsInstructionsOff = agentsAiDefault;
      agentsOwnFiles = agentSystem true {
        oninix.agents.instructions.enable = true;
        environment.etc."codex/config.toml".text = "model = \"own\"\n";
        environment.etc."claude-code/CLAUDE.md".text = "own policy\n";
      };
      firstWord = text: builtins.head (lib.splitString " " text);
      systemCatchUp = config: firstWord config.systemd.services.oninix-game-catch-up.serviceConfig.ExecStart;
      catchUp = config: firstWord config.systemd.user.services.oninix-game-catch-up.serviceConfig.ExecStart;
      hasUnit = config: kind: name: builtins.hasAttr name config.systemd.user.${kind};
      releases = (builtins.fromJSON (builtins.readFile ./nix/release.json)).releases;
      evaluateSettings = file: (lib.nixosSystem {
        inherit system;
        modules = [
          self.nixosModules.default
          {
            fileSystems."/" = { device = "/dev/disk/by-label/nixos"; fsType = "ext4"; };
            boot.loader.grub.devices = [ "nodev" ];
          }
          file
        ];
      }).config.system.build.toplevel.drvPath;
      demoConfig = self.nixosConfigurations.demo.config;
    in
    {
      nixosModules.default = { pkgs, ... }: {
        key = "oninix-system";
        imports = [ ./nix/modules ];
        oninix.forgebraid.package = lib.mkDefault (forgeBraidFor pkgs.stdenv.hostPlatform.system);
        oninix.sourceRevision = lib.mkDefault (self.rev or self.dirtyRev or "");
        oninix.sourceNarHash = lib.mkDefault (self.narHash or "");
      };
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
        forgebraid = forgeBraidFor system;
        fleetwright = pkgs.callPackage ./nix/pkgs/fleetwright.nix { };
      };
      checks.${system} = {
        demo = self.nixosConfigurations.demo.config.system.build.toplevel;
        tests = pkgs.callPackage ./nix/checks.nix { };
        fleetwright = self.packages.${system}.fleetwright;
        project-tools =
          let inherit (self.packages.${system}) forgebraid fleetwright;
          in pkgs.runCommand "oninix-project-tools" {
            nativeBuildInputs = [ pkgs.git pkgs.jq ];
          } ''
            export HOME="$TMPDIR/home"
            mkdir -p "$HOME"
            # Mirror the system profile. Only executable symlinks are on PATH.
            mkdir -p "$TMPDIR/sw/bin"
            for package in ${forgebraid} ${fleetwright}; do
              for path in etc/xdg/autostart lib/systemd share/systemd; do
                test ! -e "$package/$path"
              done
              ln -s "$package"/bin/* "$TMPDIR/sw/bin/"
            done
            export PATH="$TMPDIR/sw/bin:$PATH"
            git init -q sample
            cd sample
            test -x ${forgebraid}/bin/forgebraid
            test -f ${forgebraid}/share/applications/forgebraid.desktop
            fbraid fleetwright status | grep -Fx 'Fleetwright: ${fleetwright}'
            fbraid fleetwright show --json | jq -e '.warnings == [] and (.agents | type == "array")'
            test ! -e "$HOME/.config/fleetwright"
            test ! -e "$HOME/.config/forgebraid"
            test ! -e "$HOME/Vault"
            mkdir "$HOME/stubs"
            ln -s ${pkgs.runtimeShell} "$HOME/stubs/codex"
            export PATH="$HOME/stubs:$PATH"
            agent-console set codex
            test "$(agent --which)" = codex
            fbraid fleetwright show --json | jq -e '.lead == "codex" and .warnings == []'
            touch "$out"
          '';
        agents-module =
          let
            on = agentsOn.config;
            etc = on.environment.etc;
            jobs = [ "fleetwright-ledger" "fleetwright-search" ];
            sorted = lib.sort lib.lessThan;
            hasProjectTools = cfg:
              let names = map lib.getName cfg.environment.systemPackages;
              in builtins.elem "forgebraid" names && builtins.elem "fleetwright" names;
          in
          assert lib.all hasProjectTools [
            agentsOff.config agentsExplicitOff.config on demoConfig self.nixosConfigurations.iso.config
          ];
          assert lib.all (cfg: !(hasUnit cfg "services" "oninix-agents-seed")) [
            agentsOff.config agentsExplicitOff.config
          ];
          assert on.oninix.agents.enable;
          assert !agentsOff.config.oninix.agents.enable;
          assert agentsForced.config.oninix.agents.enable;
          assert !agentsExplicitOff.config.oninix.agents.enable;
          assert lib.all (name: etc ? ${name}) [
            "claude-code/CLAUDE.md"
            "codex/config.toml"
            "codex/skills/oninix-system-change/SKILL.md"
            "codex/skills/oninix-fleet-workflow/SKILL.md"
            "claude-code/.claude/skills/oninix-system-change/SKILL.md"
            "claude-code/.claude/skills/oninix-fleet-workflow/SKILL.md"
            "oninix/agents/system.md"
            "oninix/agents/options.md"
            "oninix/agents/safe-change.md"
            "oninix/agents/tools.md"
            "oninix/agents/fleetwright.md"
          ];
          assert lib.all (name: agentsInstructionsOff.config.environment.etc ? ${name}) [ "oninix/agents/system.md" "oninix/agents/safe-change.md" ];
          assert agentsOff.config.environment.etc ? "oninix/agents/system.md";
          assert lib.all (name: !(agentsInstructionsOff.config.environment.etc ? ${name})) [ "claude-code/CLAUDE.md" "codex/config.toml" "codex/skills/oninix-system-change/SKILL.md" ];
          assert hasUnit agentsInstructionsOff.config "timers" "fleetwright-search";
          assert !agentsAiDefault.config.oninix.agents.instructions.enable;
          assert agentsOn.config.oninix.agents.instructions.enable;
          assert agentsOwnFiles.config.environment.etc."codex/config.toml".mode == "0444";
          assert agentsOwnFiles.config.environment.etc."codex/config.toml".text == "model = \"own\"\n";
          assert agentsOwnFiles.config.environment.etc."claude-code/CLAUDE.md".text == "own policy\n";
          assert !(lib.hasInfix "oninix-codex" (toString agentsOwnFiles.config.environment.etc."codex/config.toml".source));
          assert !(lib.hasInfix "-agents/system.md" (toString agentsOwnFiles.config.environment.etc."claude-code/CLAUDE.md".source));
          assert lib.all (name: agentsOn.config.systemd.user.services.oninix-update-check.serviceConfig.${name} == agentsOff.config.systemd.user.services.oninix-update-check.serviceConfig.${name}) [ "ExecCondition" "ExecStopPost" "ExecStart" ];
          assert lib.all (name: hasUnit on "services" name && hasUnit on "timers" name) jobs;
          assert hasUnit on "services" "oninix-agents-seed";
          assert lib.all (name: on.systemd.user.services.${name}.serviceConfig ? ExecCondition) jobs;
          assert lib.all (config: !(lib.any (name: hasUnit config "services" name || hasUnit config "timers" name) jobs)) [ agentsOff.config agentsExplicitOff.config ];
          assert lib.all (config: !(builtins.hasAttr "claude-code/CLAUDE.md" config.environment.etc || builtins.hasAttr "codex/config.toml" config.environment.etc)) [ agentsOff.config agentsExplicitOff.config ];
          assert lib.all (name: hasUnit agentsForced.config "timers" name) jobs;
          assert sorted (lib.unique documentedOptions) == sorted (optionPaths [ "oninix" ] agentsOn.options.oninix);
          pkgs.writeText "oninix-agents-module-evaluated" (builtins.concatStringsSep "\n" (sorted documentedOptions));
        agents-demo = (self.nixosConfigurations.demo.extendModules { modules = [ { oninix.agents.enable = true; oninix.agents.instructions.enable = true; } ]; }).config.system.build.toplevel;
        agents-game-defer =
          let
            retired = catchUp agentsOff.config;
            configured = catchUp agentsOn.config;
          in
          pkgs.runCommand "oninix-agents-game-defer" { nativeBuildInputs = [ pkgs.coreutils ]; } ''
            queue=$TMPDIR/retired
            mkdir -p "$queue"
            : > "$queue/fleetwright-search"
            : > "$queue/fleetwright-ledger"
            : > "$queue/btrfs-scrub@added-by-administrator"
            ${retired} "$queue" || true
            test ! -e "$queue/fleetwright-search"
            test ! -e "$queue/fleetwright-ledger"
            test -e "$queue/btrfs-scrub@added-by-administrator"
            queue=$TMPDIR/configured
            mkdir -p "$queue"
            : > "$queue/fleetwright-search"
            : > "$queue/btrfs-scrub@added-by-administrator"
            ${configured} "$queue" || true
            test -e "$queue/fleetwright-search"
            test -e "$queue/btrfs-scrub@added-by-administrator"
            queue=$TMPDIR/system
            mkdir -p "$queue"
            : > "$queue/oninix-backup"
            : > "$queue/oninix-backup-check"
            : > "$queue/nix-gc"
            : > "$queue/btrfs-scrub@added-by-administrator"
            : > "$queue/added-by-administrator"
            ${systemCatchUp agentsOn.config} "$queue" || true
            test ! -e "$queue/oninix-backup"
            test ! -e "$queue/oninix-backup-check"
            test -e "$queue/nix-gc"
            test -e "$queue/btrfs-scrub@added-by-administrator"
            test -e "$queue/added-by-administrator"
            touch $out
          '';
        gaming-titlebars =
          assert gamingTitlebars.oninix.titlebars.x11MoveResizePatch;
          assert builtins.elem ./nix/pkgs/hyprland-x11-moveresize.patch patchedHyprland.patches;
          pkgs.writeText "oninix-gaming-titlebars-evaluated" (builtins.unsafeDiscardStringContext patchedHyprland.drvPath);
        legacy-settings =
          pkgs.writeText "oninix-legacy-settings-evaluated" (builtins.unsafeDiscardStringContext
            (lib.concatMapStringsSep "\n" evaluateSettings [ ./nix/tests/settings-v0.3.nix ./nix/template/settings.nix ]));
        release =
          assert demoConfig.oninix.release.version == (builtins.head releases).version;
          assert lib.hasInfix ''ONINIX_VERSION="${demoConfig.oninix.release.version}"'' demoConfig.environment.etc."os-release".text;
          assert (builtins.fromJSON demoConfig.environment.etc."oninix/release.json".text).releases == releases;
          assert demoConfig.systemd.services.oninix-migrate.serviceConfig.Type == "exec";
          assert demoConfig.systemd.services.oninix-migrate.serviceConfig.RuntimeMaxSec == "330s";
          assert demoConfig.systemd.services.oninix-migrate.serviceConfig.Restart == "on-failure";
          assert demoConfig.systemd.services.oninix-migrate.serviceConfig.SuccessExitStatus == "0 1";
          assert demoConfig.systemd.user.services.oninix-migrate.serviceConfig.Type == "exec";
          assert demoConfig.systemd.user.services.oninix-migrate.serviceConfig.RuntimeMaxSec == "330s";
          pkgs.writeText "oninix-release-evaluated" demoConfig.oninix.release.version;
        greeter-and-single-shell =
          let
            isoConfig = self.nixosConfigurations.iso.config;
            regreetConfig = (self.nixosConfigurations.demo.extendModules {
              modules = [ { oninix.greeter.quickshell.enable = false; } ];
            }).config;
            hyprGreeterConfig = (self.nixosConfigurations.demo.extendModules {
              modules = [ { oninix.greeter.quickshell.host = "hyprland"; } ];
            }).config;
            vramConfig = (self.nixosConfigurations.demo.extendModules {
              modules = [ { oninix.features.ai = true; oninix.hardware.gpu = "nvidia"; } ];
            }).config;
          in
          assert demoConfig.oninix.greeter.quickshell.enable;
          assert demoConfig.oninix.greeter.quickshell.host == "cage";
          assert demoConfig.services.greetd.enable;
          assert !demoConfig.services.displayManager.regreet.enable;
          assert builtins.elem "d /run/oninix-greeter 0700 greeter greeter -" demoConfig.systemd.tmpfiles.rules;
          assert !(hasUnit demoConfig "services" "mako");
          assert !(hasUnit demoConfig "services" "oninix-wallpaper");
          assert hasUnit demoConfig "services" "oninix-polkit-agent";
          assert hasUnit demoConfig "services" "oninix-panel";
          assert demoConfig.systemd.user.services.oninix-panel.environment.ONINIX_SINGLE_SHELL == "1";
          assert !demoConfig.oninix.desktop.vramGuard;
          assert !(hasUnit demoConfig "services" "oninix-vram-guard");
          assert vramConfig.oninix.desktop.vramGuard;
          assert hasUnit vramConfig "services" "oninix-vram-guard";
          assert regreetConfig.services.displayManager.regreet.enable;
          assert regreetConfig.services.greetd.enable;
          assert hyprGreeterConfig.oninix.greeter.quickshell.host == "hyprland";
          assert isoConfig.services.greetd.settings.initial_session.user == "nixos";
          assert !isoConfig.services.greetd.restart;
          assert isoConfig.oninix.titlebars.enable -> builtins.any
            (pkg: builtins.elem (toString pkg + "/lib/omarchy-hyprland-titlebars/titlebars.so")
              (lib.splitString "\n" isoConfig.environment.etc."oninix/titlebars-enabled".text))
            isoConfig.isoImage.storeContents;
          pkgs.writeText "oninix-greeter-single-shell-evaluated" (builtins.unsafeDiscardStringContext
            (builtins.concatStringsSep "\n" [
              demoConfig.services.greetd.settings.default_session.command
              regreetConfig.services.greetd.settings.default_session.command
              hyprGreeterConfig.services.greetd.settings.default_session.command
              vramConfig.systemd.user.services.oninix-vram-guard.serviceConfig.ExecStart
            ]));
      };
    };
}

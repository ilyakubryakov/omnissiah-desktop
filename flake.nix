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
      nixosModules.default = {
        imports = [ ./nix/modules ];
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
      };
      checks.${system} = {
        demo = self.nixosConfigurations.demo.config.system.build.toplevel;
        tests = pkgs.callPackage ./nix/checks.nix { };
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
      };
    };
}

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
      };
      checks.${system} = {
        demo = self.nixosConfigurations.demo.config.system.build.toplevel;
        tests = pkgs.callPackage ./nix/checks.nix { };
        gaming-titlebars =
          assert gamingTitlebars.oninix.titlebars.x11MoveResizePatch;
          assert builtins.elem ./nix/pkgs/hyprland-x11-moveresize.patch patchedHyprland.patches;
          pkgs.writeText "oninix-gaming-titlebars-evaluated" (builtins.unsafeDiscardStringContext patchedHyprland.drvPath);
      };
    };
}

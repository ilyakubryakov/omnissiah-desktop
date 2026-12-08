{ config, lib, ... }:
let
  releases = (builtins.fromJSON (builtins.readFile ../release.json)).releases;
  current = builtins.head releases;
in
{
  options.oninix.release = lib.mkOption {
    type = lib.types.attrs;
    readOnly = true;
    default = { inherit (current) version date notes; };
    description = "Version, date and notes of this OniNix release.";
  };

  config = lib.mkIf config.oninix.enable {
    environment.etc."oninix/release.json".text = builtins.toJSON { inherit releases; };
    system.nixos.extraOSReleaseArgs = {
      VARIANT = "OniNix ${config.oninix.release.version}";
      ONINIX_VERSION = config.oninix.release.version;
    };
  };
}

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

  options.oninix.sourceRevision = lib.mkOption {
    type = lib.types.str;
    default = "";
    internal = true;
    description = "Revision of the OniNix source this system was built from.";
  };

  options.oninix.sourceNarHash = lib.mkOption {
    type = lib.types.str;
    default = "";
    internal = true;
    description = "Content hash of the OniNix source this system was built from.";
  };

  config = lib.mkIf config.oninix.enable {
    environment.etc."oninix/release.json".text = builtins.toJSON { inherit releases; revision = config.oninix.sourceRevision; narHash = config.oninix.sourceNarHash; };
    system.nixos.extraOSReleaseArgs = {
      VARIANT = "OniNix ${config.oninix.release.version}";
      ONINIX_VERSION = config.oninix.release.version;
    };
  };
}

{ config, lib, ... }:
lib.mkIf (config.oninix.enable && config.oninix.features.ai) {
  nixpkgs.overlays = [ (_: prev: {
    claude-code = if !lib.versionOlder prev.claude-code.version "2.1.336" then prev.claude-code else prev.claude-code.override {
      manifest = {
        version = "2.1.336";
        platforms.linux-x64 = {
          binary = "claude.zst";
          checksum = "7acff5087d2b643ad150053fad712be85caa30a09b6f140664a150bdf97e2909";
        };
      };
    };
  }) ];
}

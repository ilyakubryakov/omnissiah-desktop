{ config, lib, ... }:
lib.mkIf (config.oninix.enable && config.oninix.features.ai) {
  nixpkgs.overlays = [ (_: prev: {
    claude-code = if !lib.versionOlder prev.claude-code.version "2.1.340" then prev.claude-code else prev.claude-code.override {
      manifest = {
        version = "2.1.340";
        platforms.linux-x64 = {
          binary = "claude.zst";
          checksum = "fee29812894f5a2f84cf4dc3b8885558d595d810eb0b9cc23fab16494fcf1083";
        };
      };
    };
  }) ];
}

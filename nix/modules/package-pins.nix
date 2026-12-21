{ config, lib, ... }:
lib.mkIf (config.oninix.enable && config.oninix.features.ai) {
  nixpkgs.overlays = [ (_: prev: {
    claude-code = if !lib.versionOlder prev.claude-code.version "2.1.352" then prev.claude-code else prev.claude-code.override {
      manifest = {
        version = "2.1.352";
        platforms.linux-x64 = {
          binary = "claude.zst";
          checksum = "300b913d935ff95808859086b1e9c5649cc1218ff62ec6922085f005719eb5db";
        };
      };
    };
  }) ];
}

{ config, lib, ... }:
lib.mkIf (config.oninix.enable && config.oninix.features.ai) {
  nixpkgs.overlays = [ (_: prev: {
    claude-code = if !lib.versionOlder prev.claude-code.version "2.1.345" then prev.claude-code else prev.claude-code.override {
      manifest = {
        version = "2.1.345";
        platforms.linux-x64 = {
          binary = "claude.zst";
          checksum = "6a14abf06806ea602b4c4d21f876d2c3cb5af0f8e1959b9e53db774283db6e5c";
        };
      };
    };
  }) ];
}

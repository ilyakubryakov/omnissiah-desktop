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
    codex = if !lib.versionOlder prev.codex.version "0.173.0" then prev.codex else prev.codex.overrideAttrs (old: {
      version = "0.173.0";
      buildCommit = "fcff6f6317b59220fa4a928b10c8f75cc706960d";
      src = old.src.override {
        rev = "fcff6f6317b59220fa4a928b10c8f75cc706960d";
        hash = "sha256-zkDGLrm3Axi1raJlliepPzeS9PU2VwnlddFnrSr63x4=";
      };
      cargoHash = "sha256-yG1XYjACXbsDMaNe8rHYKJxi7NbGg09kJMb72FfwTvA=";
    });
  }) ];
}

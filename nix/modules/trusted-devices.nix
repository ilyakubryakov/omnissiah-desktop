{ config, lib, pkgs, ... }:
let
  cfg = config.oninix.trustedDevices;
  local = config.networking.hostName;
  names = builtins.attrNames cfg.devices;
  peers = builtins.filter (name: name != local) names;
  publicKey = lib.types.strMatching "ssh-ed25519 [A-Za-z0-9+/]{68}";
  unique = field: let values = map (name: cfg.devices.${name}.${field}) names;
    in builtins.length (lib.unique values) == builtins.length names;
  manifest = builtins.toJSON { inherit local; inherit (cfg) devices desktop approvals; };
  # Tie even already authenticated SSH connections to this enrollment.
  revision = builtins.hashString "sha256" manifest;
  enabled = cfg.desktop || cfg.approvals;
  authorized = name:
    ''restrict${lib.optionalString cfg.approvals ",pty"},command="/run/current-system/sw/bin/oninix-devices receive ${name} ${revision}" ${cfg.devices.${name}.clientKey}'';
in {
  options.oninix.trustedDevices = {
    desktop = lib.mkEnableOption "time-limited desktop control with enrolled devices";
    approvals = lib.mkEnableOption "one-build Polkit review on an enrolled device";
    devices = lib.mkOption {
      default = {};
      description = "Paired devices keyed by NixOS hostname, including this machine. Only public identifiers and public keys.";
      type = lib.types.attrsOf (lib.types.submodule {
        options = {
          nodeId = lib.mkOption { type = lib.types.strMatching "[a-zA-Z0-9_-]+"; description = "Stable Tailscale node ID."; };
          dns = lib.mkOption { type = lib.types.strMatching "[a-zA-Z0-9][a-zA-Z0-9.-]+"; description = "Full Tailscale DNS name without the trailing dot."; };
          user = lib.mkOption { type = lib.types.strMatching "[a-z_][a-z0-9_-]*"; description = "Desktop account."; };
          hostKey = lib.mkOption { type = publicKey; description = "OpenSSH Ed25519 host public key without comment."; };
          clientKey = lib.mkOption { type = publicKey; description = "Dedicated Ed25519 client public key without comment."; };
        };
      });
    };
  };

  config = lib.mkIf (config.oninix.enable && enabled) {
    assertions = [
      {
        assertion = config.services.openssh.enable && config.services.tailscale.enable;
        message = "Trusted devices require an existing OpenSSH and Tailscale setup.";
      }
      {
        assertion = !cfg.approvals || config.security.polkit.enablePkexecWrapper;
        message = "Approval review requires the target administrator to enable the standard Polkit pkexec wrapper separately.";
      }
      {
        assertion = peers != [] && (cfg.devices.${local}.user or null) == config.oninix.user.name
          && lib.all (name: builtins.match "[A-Za-z0-9][A-Za-z0-9-]{0,62}" name != null) names
          && lib.all unique [ "nodeId" "dns" "hostKey" "clientKey" ]
          && lib.all (name: lib.all (other: cfg.devices.${name}.clientKey != cfg.devices.${other}.hostKey) names) names;
        message = "Enroll this desktop user and at least one peer with distinct node IDs, DNS names and dedicated keys.";
      }
    ];
    environment.systemPackages = [ (import ../pkgs/trusted-devices { inherit pkgs; inherit (cfg) desktop; }) ];
    environment.etc."oninix/devices.json".text = manifest;
    environment.etc."oninix/devices-hosts".text = lib.concatMapStrings
      (name: "${cfg.devices.${name}.dns} ${cfg.devices.${name}.hostKey}\n") peers;
    users.users.${config.oninix.user.name}.openssh.authorizedKeys.keys = map authorized peers;
    environment.sessionVariables.ONINIX_DEVICE_CONTROL = if cfg.desktop then "1" else "0";
  };
}

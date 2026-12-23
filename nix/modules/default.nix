{ config, lib, ... }:
let
  feature = description: lib.mkEnableOption description;
in
{
  imports = [
    ./base.nix
    ./boot-appearance.nix
    ./desktop.nix
    ./trusted-devices.nix
    ./welcome.nix
    ./greeter.nix
    ./hardware.nix
    ./features.nix
    ./release.nix
    ./updates.nix
    ./maintenance.nix
    ./backup.nix
    ./game-defer.nix
    ./voice.nix
    ./spirit.nix
    ./agents.nix
    ./titlebars.nix
    ./live-wallpapers.nix
    ./laptop-power.nix
    ./package-pins.nix
  ];

  options.oninix = {
    enable = lib.mkEnableOption "the OniNix distribution";

    user = {
      name = lib.mkOption {
        type = lib.types.str;
        description = "Login name of the main user.";
      };
      description = lib.mkOption {
        type = lib.types.str;
        default = "";
        description = "Full name shown on the greeter.";
      };
    };

    hardware = {
      gpu = lib.mkOption {
        type = lib.types.enum [ "nvidia" "amd" "intel" "none" ];
        default = "none";
        description = "Graphics driver profile, detected by the installer.";
      };
      laptop = lib.mkEnableOption "laptop power, lid and backlight handling";
      autoMount = lib.mkEnableOption "automatically mounting removable media in the desktop session";
    };

    desktop = {
      defaultStyle = lib.mkOption {
        type = lib.types.enum [ "classic" "omarchy" "beos" "plasma" ];
        default = "classic";
        description = "Initial panel layout before a user selects their own style.";
      };
      defaultEffects = lib.mkOption {
        type = lib.types.enum [ "classic" "omarchy" "haiku" "breeze" ];
        default = "classic";
        description = "Initial Hyprland effects independently of the panel layout.";
      };
      musicVisualizer = lib.mkOption {
        type = lib.types.bool;
        default = true;
        description = "Enable the music visualizer and lock-screen spectrum.";
      };
      monoIcons = lib.mkOption {
        type = lib.types.bool;
        default = true;
        description = "Build automatic monochrome application icons.";
      };
      gpuRecording = lib.mkEnableOption "hardware-accelerated recording with GPU Screen Recorder";
      vramGuard = lib.mkOption {
        type = lib.types.bool;
        default = config.oninix.features.ai && config.oninix.hardware.gpu == "nvidia";
        defaultText = lib.literalExpression ''config.oninix.features.ai && config.oninix.hardware.gpu == "nvidia"'';
        description = "Evict local AI models under VRAM pressure and restart a damaged panel.";
      };
    };

    features = {
      gaming = feature "Steam, Proton, Game mode and launchers";
      coding = feature "editors, language toolchains and developer tools";
      music = feature "low-latency audio and a DAW";
      unity = feature "Unity Hub and the Unity editor launcher";
      ai = feature "AI agents and accounts (Claude, Codex, local models)";
    };
  };
}

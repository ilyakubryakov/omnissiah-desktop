{ config, ... }:
{
  oninix = {
    enable = true;
    user = {
      name = "me";
      description = "";
    };
    hardware = {
      gpu = "none";
      laptop = false;
    };
    desktop = {
      defaultStyle = "classic";
      defaultEffects = "classic";
      musicVisualizer = true;
      monoIcons = true;
      gpuRecording = false;
    };
    laptopPower.runtimePM = false;
    agents.instructions.enable = false;
    titlebars.x11MoveResizePatch = config.oninix.titlebars.enable && config.oninix.features.gaming;
    features = {
      gaming = false;
      coding = false;
      music = false;
      ai = false;
      unity = false;
    };
  };

  networking.hostName = "oninix";
  time.timeZone = "UTC";
  system.stateVersion = "26.11";
}

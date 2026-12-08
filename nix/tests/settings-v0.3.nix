{
  oninix = {
    enable = true;
    user = {
      name = "legacy";
      description = "Legacy \"Quoted\" User";
    };
    hardware = {
      gpu = "amd";
      laptop = true;
    };
    features = {
      gaming = true;
      coding = true;
      music = true;
      ai = true;
      unity = true;
    };
  };

  networking.hostName = "legacy";
  time.timeZone = "Europe/Berlin";
  services.xserver.xkb.layout = "us,ru";
  console.useXkbConfig = true;
  system.stateVersion = "26.11";
}

{ hyprlandPlugins, fetchFromGitHub, cmake, lib, hyprland }:
hyprlandPlugins.mkHyprlandPlugin {
  pluginName = "titlebars";
  version = "0.7.4";
  src = fetchFromGitHub {
    owner = "omacom";
    repo = "omarchy-hyprland-titlebars";
    rev = "7e901cb8f3e9b5c04fac26ffc36a93f209307521";
    hash = "sha256-dDeuwS5SNIgst/1QZt0ODJAHJYfAWHsWmgdLawtKix4=";
  };
  patches = [ ./hyprland-titlebars-pin.patch ];
  inherit hyprland;
  nativeBuildInputs = [ cmake ];
  postPatch = ''
    for file in main.cpp src/main.cpp; do
      if [ -f "$file" ]; then
        sed -i '/^[[:space:]]*HyprlandAPI::reloadConfig();[[:space:]]*$/d' "$file"
      fi
    done
  '';
  meta = {
    description = "Titlebars for floating workspaces (Omarchy fork of hyprbars)";
    homepage = "https://github.com/omacom/omarchy-hyprland-titlebars";
    license = [ lib.licenses.bsd3 lib.licenses.mit ];
  };
}

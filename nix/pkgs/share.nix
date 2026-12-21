{ lib, stdenvNoCC, python3, bash, makeWrapper, quickshell, wl-clipboard
, networkmanager, networkmanager-openvpn, glib
, fetchurl, imagemagick, qt6, monoIcons ? true, softwareRendering ? false } :
let
  python = python3.withPackages (ps: with ps; [
    babel
    dbus-next
    pygobject3
    google-auth
    google-auth-oauthlib
    icalendar
    msal
    numpy
    pillow
    recurring-ical-events
    requests
  ]);
  monoPython = python3.withPackages (ps: [ ps.pillow ps.numpy ]);
  simpleIcons = fetchurl {
    url = "https://registry.npmjs.org/simple-icons/-/simple-icons-16.40.0.tgz";
    hash = "sha256-xyk+wBaET4IYIXFL4iuvjggacPkPs52rA5E914UO4rY=";
  };
  clipboardRestore = wl-clipboard.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [ ./wl-copy-plain-text-fd.patch ];
  });
in
stdenvNoCC.mkDerivation {
  pname = "oninix-share";
  version = "0.1";
  src = lib.cleanSource ../../desktop;
  nativeBuildInputs = [ makeWrapper qt6.qtshadertools ];
  buildInputs = [ python bash ];
  dontWrapQtApps = true;
  dontConfigure = true;
  dontBuild = true;
  installPhase = ''
    runHook preInstall
    share=$out/share/oninix
    mkdir -p $share $out/bin
    cp -r hypr quickshell bin lib themes fastfetch satty $share/
    chmod -R u+w $share
    for shader in "$share"/quickshell/bar/shaders/*.frag; do
      qsb --glsl "100es,120,150" --hlsl 50 --msl 12 -o "$shader.qsb" "$shader"
    done
    find $share -name '*.pyc' -delete
    patchShebangs $share/bin $share/hypr/scripts $share/themes
    ONINIX_THEME_ROOT=$share HOME=$TMPDIR XDG_STATE_HOME=$TMPDIR/state \
      ${bash}/bin/bash $share/bin/oninix-theme render-only >/dev/null
    ${lib.optionalString monoIcons ''
      mkdir -p "$out/libexec"
      tar -xzf ${simpleIcons}
      ${python3}/bin/python3 -I "$share/themes/mono_icons.py" index package "$share/brand-icons.json"
      ln -s ${monoPython}/bin/python3 "$out/libexec/mono-icons-python"
      ln -s ${imagemagick}/bin/magick "$out/libexec/mono-icons-magick"
    ''}
    for tool in $share/bin/*; do
      if [ "$(basename "$tool")" = oninix-vpn-import ]; then
        makeWrapper "$tool" "$out/bin/oninix-vpn-import" \
          --set GI_TYPELIB_PATH "${networkmanager}/lib/girepository-1.0:${glib.out}/lib/girepository-1.0" \
          --set ONINIX_OPENVPN_PLUGIN "${networkmanager-openvpn}"
        continue
      fi
      if [ "$(basename "$tool")" = oninix-theme ]; then
        makeWrapper "$tool" "$out/bin/oninix-theme" \
          --prefix PATH : "${lib.makeBinPath [ python bash ]}" \
          --set-default ONINIX_MONO_ICONS "${if monoIcons then "1" else "0"}" \
          ${lib.optionalString monoIcons ''--set-default ONINIX_BRAND_ICONS "$share/brand-icons.json" --set-default ONINIX_MONO_ICONS_PYTHON "$out/libexec/mono-icons-python" --set-default ONINIX_MONO_ICONS_MAGICK "$out/libexec/mono-icons-magick"''}
        continue
      fi
      if [ "$(basename "$tool")" = oninix-dictation ]; then
        makeWrapper "$tool" "$out/bin/oninix-dictation" \
          --set ONINIX_CLIPBOARD_RESTORE "${clipboardRestore}/bin/wl-copy"
        continue
      fi
      ln -s $tool $out/bin/$(basename $tool)
    done
    makeWrapper ${quickshell}/bin/quickshell $out/bin/oninix-shell \
      --add-flags "-p $share/quickshell/shell.qml" \
      --prefix QT_PLUGIN_PATH : "${qt6.qtimageformats}/lib/qt-6/plugins" \
      --set-default ONINIX_MONO_ICONS "${if monoIcons then "1" else "0"}" \
      ${lib.optionalString softwareRendering "--set-default QT_QUICK_BACKEND software"}
    runHook postInstall
  '';
}

{ lib, stdenv, fetchFromGitHub, cmake, ninja, pkg-config, qt6, kdePackages
, wayland, wayland-protocols, wayland-scanner, libdeflate, glib, fontconfig, zlib
, ffmpeg, tesseract, wl-clipboard, xdg-utils, python3
, libarchive, xdg-terminal-exec, ffmpegthumbnailer }:
let
  desktop = { name, version, owner ? "omacom", rev, hash }:
    stdenv.mkDerivation {
      pname = name;
      inherit version;
      src = fetchFromGitHub { inherit owner rev hash; repo = name; };
      nativeBuildInputs = [ cmake ninja pkg-config qt6.wrapQtAppsHook wayland-scanner ];
      buildInputs = [
        qt6.qtbase qt6.qtdeclarative qt6.qtwayland qt6.qtmultimedia qt6.qtsvg
        wayland wayland-protocols
      ] ++ lib.optionals (name == "omasnap") [ kdePackages.layer-shell-qt libdeflate ]
        ++ lib.optionals (name == "folio") [ glib fontconfig zlib qt6.qtimageformats qt6.qtwebengine ];
      cmakeFlags = [ "-DBUILD_TESTING=OFF" ] ++ lib.optional (name == "omasnap") "-DOMASNAP_VERSION=${version}";
      postPatch = ''
        for f in src/*theme.cpp src/backend.cpp; do
          test -f "$f" || continue
          substituteInPlace "$f" \
            --replace-quiet '.local/state/omarchy/current' '.local/state/theme' \
            --replace-quiet '/theme/theme' '/theme/current' \
            --replace-quiet '"/theme/' '"/current/' \
            --replace-quiet '"/theme"' '"/current"' \
            --replace-quiet 'colors.toml' 'omacom-colors.toml'
        done
      '' + lib.optionalString (name == "omasnap") ''
        patch -p1 < ${./omasnap-oninix.patch}
        substituteInPlace CMakeLists.txt --replace-fail /usr/share/wayland-protocols ${wayland-protocols}/share/wayland-protocols
      '';
      buildFlags = [ name ];
      installPhase = lib.optionalString (builtins.elem name [ "omacalc" "omacut" "omawrite" "plain" ]) ''
        runHook preInstall
        install -Dm755 ${name} "$out/bin/${name}"
        install -Dm644 ../pkgbuild/${name}.desktop "$out/share/applications/${name}.desktop"
        install -Dm644 ../pkgbuild/${name}.svg "$out/share/icons/hicolor/scalable/apps/${name}.svg"
        runHook postInstall
      '';
      postInstall = ''
        install -Dm644 ../LICENSE "$out/share/licenses/${name}/LICENSE"
        if test -e ../fonts/OFL.txt; then install -Dm644 ../fonts/OFL.txt "$out/share/licenses/${name}/OFL.txt"; fi
      '' + lib.optionalString (name == "folio") ''
        cp -R ${./folio-plugins/oninix-phone} "$out/share/folio/plugins/oninix-phone"
        test -x "$out/share/folio/plugins/oninix-phone/run"
        files="$out/share/folio/plugins/oninix-files"
        install -Dm644 ${./folio-plugins/oninix-files/manifest.json} "$files/manifest.json"
        install -Dm755 ${./folio-plugins/oninix-files/run} "$files/run"
        substituteInPlace "$files/run" --replace-fail '#!/usr/bin/env python3' '#!${python3}/bin/python3 -I'
        test -f "$out/share/applications/folio.desktop"
        grep -Fq 'Name=org.freedesktop.FileManager1' "$out/share/dbus-1/services/org.omarchy.folio.FileManager1.service"
        test -f "$out/share/xdg-desktop-portal/portals/folio.portal"
        grep -Fq "Exec=$out/bin/folio chooser" "$out/share/dbus-1/services/org.freedesktop.impl.portal.desktop.folio.service"
        grep -Fq "Exec=$out/bin/folio --file-manager-service" "$out/share/dbus-1/services/org.omarchy.folio.FileManager1.service"
      '';
      preFixup = ''
        qtWrapperArgs+=(--prefix PATH : ${lib.makeBinPath ([ xdg-utils ]
          ++ lib.optional (builtins.elem name [ "omacut" "omaview" "folio" ]) ffmpeg
          ++ lib.optionals (name == "folio") [ libarchive xdg-terminal-exec ffmpegthumbnailer ]
          ++ lib.optionals (name == "omasnap") [ tesseract wl-clipboard ])})
      '' + lib.optionalString (name == "folio") ''
        qtWrapperArgs+=(--prefix XDG_DATA_DIRS : ${ffmpegthumbnailer}/share)
      '';
      meta = {
        mainProgram = name;
        license = lib.licenses.mit;
        homepage = "https://github.com/${owner}/${name}";
        description = "OniNix desktop integration for ${name}";
      };
    };
in {
  omasnap = desktop {
    name = "omasnap"; version = "1.27.0";
    rev = "b894dc8f794310247bad223a2f3f36aabf18a65a";
    hash = "sha256-filquoTe+UG0OrttEuFKhk8AxXJWe11Ju9olR57BYnA=";
  };
  omaview = desktop {
    name = "omaview"; version = "0.1.2";
    rev = "4cd158ea43a6e63ae37d69fdc286fda03c5e7902";
    hash = "sha256-+ZuJPfMCNDM2UT1+fXPCu9IAw3pn0HLzTJVa5MQ2SNs=";
  };
  omacalc = desktop {
    name = "omacalc"; version = "0.4.2";
    owner = "omacom-io";
    rev = "e43fd0ac47d17a8fccd005754d7c9423a2cad9a8";
    hash = "sha256-7VnysQdDX9I/a1hQZjcZlvLy9ioxeC4UDls/FSYIQtw=";
  };
  omacut = desktop {
    name = "omacut"; version = "0.8.4";
    rev = "d222d31079f3dc28052739dc248fc044237b6880";
    hash = "sha256-A85pIRlt4lE1sE3d8FNi9CPTmhu0cQf8Gdci1qHx0t8=";
  };
  omawrite = desktop {
    name = "omawrite"; version = "0.7.9";
    rev = "7c794f283dbbc938677c073493b050d52c4284ca";
    hash = "sha256-7v2t5Wc4z/brg0KfgyE4t/qMykAI0QmlljMHe3+FXtA=";
  };
  plain = desktop {
    name = "plain"; version = "0.4.3";
    rev = "7f35ef593cd5765e519f1332f16e47d280adad56";
    hash = "sha256-o8H6K9kQIVI3QVHid1UZyE5xoilGyGiS4LTkhxt0Rog=";
  };
  folio = desktop {
    name = "folio"; version = "0.8.7";
    rev = "ade02c9c91021435c20a1cafc5770debaf6e97b7";
    hash = "sha256-qv7+JPa//0fEZhP2y13YbO8s285XSHtVtfJ8BJQtFlY=";
  };
}

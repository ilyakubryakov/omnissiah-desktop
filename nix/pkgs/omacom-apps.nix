{ lib, stdenv, fetchFromGitHub, cmake, pkg-config, libjpeg_turbo, qt6, qt6Packages, poppler, qpdf, zlib, libwebp, ffmpeg, libpulseaudio, nssTools, source-highlight, python3, makeWrapper }:
let
  mkApp = { name, rev, hash, extra ? [] }: stdenv.mkDerivation ({
    pname = name;
    version = "2026-11-22";
    src = fetchFromGitHub { owner = "omacom"; repo = name; inherit rev hash; };
    nativeBuildInputs = [ cmake qt6.wrapQtAppsHook pkg-config makeWrapper python3 ];
    buildInputs = [ qt6.qtbase qt6.qtdeclarative qt6.qtwayland qt6.qtmultimedia qt6.qtsvg ] ++ extra;
    postPatch = ''
      substituteInPlace src/*theme.cpp \
        --replace-warn '/.local/state/omarchy/current' '/.local/state/theme' \
        --replace-warn '/omarchy/current' '/theme' \
        --replace-warn '/theme/colors.toml' '/current/omacom-colors.toml'
    '' + lib.optionalString (name == "hype") ''
      substituteInPlace src/apptheme.cpp \
        --replace-fail 'm_currentDirectory + "/theme"' 'm_currentDirectory + "/current"' \
        --replace-fail 'theme + "/colors.toml"' 'theme + "/omacom-colors.toml"'
      substituteInPlace src/deck.cpp \
        --replace-fail 'QStringList roots{root + "/themes", QDir::homePath() + "/omarchy/themes",' \
          'QStringList roots{QDir::homePath() + "/.local/share/oninix/palettes", root + "/themes", QDir::homePath() + "/omarchy/themes",'
    '';
    preConfigure = lib.optionalString (name != "hype") ''
      python3 ${./omacom-theme.py}
    '';
    makeFlags = [ name ];
    enableParallelBuilding = true;
    installPhase = ''
      runHook preInstall
      install -Dm755 ${name} $out/bin/${name}
      install -Dm644 ../pkgbuild/${name}.desktop $out/share/applications/${name}.desktop
      install -Dm644 ../pkgbuild/${name}.svg $out/share/icons/hicolor/scalable/apps/${name}.svg
      install -Dm644 ../LICENSE $out/share/licenses/${name}/LICENSE
      runHook postInstall
    '';
    preFixup = ''
      qtWrapperArgs+=(--prefix PATH : ${lib.makeBinPath [ ffmpeg qpdf nssTools source-highlight ]})
    '';
    meta = { description = "${name} desktop application adapted to OniNix themes";
      homepage = "https://github.com/omacom/${name}"; license = lib.licenses.mit; platforms = lib.platforms.linux; mainProgram = name; };
  } // lib.optionalAttrs (name == "signed") {
    patches = [ ./signed-shutdown.patch ];
    doCheck = true;
    checkPhase = ''
      runHook preCheck
      cmake --build . --target signed_tests -j "$NIX_BUILD_CORES"
      QT_QPA_PLATFORM=offscreen ./signed_tests shutdownWithOutstandingPageRequests
      runHook postCheck
    '';
  });
in {
  hype = mkApp { name = "hype"; rev = "91c882c6eba8d3db8054727cc8d73aac5fc1c3d4";
    hash = "sha256-af7YAg7I9nsFZLPFHLwEUI9ofrdbIIIFj6SMUouOsZ0="; extra = [ zlib libwebp ]; };
  signed = mkApp { name = "signed"; rev = "5955b5f7b9d9a7720e5188d7d9ce5d7edcbe5997";
    hash = "sha256-kobOK93hMQI5T8a6PWw+4SZ/I2JAc+xohAhN23F613w="; extra = [ qt6Packages.poppler qpdf ]; };
  monologue = mkApp { name = "monologue"; rev = "28fa956e4a00fdc1e2957f288e167f32f8c43861";
    hash = "sha256-YksthuX2lXMYiYofvrlPElbiBB5p7g4eEEby8q13WLo="; extra = [ libpulseaudio libjpeg_turbo ]; };
}

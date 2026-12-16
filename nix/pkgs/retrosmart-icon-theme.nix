{ lib, stdenvNoCC, fetchFromGitHub }:
stdenvNoCC.mkDerivation {
  pname = "retrosmart-icon-theme";
  version = "0-unstable-2026-12-14";

  src = fetchFromGitHub {
    owner = "mdomlop";
    repo = "retrosmart-icon-theme";
    rev = "33b5d4e215b4bb4ccd1ba47377c0980a36a5e6ca";
    hash = "sha256-FlpOfMFrUEzZhTm5KWcwH+G4ZHMtXvBYz6VfVP9sdOk=";
  };

  dontDropIconThemeCache = true;

  buildPhase = ''
    runHook preBuild
    make
    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall
    make install DESTDIR="$out" PREFIX=""
    sed -i 's/^Inherits=.*/Inherits=Papirus-Light,breeze,hicolor/' \
      "$out/share/icons/retrosmart-icon-theme/index.theme"
    find "$out" -type f -iname '*.svg' \
      -exec grep -qiE 'yellowtab|prohibited to redistribute|all rights reserved' {} \; -delete
    find "$out" -xtype l -delete
    mkdir -p "$out/share/icons/retrosmart-icon-theme-dark"
    ln -s ../retrosmart-icon-theme/scalable "$out/share/icons/retrosmart-icon-theme-dark/scalable"
    sed -e 's/^Name=.*/Name=Retrosmart Dark/' \
        -e 's/^Inherits=.*/Inherits=Papirus-Dark,breeze-dark,hicolor/' \
      "$out/share/icons/retrosmart-icon-theme/index.theme" \
      > "$out/share/icons/retrosmart-icon-theme-dark/index.theme"
    runHook postInstall
  '';

  meta = {
    description = "Haiku OS inspired 3D isometric XDG icon theme (light and dark fallback variants)";
    homepage = "https://github.com/mdomlop/retrosmart-icon-theme";
    license = [ lib.licenses.gpl3Plus lib.licenses.cc-by-sa-30 lib.licenses.unfree ];
    platforms = lib.platforms.linux;
  };
}

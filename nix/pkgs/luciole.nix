{ pkgs }:
let
  inherit (pkgs) lib;
  version = "1.1.0";
  src = pkgs.fetchFromGitHub {
    owner = "noctalia-dev";
    repo = "luciole";
    tag = "v${version}";
    hash = "sha256-xAcx7kw0XKDF33/76PbunuN19CEMWNm08Wsde/cvU48=";
  };
  stb' = pkgs.stb.overrideAttrs (_: {
    version = "unstable-2025-10-26";
    src = pkgs.fetchFromGitHub {
      owner = "nothings";
      repo = "stb";
      rev = "f1c79c02822848a9bed4315b12c8c8f3761e1296";
      hash = "sha256-BlyXJtAI7WqXCTT3ylww8zoG0hBxaojJnQDvdQOXJPE=";
    };
  });
  pixbufWithGlycin = pkgs.gdk-pixbuf.overrideAttrs (previous: {
    version = "2.44.6";
    src = pkgs.fetchurl {
      url = "https://download.gnome.org/sources/gdk-pixbuf/2.44/gdk-pixbuf-2.44.6.tar.xz";
      hash = "sha256-FAwtC4mfz4U+6SsmNzydwijbzeCCCkJGaT9DKKJ0Zvo=";
    };
    buildInputs = (previous.buildInputs or [ ]) ++ [
      pkgs.libglycin
      pkgs.glycin-loaders
      pkgs.shared-mime-info
    ];
    preBuild = (previous.preBuild or "") + ''
      export XDG_DATA_DIRS="${pkgs.glycin-loaders}/share:${pkgs.shared-mime-info}/share:''${XDG_DATA_DIRS:-}"
    '';
    mesonFlags =
      builtins.filter (
        flag:
        !(lib.any (name: lib.hasPrefix "-D${name}=" flag) [
          "glycin"
          "builtin_loaders"
          "png"
          "jpeg"
          "gif"
          "tiff"
          "others"
          "legacy_xpm"
        ])
      ) previous.mesonFlags
      ++ [
        "-Dglycin=enabled"
        "-Dbuiltin_loaders=glycin"
        "-Dpng=disabled"
        "-Djpeg=disabled"
        "-Dgif=disabled"
        "-Dtiff=disabled"
        "-Dothers=disabled"
        "-Dlegacy_xpm=disabled"
      ];
  });
  svgWithGlycin = pkgs.librsvg.override { gdk-pixbuf = pixbufWithGlycin; };
in
pkgs.stdenv.mkDerivation {
  pname = "luciole";
  inherit version src;

  patches = [ ./luciole-oninix.patch ];

  nativeBuildInputs = with pkgs; [
    meson
    ninja
    pkg-config
    python3
    wayland-scanner
    autoAddDriverRunpath
    makeWrapper
  ];

  buildInputs = with pkgs; [
    wayland
    wayland-protocols
    libglvnd
    libxkbcommon
    freetype
    fontconfig
    cairo
    glib
    curl
    libxml2
    pango
    harfbuzz
    libpng
    libarchive
    xz
    acl
    libwebp
    pixbufWithGlycin
    svgWithGlycin
    glycin-loaders
    stb'
    nlohmann_json
    tomlplusplus
  ];

  preConfigure = lib.optionalString pkgs.stdenv.cc.isGNU ''
    export AR="${pkgs.stdenv.cc.cc}/bin/gcc-ar"
    export RANLIB="${pkgs.stdenv.cc.cc}/bin/gcc-ranlib"
  '';

  mesonBuildType = "release";
  mesonFlags = [
    "-Dtests=disabled"
    (lib.mesonOption "build_revision" "v${version}")
  ];

  postFixup = ''
    wrapProgram "$out/bin/luciole" \
      --suffix PATH : "${
        lib.makeBinPath (with pkgs; [
          xdg-terminal-exec
          ffmpeg
          ffmpegthumbnailer
          bat
          bubblewrap
          poppler-utils
          _7zz
          fuse3
        ])
      }" \
      --suffix GIO_EXTRA_MODULES : "${
        lib.makeSearchPath "lib/gio/modules" [
          pkgs.gvfs
          pkgs.glib-networking
          pkgs.dconf.lib
        ]
      }" \
      --suffix XDG_DATA_DIRS : "${pkgs.glib.getSchemaDataDirPath pkgs.gsettings-desktop-schemas}:${
        lib.makeSearchPath "share" [
          pkgs.adwaita-icon-theme
          pkgs.shared-mime-info
          pkgs.glycin-loaders
        ]
      }"
  '';

  meta = {
    description = "Luciole, a native Wayland file manager from the Noctalia ecosystem";
    homepage = "https://github.com/noctalia-dev/luciole";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "luciole";
  };
}

{ lib, stdenvNoCC, fetchFromGitHub, python3, tmux, git, poppler-utils, makeWrapper, util-linux, procps }:

stdenvNoCC.mkDerivation {
  pname = "fleetwright";
  version = "unstable-2026-12-08";

  src = fetchFromGitHub {
    owner = "ilyakubryakov";
    repo = "fleetwright";
    rev = "2b364ee63549d2756dd899993336508c06746785";
    hash = "sha256-FYv3v7hd2KikxIN+Hme2NJxXbSBnDn3D6F91jLaEvSw=";
  };

  nativeBuildInputs = [ makeWrapper ];
  buildInputs = [ python3 ];
  nativeCheckInputs = [ python3 tmux git util-linux procps ];

  dontConfigure = true;
  dontBuild = true;

  doCheck = true;
  checkPhase = ''
    runHook preCheck
    export HOME=$TMPDIR/home
    mkdir -p "$HOME"
    python3 -I -c 'import sqlite3; sqlite3.connect(":memory:").execute("create virtual table t using fts5(x)")'
    python3 -I -m unittest discover -s tests
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    root=$out/libexec/fleetwright
    mkdir -p "$root" $out/bin $out/share/fleetwright
    cp -r bin lib "$root"/
    find "$root" -name __pycache__ -type d -prune -exec rm -rf {} +
    cp config.example.toml "$root"/
    cp -r templates $out/share/fleetwright/
    cp LICENSE $out/share/fleetwright/
    mkdir -p $out/share/doc/fleetwright
    cp -r docs examples $out/share/doc/fleetwright/
    cp README.md LICENSE config.example.toml $out/share/doc/fleetwright/
    ln -s ../../fleetwright/templates $out/share/doc/fleetwright/templates
    patchShebangs "$root/bin"
    for tool in "$root"/bin/*; do
      makeWrapper "$tool" "$out/bin/$(basename "$tool")" \
        --suffix PATH : ${lib.makeBinPath [ tmux git poppler-utils procps util-linux ]}
    done
    runHook postInstall
  '';

  meta = {
    description = "Local harness for working with several coding agents: sessions, shared notes, search and a usage ledger";
    homepage = "https://github.com/ilyakubryakov/fleetwright";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "agent";
  };
}

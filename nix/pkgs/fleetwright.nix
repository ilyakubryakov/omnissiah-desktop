{ lib, stdenvNoCC, fetchFromGitHub, python3, tmux, git, poppler-utils, makeWrapper, util-linux, procps }:

stdenvNoCC.mkDerivation {
  pname = "fleetwright";
  version = "unstable-2026-12-23";

  src = fetchFromGitHub {
    owner = "ilyakubryakov";
    repo = "fleetwright";
    rev = "40d4fb4204ec8a25a5d464b01c13d44309353087";
    hash = "sha256-W2ZoNsyelgYBcV1n8FjCpEXIP5UkV3AO2/szqHBvA4A=";
  };

  nativeBuildInputs = [ makeWrapper ];
  buildInputs = [ python3 ];
  nativeCheckInputs = [ python3 tmux git util-linux procps ];

  dontConfigure = true;
  dontBuild = true;

  # The console tests exec agent-task directly in the build sandbox.
  postPatch = ''
    patchShebangs bin install.sh
  '';

  doCheck = true;
  checkPhase = ''
    runHook preCheck
    export HOME=$TMPDIR/home
    mkdir -p "$HOME"
    python3 -I -c 'import curses, sqlite3; sqlite3.connect(":memory:").execute("create virtual table t using fts5(x)")'
    python3 -I -m unittest discover -s tests
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    root=$out/libexec/fleetwright
    mkdir -p "$root" $out/bin $out/share/fleetwright
    cp -r bin lib "$root"/
    find "$root" -name __pycache__ -type d -prune -exec rm -rf {} +
    cp config.example.toml install.sh "$root"/
    # ForgeBraid finds the runtime by resolving bin/agent-console on PATH.
    # Keep the wrapped commands and Python modules under the same prefix.
    mkdir -p "$out/lib"
    ln -s "$root/lib/fleetwright" "$out/lib/fleetwright"
    cp -r templates $out/share/fleetwright/
    cp LICENSE $out/share/fleetwright/
    mkdir -p $out/share/doc/fleetwright
    cp -r docs examples $out/share/doc/fleetwright/
    cp README.md LICENSE config.example.toml $out/share/doc/fleetwright/
    ln -s ../../fleetwright/templates $out/share/doc/fleetwright/templates
    for tool in "$root"/bin/*; do
      makeWrapper "$tool" "$out/bin/$(basename "$tool")" \
        --suffix PATH : ${lib.makeBinPath [ tmux git poppler-utils procps util-linux python3 ]}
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

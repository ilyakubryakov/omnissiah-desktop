{ lib, stdenvNoCC, python3, makeWrapper, fleetwright, vaultPath, configDocs }:

stdenvNoCC.mkDerivation {
  pname = "oninix-agents";
  version = "3";
  src = ../agents;
  nativeBuildInputs = [ makeWrapper ];
  buildInputs = [ python3 ];
  dontConfigure = true;
  dontBuild = true;
  installPhase = ''
    install -Dm755 oninix-agents $out/libexec/oninix-agents
    substituteInPlace $out/libexec/oninix-agents --replace-fail @configDocs@ ${configDocs}
    patchShebangs $out/libexec/oninix-agents
    makeWrapper $out/libexec/oninix-agents $out/bin/oninix-agents \
      --set-default ONINIX_AGENTS_VAULT ${lib.escapeShellArg vaultPath} \
      --set-default ONINIX_AGENTS_FLEETWRIGHT_LIB ${fleetwright}/libexec/fleetwright/lib \
      --set-default ONINIX_AGENTS_VAULT_TEMPLATE ${fleetwright}/share/fleetwright/templates/vault \
      --set-default ONINIX_AGENTS_SUBAGENTS ${fleetwright}/share/fleetwright/templates/subagents
  '';
  meta.mainProgram = "oninix-agents";
}

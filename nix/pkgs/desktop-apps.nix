{ callPackage, img2pdf, qpdf, kdePackages, sshfs }:
let
  creative = callPackage ./creative.nix { };
  office = callPackage ./omacom-apps.nix { };
in {
  inherit (creative) folio;
  packages = [
    creative.folio creative.omasnap creative.omaview creative.omacalc
    creative.omacut creative.omawrite creative.plain
    office.hype office.signed office.monologue
    img2pdf qpdf kdePackages.kdeconnect-kde sshfs
  ];
}

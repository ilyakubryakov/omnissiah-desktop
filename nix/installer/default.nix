{ lib, stdenvNoCC, makeWrapper, python3, gum, pciutils, util-linux, cryptsetup, curl, networkmanager, nixos-install-tools, btrfs-progs, dosfstools, systemd, source ? "" }:
stdenvNoCC.mkDerivation {
  pname = "oninix-installer";
  version = "0.3";
  dontUnpack = true;
  nativeBuildInputs = [ makeWrapper ];
  installPhase = ''
    mkdir -p $out/share/oninix-installer $out/bin
    cp ${./oninix-installer.py} $out/share/oninix-installer/oninix-installer.py
    cp -r ${../template} $out/share/oninix-installer/template
    makeWrapper ${python3}/bin/python3 $out/bin/oninix-installer \
      --run 'if [ "$EUID" -ne 0 ]; then exec /run/wrappers/bin/sudo --preserve-env=WAYLAND_DISPLAY,DISPLAY,XDG_RUNTIME_DIR,XAUTHORITY -- "$0" "$@"; fi' \
      --add-flags "-I $out/share/oninix-installer/oninix-installer.py" \
      --set ONINIX_TEMPLATE $out/share/oninix-installer/template \
      --set ONINIX_SOURCE "${source}" \
      --prefix PATH : ${lib.makeBinPath [ gum pciutils util-linux cryptsetup curl networkmanager nixos-install-tools btrfs-progs dosfstools systemd ]}
  '';
  meta.mainProgram = "oninix-installer";
}

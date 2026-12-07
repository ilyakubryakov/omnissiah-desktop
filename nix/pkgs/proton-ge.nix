{ proton-ge-bin, fetchzip }:

proton-ge-bin.overrideAttrs (finalAttrs: previousAttrs: {
  version = "GE-Proton11-16";
  steamDisplayName = "GE-Proton";
  inherit (finalAttrs.passthru.variants.x86_64-linux) src toolName;
  postFixup = (previousAttrs.postFixup or "") + ''
    substituteInPlace "$steamcompattool/compatibilitytool.vdf" \
      --replace-fail '"display_name" "GE-Proton"' '"display_name" "${finalAttrs.version}"'
  '';
  passthru = previousAttrs.passthru // {
    variants.x86_64-linux = {
      toolName = "${finalAttrs.version}-x86_64";
      src = fetchzip {
        url = "https://github.com/GloriousEggroll/proton-ge-custom/releases/download/${finalAttrs.version}/${finalAttrs.version}-x86_64.tar.gz";
        hash = "sha256-AIv3wdmorDzC0usW8A2slIDKfGvUGHWm1w0TmFEudWo=";
      };
    };
  };
  meta = previousAttrs.meta // { platforms = [ "x86_64-linux" ]; };
})

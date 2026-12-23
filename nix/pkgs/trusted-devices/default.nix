{ pkgs, desktop }:
let
  python = pkgs.python3.withPackages (ps: [ ps.pygobject3 ]);
  controller = pkgs.runCommand "oninix-devices-sources" {} ''
    mkdir "$out"
    cp ${./control.py} "$out/control.py"
    cp ${./approval.py} "$out/approval.py"
  '';
  # Use the same Gliff revision as Remote Omarchy. Its --no-clipboard flag
  # belongs to the viewer. Keep the server off Wayland data-control as well.
  viewer = (with pkgs; rustPlatform.buildRustPackage {
    pname = "gliff"; version = "0.5.1";
    src = fetchFromGitHub {
      owner = "omacom"; repo = "gliff"; rev = "fc8cb3bf7e940ac8820ca16efb3735c150283061";
      hash = "sha256-j4BW8qNqBx39H4c1uqcYHs/OuGeC1laMuEXWFtc8UBA=";
    };
    cargoHash = "sha256-9QdsqnSy9dttYUhASP8UaD2RB4U8BBFCBD1q4nNB/Lk=";
    nativeBuildInputs = [ pkg-config nasm wrapGAppsHook4 ];
    buildInputs = [ libgbm dbus gtk4 libadwaita libva libdrm libxkbcommon vulkan-loader wayland ];
    postInstall = ''
      install -Dm644 pkgbuild/gliff.desktop "$out/share/applications/gliff.desktop"
      install -Dm644 pkgbuild/gliff.svg "$out/share/icons/hicolor/scalable/apps/gliff.svg"
      install -Dm644 -t "$out/share/licenses/gliff" LICENSE NOTICE
    '';
    preFixup = ''
      gappsWrapperArgs+=(--prefix LD_LIBRARY_PATH : ${lib.makeLibraryPath [ vulkan-loader libva ]})
    '';
  });
  gliff = viewer.overrideAttrs (old: {
    cargoBuildFlags = [ "--package" "gliff-server" ];
    cargoTestFlags = [ "--package" "gliff-server" ];
    postPatch = (old.postPatch or "") + ''
      substituteInPlace crates/gliff-server/src/session.rs \
        --replace-fail 'let compositor_clipboard = Clipboard::start(' 'let compositor_clipboard: Option<Clipboard> = None; if false { let _ = Clipboard::start(' \
        --replace-fail 'let (clip_out_tx, mut clip_out_rx) = outbound_channel();' '} let (clip_out_tx, mut clip_out_rx) = outbound_channel();'
    '';
  });
  # Gliff 0.5.1 launches ssh by name. Give it only a one-use local pipe.
  # The controller owns remote host selection and the actual SSH process.
  adapter = pkgs.writeShellScriptBin "ssh" ''
    set -eu
    if [[ "$1" == -G ]]; then
      echo 'stricthostkeychecking yes'
      exit 0
    fi
    [[ "$#" == 11 && "$1" == -T && "$2" == -o && "$3" == Compression=no &&
       "$4" == -o && "$5" == IPQoS=lowdelay && "$6" == -- && "$7" == "$CONTROL_PEER" &&
       "$8" == paired-display && "$9" == --stdio && "''${10}" == --output &&
       "''${11}" == "$CONTROL_OUTPUT" ]] || exit 1
    exec ${pkgs.socat}/bin/socat STDIO "UNIX-CONNECT:$CONTROL_PIPE"
  '';
  # Do not subscribe to the compositor clipboard, even with a modified viewer.
  server = pkgs.wayvnc.overrideAttrs (old: {
    postPatch = (old.postPatch or "") + ''
      substituteInPlace src/main.c \
        --replace-fail 'client_init_data_control(self);' 'if (false) client_init_data_control(self);' \
        --replace-fail 'nvnc_set_cut_text_fn(self->nvnc, on_client_cut_text);' 'if (false) nvnc_set_cut_text_fn(self->nvnc, on_client_cut_text);'
    '';
  });
in pkgs.writeShellScriptBin "oninix-devices" ''
  export PATH=${pkgs.lib.makeBinPath (with pkgs; [ openssh tailscale iproute2 systemd kitty libnotify ])}:/run/current-system/sw/bin
  export GDK_BACKEND=wayland
  ${pkgs.lib.optionalString desktop ''
  export ONINIX_CONTROL_SERVER=${server}/bin/wayvnc
  export ONINIX_GLIFF_ADAPTER=${adapter}/bin
  export ONINIX_GLIFF_VIEWER=${viewer}/bin/gliff
  export ONINIX_GLIFF_SERVER=${gliff}/bin/gliff-server
  ''}
  export GI_TYPELIB_PATH=${pkgs.lib.makeSearchPath "lib/girepository-1.0" (with pkgs; [
    gtk3 gtk-layer-shell gtk-vnc glib.out pango.out gdk-pixbuf atk harfbuzz cairo gobject-introspection
  ])}
  exec ${python}/bin/python3 -I ${controller}/control.py "$@"
''

{ lib, runCommand, callPackage, nodejs, python3, lua5_4, nix, bash, jq, qt6, ruff, shellcheck, ffmpeg-headless, quickshell, util-linux, tzdata }:
let
  src = lib.cleanSource ../.;
  fleetwright = callPackage ./pkgs/fleetwright.nix { };
  testPython = python3.withPackages (ps: [ ps.pillow ps.numpy ]);
in
runCommand "oninix-checks" { nativeBuildInputs = [ fleetwright nodejs testPython lua5_4 nix bash jq qt6.qtdeclarative ruff shellcheck ffmpeg-headless quickshell util-linux ]; } ''
  cp -r ${src} repo
  chmod -R u+w repo
  cd repo
  export PYTHONTZPATH=${tzdata}/share/zoneinfo LANG=C.UTF-8 TZDIR=${tzdata}/share/zoneinfo TZ=Europe/Berlin
  HOME=$TMPDIR PYTHONDONTWRITEBYTECODE=1 ONINIX_REQUIRE_QML_SMOKE=1 python3 -m unittest discover -s desktop/quickshell/tests
  for test in desktop/quickshell/tests/*.cjs; do
    node "$test"
  done
  HOME=$TMPDIR XDG_STATE_HOME=$TMPDIR/state ONINIX_THEME_ROOT="$PWD/desktop" bash desktop/bin/oninix-theme render-only >/dev/null
  python3 -IB nix/tests/test_desktop_scripts.py
  HOME=$TMPDIR python3 -IB nix/tests/test_single_shell_scripts.py
  HOME=$TMPDIR python3 -IB nix/tests/test_vram_guard.py
  HOME=$TMPDIR python3 -IB nix/tests/test_agents_live.py
  HOME=$TMPDIR python3 -IB nix/tests/test_shelf_dictation.py
  HOME=$TMPDIR python3 -IB nix/tests/test_updates.py
  HOME=$TMPDIR python3 -IB nix/tests/test_trusted_devices.py
  HOME=$TMPDIR python3 -IB nix/tests/test_relay_branding.py
  HOME=$TMPDIR python3 -IB nix/tests/test_core_hypr.py
  HOME=$TMPDIR python3 -IB nix/tests/test_icon_themes.py
  HOME=$TMPDIR python3 -IB nix/tests/test_noctalia_additions.py
  HOME=$TMPDIR python3 -IB nix/tests/test_shot_edit.py
  HOME=$TMPDIR python3 -IB nix/tests/test_theme_schedule.py
  HOME=$TMPDIR python3 -IB nix/greeter/tests/test_greeter_guard.py
  HOME=$TMPDIR python3 -IB nix/greeter/tests/test_greeter_qml.py
  ONINIX_TEST_FLEETWRIGHT_LIB=${fleetwright}/libexec/fleetwright/lib HOME=$TMPDIR python3 -IB nix/tests/test_agents.py
  for tool in agent agent-console agent-team agent-tool fleet-search agent-ledger agent-budget agent-docs-check agent-drift agent-plan agent-ask agent-task agent-evals agent-smoke agent-review; do
    HOME=$TMPDIR "$tool" --help > /dev/null
  done
  python3 -I -m py_compile nix/agents/oninix-agents
  ruff check --isolated --select E9,F --no-cache nix/agents/oninix-agents
  sed 's|@fleetwrightLib@|${fleetwright}/libexec/fleetwright/lib|; s|@configDocs@|/nonexistent|' nix/agents/oninix-agents > "$TMPDIR/oninix-agents"
  seed_home=$TMPDIR/agents-home
  mkdir -p "$seed_home"
  env -i PATH="$PATH" HOME="$seed_home" \
    ONINIX_AGENTS_VAULT_TEMPLATE=${fleetwright}/share/fleetwright/templates/vault \
    ONINIX_AGENTS_SUBAGENTS=${fleetwright}/share/fleetwright/templates/subagents \
    python3 -I "$TMPDIR/oninix-agents" seed
  env -i PATH="$PATH" HOME="$seed_home" fleet-search index > /dev/null
  env -i PATH="$PATH" HOME="$seed_home" fleet-search query 'project map' --no-save --source vault | grep -q 'Project Map.md'
  env -i PATH="$PATH" HOME="$seed_home" agent-docs-check "$seed_home/Vault" | grep -q clean
  stubs=$TMPDIR/stubs
  mkdir -p "$stubs"
  printf '#!/bin/sh\nexit 0\n' > "$stubs/claude"
  chmod +x "$stubs/claude"
  env -i PATH="$stubs:$PATH" HOME="$seed_home" agent --list | grep -q "claude .*stubs/claude"
  env -i PATH="$stubs:$PATH" HOME="$seed_home" agent --set claude | grep -q 'default agent: claude'
  env -i PATH="$stubs:$PATH" HOME="$seed_home" agent --which | grep -qx claude
  env -i PATH="$PATH" HOME="$seed_home" python3 -I "$TMPDIR/oninix-agents" seed | wc -l | grep -qx 0
  test -f ${fleetwright}/share/doc/fleetwright/templates/vault/README.md
  for test in nix/tests/*.test.lua; do
    HOME=$TMPDIR lua "$test"
  done
  for tool in oninix-install tools/release nix/layer/oninix-layer-* desktop/bin/* desktop/hypr/scripts/*; do
    case "$(head -1 "$tool")" in
      *python*) python3 -I -m py_compile "$tool" ;;
      *bash*|*sh) bash -n "$tool" ;;
    esac
  done
  python3 -I -m py_compile desktop/lib/*.py desktop/themes/*.py nix/installer/oninix-installer.py nix/greeter/greeter-guard.py nix/greeter/tests/*.py
  python_tools=(desktop/lib/*.py)
  shell_tools=(oninix-install tools/release)
  for tool in desktop/bin/*; do
    [ -f "$tool" ] || continue
    case "$tool" in desktop/bin/oninix-spirit) continue ;; esac
    case "$(head -1 "$tool")" in
      *python*) python_tools+=("$tool") ;;
      *bash*|*sh) shell_tools+=("$tool") ;;
    esac
  done
  ruff check --isolated --select E9,F --no-cache "''${python_tools[@]}"
  ruff check --isolated --select E9,F --no-cache nix/installer/oninix-installer.py nix/tests/test_installer.py nix/greeter/greeter-guard.py nix/greeter/tests/*.py
  shellcheck --severity=warning "''${shell_tools[@]}"
  find desktop/quickshell nix/greeter/quickshell nix/setup -name '*.qml' -print0 | xargs -0 -n1 qmlformat > /dev/null
  for file in desktop/hypr/*.lua nix/greeter/quickshell/hyprland.lua; do
    luac -p "$file"
  done
  HOME=$TMPDIR python3 -m unittest discover -s tests
  export HOME=$TMPDIR NIX_STATE_DIR=$TMPDIR/nix-state
  ONINIX_TEMPLATE=nix/template python3 -IB nix/tests/test_installer.py
  python3 -I - <<'EOF'
  import importlib.machinery, importlib.util, pathlib, tempfile

  loader = importlib.machinery.SourceFileLoader('spirit', 'desktop/bin/oninix-spirit')
  spec = importlib.util.spec_from_loader('spirit', loader)
  spirit = importlib.util.module_from_spec(spec)
  loader.exec_module(spirit)
  before = '{\n  extraPackages = with pkgs; [ ];\n}'
  after = before.replace('[ ]', '[ hello kdePackages.kate ]')
  assert spirit.layer_shape(before) == spirit.layer_shape(after)
  assert spirit.layer_shape(after + ' # outside') != spirit.layer_shape(before)
  try:
      spirit.layer_shape(before.replace('[ ]', '[ (pkgs.hello.override {}) ]'))
  except RuntimeError:
      pass
  else:
      raise AssertionError('Expected rejection of a layer package expression')
  with tempfile.TemporaryDirectory() as folder:
      original = pathlib.Path(folder) / 'auth.json'
      refreshed = pathlib.Path(folder) / 'new-auth.json'
      initial = b'{"auth":"old"}'
      original.write_bytes(initial)
      refreshed.write_text('{"auth":"refreshed"}')
      spirit.keep_refreshed_login(original, refreshed, initial)
      assert original.read_bytes() == refreshed.read_bytes()
      assert original.stat().st_mode & 0o777 == 0o600
      original.write_text('{"auth":"updated in another session"}')
      spirit.keep_refreshed_login(original, refreshed, initial)
      assert original.read_text() == '{"auth":"updated in another session"}'
  EOF
  touch $out
''

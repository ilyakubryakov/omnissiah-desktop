{ lib, runCommand, callPackage, nodejs, python3, lua5_4, nix, bash, qt6, ruff, shellcheck, ffmpeg-headless, quickshell, util-linux, tzdata }:
let
  src = lib.cleanSource ../.;
  fleetwright = callPackage ./pkgs/fleetwright.nix { };
in
runCommand "oninix-checks" { nativeBuildInputs = [ fleetwright nodejs python3 lua5_4 nix bash qt6.qtdeclarative ruff shellcheck ffmpeg-headless quickshell util-linux ]; } ''
  cp -r ${src} repo
  chmod -R u+w repo
  cd repo
  export LANG=C.UTF-8 TZDIR=${tzdata}/share/zoneinfo TZ=Europe/Berlin
  HOME=$TMPDIR PYTHONDONTWRITEBYTECODE=1 ONINIX_REQUIRE_QML_SMOKE=1 python3 -m unittest discover -s desktop/quickshell/tests
  for test in desktop/quickshell/tests/*.cjs; do
    node "$test"
  done
  python3 -IB nix/tests/test_desktop_scripts.py
  HOME=$TMPDIR python3 -IB nix/tests/test_updates.py
  HOME=$TMPDIR python3 -IB nix/tests/test_core_hypr.py
  ONINIX_TEST_FLEETWRIGHT_LIB=${fleetwright}/libexec/fleetwright/lib HOME=$TMPDIR python3 -IB nix/tests/test_agents.py
  for tool in agent fleet-search agent-ledger agent-budget agent-docs-check agent-drift agent-plan agent-ask agent-task agent-evals agent-smoke agent-review; do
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
  for tool in oninix-install nix/layer/oninix-layer-* desktop/bin/* desktop/hypr/scripts/*; do
    case "$(head -1 "$tool")" in
      *python*) python3 -I -m py_compile "$tool" ;;
      *bash*|*sh) bash -n "$tool" ;;
    esac
  done
  python3 -I -m py_compile desktop/lib/*.py desktop/themes/*.py nix/installer/oninix-installer.py
  python_tools=(desktop/lib/*.py)
  shell_tools=(oninix-install)
  for tool in desktop/bin/*; do
    [ -f "$tool" ] || continue
    case "$tool" in desktop/bin/oninix-spirit) continue ;; esac
    case "$(head -1 "$tool")" in
      *python*) python_tools+=("$tool") ;;
      *bash*|*sh) shell_tools+=("$tool") ;;
    esac
  done
  ruff check --isolated --select E9,F --no-cache "''${python_tools[@]}"
  shellcheck --severity=warning "''${shell_tools[@]}"
  find desktop/quickshell -name '*.qml' -print0 | xargs -0 -n1 qmlformat > /dev/null
  for file in desktop/hypr/*.lua; do
    luac -p "$file"
  done
  HOME=$TMPDIR python3 -m unittest discover -s tests
  export HOME=$TMPDIR NIX_STATE_DIR=$TMPDIR/nix-state
  ONINIX_TEMPLATE=nix/template python3 -I - <<'EOF'
  import importlib.machinery, importlib.util, json, pathlib, subprocess, tempfile
  from unittest.mock import patch
  spec = importlib.util.spec_from_file_location('installer', 'nix/installer/oninix-installer.py')
  m = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(m)
  answers = {'device': '/dev/vda', 'encrypt': True, 'luks': 'x', 'fullname': 'Demo "Quoted" User', 'user': 'demo',
             'password': 'p', 'hostname': 'oninix', 'timezone': 'Europe/Berlin', 'layout': 'us,ru', 'gpu': 'amd',
             'laptop': True, 'virt': "", 'features': ['gaming', 'ai', 'unity']}
  assert 'unity = true;' in m.settings(answers)
  for text in (m.settings(answers), m.disko_config('/dev/vda', True), m.disko_config('/dev/nvme0n1', False)):
      subprocess.run(['nix-instantiate', '--readonly-mode', '--parse', '-'], input=text, text=True, check=True, stdout=subprocess.DEVNULL)
  summary_answers = dict(answers, disk_label='/dev/vda', wired_profiles=[])
  with patch.object(m, 'collect', return_value=summary_answers), patch.object(m, 'confirm', return_value=False), patch.object(m, 'say') as say, patch.object(m, 'install') as install:
      assert m.interactive_install() is None
      say.assert_called_with('Nothing was changed.', m.BRASS)
      install.assert_not_called()
  disk = {'type': 'disk', 'path': '/dev/vda', 'model': str(), 'size': 64000000000, 'ro': False, 'mountpoints': [None]}
  mounted = {**disk, 'path': '/dev/vdb', 'children': [{'mountpoints': [None], 'children': [{'mountpoints': ['/iso']}]}]}
  with patch.object(subprocess, 'check_output', return_value=json.dumps({'blockdevices': [disk, mounted]})):
      assert [device for device, _ in m.disks()] == ['/dev/vda']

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

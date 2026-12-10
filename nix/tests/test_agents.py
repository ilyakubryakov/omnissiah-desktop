import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'desktop/lib'))

from oninix_desktop import agents as desktop_agents

TOOL = ROOT / 'nix/agents/oninix-agents'
SHIPPED = [*sorted((ROOT / 'nix/agents').rglob('*.md')), ROOT / 'nix/template/AGENTS.md', ROOT / 'nix/template/CLAUDE.md']
FORBIDDEN = ('/home/',)
FORBIDDEN_WORDS = frozenset((
    '338c6715466254eb',
    '5ce320dbb52ea769',
    '61f81855ff055930',
    '8be0b5445fca6eb1',
    'a1ce7a1b010b368f',
    'c19617e6ad67d9f6',
    'f94f71f41e59a99b',
))
PUBLIC_URL = 'github.com/ilyakubryakov/fleetwright'
MAX_ALWAYS_LOADED = 4000
APPLY_TOKEN = 'ONINIX_APPLY_STEP'


def load_tool():
    loader = importlib.machinery.SourceFileLoader('oninix_agents_tool', str(TOOL))
    spec = importlib.util.spec_from_loader('oninix_agents_tool', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class Seeding(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / 'home'
        self.home.mkdir()
        vault = Path(temp.name) / 'vault-template'
        (vault / 'Reference').mkdir(parents=True)
        (vault / 'README.md').write_text('starter\n')
        (vault / 'Reference/README.md').write_text('reference\n')
        subagents = Path(temp.name) / 'subagents'
        subagents.mkdir()
        (subagents / 'light-worker.md').write_text('light\n')
        docs = Path(temp.name) / 'docs'
        docs.mkdir()
        (docs / 'AGENTS.md').write_text('agents\n')
        (docs / 'CLAUDE.md').write_text('claude\n')
        lib = os.environ.get('ONINIX_TEST_FLEETWRIGHT_LIB')
        if not lib:
            stub = Path(temp.name) / 'stub-lib/fleetwright'
            stub.mkdir(parents=True)
            (stub / '__init__.py').write_text('')
            (stub / 'config.py').write_text(
                'import os, tomllib\nfrom pathlib import Path\n'
                'def vault_path():\n'
                '    try:\n        data = tomllib.loads(Path(os.environ["FLEETWRIGHT_CONFIG"] if os.environ.get("FLEETWRIGHT_CONFIG") else Path.home() / ".config/fleetwright/config.toml").read_text())\n'
                '    except FileNotFoundError:\n        data = {}\n'
                '    return Path(data.get("vault_path", "~/Vault")).expanduser()\n')
            lib = str(stub.parent)
        self.script = Path(temp.name) / 'oninix-agents'
        self.script.write_text(TOOL.read_text().replace('@configDocs@', str(docs)).replace('@fleetwrightLib@', lib))
        self.env = {
            'PATH': os.environ['PATH'], 'HOME': str(self.home),
            'ONINIX_AGENTS_VAULT_TEMPLATE': str(vault), 'ONINIX_AGENTS_SUBAGENTS': str(subagents),
            'ONINIX_AGENTS_CONFIG_DOCS': str(docs),
        }
        self.temp = Path(temp.name)

    def run_tool(self, *args, check=True, **env):
        result = subprocess.run([sys.executable, '-I', str(self.script), *args], env={**self.env, **env},
                                capture_output=True, text=True, timeout=30)
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_seed_creates_once_and_never_overwrites(self):
        first = self.run_tool('seed').stdout
        self.assertIn('vault: created', first)
        self.assertEqual((self.home / 'Vault/README.md').read_text(), 'starter\n')
        self.assertEqual((self.home / '.claude/agents/light-worker.md').read_text(), 'light\n')
        config = self.home / '.config/fleetwright/config.toml'
        self.assertEqual(config.read_text(), 'vault_path = "~/Vault"\n')
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        config.write_text('vault_path = "~/Notes"\n')
        (self.home / 'Vault/README.md').write_text('mine\n')
        (self.home / '.claude/agents/light-worker.md').unlink()
        (self.home / 'Vault/Reference/README.md').unlink()
        self.assertEqual(self.run_tool('seed').stdout, '')
        self.assertEqual(config.read_text(), 'vault_path = "~/Notes"\n')
        self.assertEqual((self.home / 'Vault/README.md').read_text(), 'mine\n')
        self.assertFalse((self.home / '.claude/agents/light-worker.md').exists())
        self.assertFalse((self.home / 'Vault/Reference/README.md').exists())

    def test_seed_keeps_existing_user_files(self):
        (self.home / '.config/fleetwright').mkdir(parents=True)
        (self.home / '.config/fleetwright/config.toml').write_text('default_agent = "codex"\n')
        (self.home / 'Vault').mkdir()
        (self.home / 'Vault/own.md').write_text('own\n')
        (self.home / '.claude/agents').mkdir(parents=True)
        (self.home / '.claude/agents/light-worker.md').write_text('custom\n')
        output = self.run_tool('seed').stdout
        self.assertIn('vault: kept', output)
        self.assertIn('fleetwright-config: kept', output)
        self.assertEqual((self.home / '.config/fleetwright/config.toml').read_text(), 'default_agent = "codex"\n')
        self.assertFalse((self.home / 'Vault/README.md').exists())
        self.assertEqual((self.home / '.claude/agents/light-worker.md').read_text(), 'custom\n')

    def test_seed_uses_the_configured_vault(self):
        self.run_tool('seed', '--vault', '~/Notes/Agents')
        self.assertTrue((self.home / 'Notes/Agents/README.md').is_file())
        self.assertIn('vault_path = "~/Notes/Agents"', (self.home / '.config/fleetwright/config.toml').read_text())

    def test_seed_follows_agent_config_directories(self):
        other = self.temp / 'claude-config'
        self.run_tool('seed', CLAUDE_CONFIG_DIR=str(other))
        self.assertTrue((other / 'agents/light-worker.md').is_file())
        self.assertFalse((self.home / '.claude').exists())

    def test_seed_honours_fleetwright_config_and_existing_vault_path(self):
        config = self.temp / 'custom.toml'
        config.write_text('vault_path = "~/Elsewhere"\n')
        self.run_tool('seed', FLEETWRIGHT_CONFIG=str(config))
        self.assertTrue((self.home / 'Elsewhere/README.md').is_file())
        self.assertFalse((self.home / 'Vault').exists())
        self.assertEqual(config.read_text(), 'vault_path = "~/Elsewhere"\n')

    def test_existing_config_without_vault_path_uses_the_fleetwright_default(self):
        (self.home / '.config/fleetwright').mkdir(parents=True)
        (self.home / '.config/fleetwright/config.toml').write_text('default_agent = "codex"\n')
        self.run_tool('seed', '--vault', '~/Custom')
        self.assertTrue((self.home / 'Vault/README.md').is_file())
        self.assertFalse((self.home / 'Custom').exists())

    def test_invalid_config_is_reported_and_nothing_is_stamped(self):
        (self.home / '.config/fleetwright').mkdir(parents=True)
        (self.home / '.config/fleetwright/config.toml').write_text('vault_path = [\n')
        result = self.run_tool('seed', check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn('invalid Fleetwright config', result.stderr)
        self.assertFalse((self.home / 'Vault').exists())
        stamp = self.home / '.local/state/oninix/agents-seed.json'
        done = json.loads(stamp.read_text())['items'] if stamp.exists() else {}
        self.assertNotIn('fleetwright-config', done)
        self.assertNotIn('vault', done)

    def test_failed_write_leaves_no_partial_file(self):
        tool = load_tool()
        target = self.temp / 'publish'
        target.mkdir()
        with patch.object(tool.os, 'fsync', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                tool.write_exclusive(target / 'file.md', b'data', 0o644)
        self.assertEqual(list(target.iterdir()), [])
        self.assertTrue(tool.write_exclusive(target / 'file.md', b'data', 0o644))
        self.assertFalse(tool.write_exclusive(target / 'file.md', b'other', 0o644))
        self.assertEqual(sorted(path.name for path in target.iterdir()), ['file.md'])
        self.assertEqual((target / 'file.md').read_bytes(), b'data')

    def test_wrong_typed_vault_path_is_an_invalid_config(self):
        (self.home / '.config/fleetwright').mkdir(parents=True)
        (self.home / '.config/fleetwright/config.toml').write_text('vault_path = 42\n')
        result = self.run_tool('seed', check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn('invalid Fleetwright config', result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        stamp = self.home / '.local/state/oninix/agents-seed.json'
        done = json.loads(stamp.read_text())['items'] if stamp.exists() else {}
        self.assertNotIn('fleetwright-config', done)
        self.assertNotIn('vault', done)

    def test_leftover_temporary_files_do_not_block_the_seed(self):
        vault = self.home / 'Vault'
        vault.mkdir()
        (vault / '.oninix-agents-tmp-README.md.99').write_text('half')
        self.assertIn('vault: created', self.run_tool('seed').stdout)
        self.assertEqual((vault / 'README.md').read_text(), 'starter\n')
        self.assertEqual([path.name for path in vault.rglob('*') if 'tmp' in path.name], [])

    def test_interrupted_seed_resumes_and_keeps_user_edits(self):
        vault = self.home / 'Vault'
        vault.mkdir()
        (vault / '.oninix-agents-seeding').write_text('')
        (vault / 'README.md').write_text('edited\n')
        self.run_tool('seed')
        self.assertEqual((vault / 'README.md').read_text(), 'edited\n')
        self.assertTrue((vault / 'Reference/README.md').is_file())
        self.assertFalse((vault / '.oninix-agents-seeding').exists())

    def test_installed_tool_does_not_choose_code_from_the_environment(self):
        text = TOOL.read_text()
        self.assertNotIn('FLEETWRIGHT_LIB', text.replace('@fleetwrightLib@', '').replace('FLEETWRIGHT_LIB = ', '').replace('lib=FLEETWRIGHT_LIB', ''))
        self.assertIn("FLEETWRIGHT_LIB = '@fleetwrightLib@'", text)

    def test_seed_writes_valid_toml_for_unusual_paths(self):
        path = '~/Notes \U0001F4DD "x" \\ y'
        self.run_tool('seed', '--vault', path)
        text = (self.home / '.config/fleetwright/config.toml').read_text()
        self.assertEqual(tomllib.loads(text)['vault_path'], path)

    def test_seed_does_not_follow_links_inside_the_vault_template_target(self):
        victim = self.temp / 'victim.md'
        victim.write_text('keep\n')
        vault = self.home / 'Vault'
        vault.mkdir()
        (vault / 'README.md').symlink_to(victim)
        self.assertIn('vault: kept', self.run_tool('seed').stdout)
        self.assertEqual(victim.read_text(), 'keep\n')

    def test_config_docs_has_no_caller_controlled_target_or_source(self):
        result = self.run_tool('config-docs', '--target', str(self.temp), check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('@configDocs@', TOOL.read_text())
        self.assertIn("DOCS_TARGET = '/etc/nixos'", TOOL.read_text())


class ConfigDocs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.tool = load_tool()
        self.templates = self.temp / 'templates'
        self.templates.mkdir()
        (self.templates / 'AGENTS.md').write_text('agents\n')
        (self.templates / 'CLAUDE.md').write_text('claude\n')
        self.target = self.temp / 'nixos'
        self.target.mkdir(mode=0o755)
        self.target.chmod(0o755)
        self.owner = os.getuid()

    def write(self, **overrides):
        values = {'target': str(self.target), 'templates': self.templates, 'owner': self.owner}
        return self.tool.write_docs(**{**values, **overrides})

    def test_creates_missing_files_with_mode_644(self):
        self.assertEqual(self.write(), 0)
        for name in ('AGENTS.md', 'CLAUDE.md'):
            self.assertEqual((self.target / name).stat().st_mode & 0o777, 0o644)
        self.assertEqual((self.target / 'AGENTS.md').read_text(), 'agents\n')

    def test_keeps_existing_files_and_never_follows_symlinks(self):
        victim = self.temp / 'victim'
        victim.write_text('victim\n')
        victim.chmod(0o600)
        (self.target / 'AGENTS.md').symlink_to(victim)
        (self.target / 'CLAUDE.md').symlink_to(self.temp / 'dangling')
        self.assertEqual(self.write(), 0)
        self.assertEqual(victim.read_text(), 'victim\n')
        self.assertEqual(victim.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.temp / 'dangling').exists())
        self.assertTrue((self.target / 'CLAUDE.md').is_symlink())

    def test_refuses_untrusted_directories(self):
        self.target.chmod(0o775)
        self.assertEqual(self.write(), 1)
        self.target.chmod(0o755)
        self.assertEqual(self.write(owner=self.owner + 1), 1)
        link = self.temp / 'link'
        link.symlink_to(self.target)
        self.assertEqual(self.write(target=str(link)), 1)
        self.assertEqual(self.write(target=str(self.temp / 'missing')), 1)
        self.assertEqual(list(self.target.iterdir()), [])


class ControlStationStatus(unittest.TestCase):
    def test_harness_status_reads_the_configured_notes_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / 'fleetwright').mkdir()
            (home / 'fleetwright/config.toml').write_text(f'vault_path = "{home}/Notes"\n')
            (home / 'Notes').mkdir()
            with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(home)}), patch.object(desktop_agents.shutil, 'which', return_value='/bin/x'):
                status = desktop_agents.harness()
            self.assertEqual(status['notes'], f'{home}/Notes')
            self.assertTrue(status['notesExist'])
            self.assertTrue(status['installed'])
            self.assertFalse(status['configInvalid'])
            self.assertIn('claude', status)
            self.assertIn('codex', status)
            (home / 'fleetwright/config.toml').write_text('vault_path = 42\n')
            with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(home)}):
                self.assertTrue(desktop_agents.harness()['configInvalid'])
            (home / 'fleetwright/config.toml').write_text('vault_path = [\n')
            with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(home)}):
                self.assertTrue(desktop_agents.harness()['configInvalid'])
            (home / 'fleetwright/config.toml').write_text(f'vault_path = "{home}/Notes"\n')
            with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(home / 'none')}), patch.object(desktop_agents.shutil, 'which', return_value=None):
                status = desktop_agents.harness()
            self.assertEqual(status['notes'], '~/Vault')
            self.assertFalse(status['installed'])

    def test_agy_account_and_default_agent_order(self):
        import oninix_agent_config as cfg
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            with patch.dict(os.environ, {'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                                          'XDG_STATE_HOME': str(home / '.local/state')}):
                with patch.object(desktop_agents.shutil, 'which', return_value='/bin/agy'):
                    row = desktop_agents.agy_account()
                    self.assertTrue(row['installed'])
                    self.assertFalse(row['signedIn'])
                    # Linux Secret Service OAuth leaves credential-user-scope under XDG_CONFIG_HOME.
                    (home / '.config/antigravity').mkdir(parents=True, mode=0o700)
                    (home / '.config/antigravity/credential-user-scope').write_text('user-scope-123\n')
                    row = desktop_agents.agy_account()
                    self.assertTrue(row['signedIn'])
                    self.assertEqual(row['method'], 'Google OAuth')
                # Default order keeps claude before codex and agy so existing users do not switch silently.
                with patch.object(cfg.shutil, 'which', side_effect=lambda name: f'/bin/{name}'):
                    self.assertEqual(cfg.default_agent(), 'claude')
                    cfg.set_default('agy')
                    self.assertEqual(cfg.default_agent(), 'agy')


class SpiritAgySupport(unittest.TestCase):
    def load_spirit(self):
        spec = importlib.util.spec_from_loader(
            'oninix_spirit_test',
            importlib.machinery.SourceFileLoader('oninix_spirit_test', str(ROOT / 'desktop/bin/oninix-spirit')),
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_spirit_agy_run_agent_sandbox_and_results(self):
        spirit = self.load_spirit()
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / '.gemini/antigravity-cli').mkdir(parents=True)
            (home / '.gemini/oauth_creds.json').write_text('{"token":"x"}')
            (home / '.gemini/antigravity-cli/installation_id').write_text('inst-1')
            state = home / 'state'
            state.mkdir()
            captured = {}

            def fake_run(cmd, cwd, input, stdout, stderr, **kwargs):
                args_file = Path(cmd[cmd.index('sh') + 3])
                captured['sandbox_args'] = args_file.read_bytes().decode().split('\0')
                captured['cmd'] = cmd
                captured['input'] = input
                # Verify .gemini in agent_home has mode 0700 even when installation_id exists.
                agent_gemini = args_file.parent / 'home' / '.gemini'
                captured['gemini_mode'] = agent_gemini.stat().st_mode & 0o777
                stdout.write(b'{"event":"result","result":{"status":"SUCCESS","response":"Updated settings."}}\n')
                return subprocess.CompletedProcess(cmd, 0)

            env = {
                'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                'ANTHROPIC_API_KEY': 'sk-ant', 'OPENAI_API_KEY': 'sk-oai', 'GEMINI_API_KEY': 'sk-gem',
            }
            with patch.dict(os.environ, env), \
                 patch.object(spirit, 'STATE', state), \
                 patch.object(spirit, 'LAYER_PROFILE', '1'), \
                 patch.object(spirit, 'EDITABLE', 'flake.nix'), \
                 patch.object(spirit.shutil, 'which', return_value='/usr/bin/agy'), \
                 patch.object(spirit.subprocess, 'run', side_effect=fake_run):
                proposal, summary = spirit.run_agent('agy', 'add git', 'before')
            self.assertEqual(proposal, 'before')
            self.assertEqual(summary, 'Updated settings.')
            self.assertEqual(captured['gemini_mode'], 0o700)
            self.assertIn('--mode', captured['cmd'])
            self.assertIn('accept-edits', captured['cmd'])
            self.assertNotIn('--dangerously-skip-permissions', captured['cmd'])
            self.assertIn('GEMINI_API_KEY', captured['sandbox_args'])
            self.assertNotIn('ANTHROPIC_API_KEY', captured['sandbox_args'])
            self.assertNotIn('OPENAI_API_KEY', captured['sandbox_args'])

            # Error result with exit code 0 must raise RuntimeError.
            def fake_error(cmd, cwd, input, stdout, stderr, **kwargs):
                stdout.write(b'{"event":"result","result":{"status":"ERROR","error":"quota exceeded"}}\n')
                return subprocess.CompletedProcess(cmd, 0)

            with patch.dict(os.environ, env), \
                 patch.object(spirit, 'STATE', state), \
                 patch.object(spirit, 'LAYER_PROFILE', '1'), \
                 patch.object(spirit, 'EDITABLE', 'flake.nix'), \
                 patch.object(spirit.shutil, 'which', return_value='/usr/bin/agy'), \
                 patch.object(spirit.subprocess, 'run', side_effect=fake_error):
                with self.assertRaisesRegex(RuntimeError, 'quota exceeded'):
                    spirit.run_agent('agy', 'add git', 'before')

            # INTERRUPTED or >64 KiB ERROR with exit code 0 must raise RuntimeError (never pass partial edits).
            for payload, expected in (
                (b'{"event":"result","result":{"status":"INTERRUPTED"}}\n', 'interrupted'),
                (('{"event":"result","result":{"status":"ERROR","error":"' + ('x' * 70000) + 'boom"}}\n').encode(), 'boom'),
                (b'{"event":"step_update","step_update":{"state":"DONE"}}\n', 'without a final result'),
            ):
                def fake_bad(cmd, cwd, input, stdout, stderr, _p=payload, **kwargs):
                    stdout.write(_p)
                    return subprocess.CompletedProcess(cmd, 0)

                with patch.dict(os.environ, env), \
                     patch.object(spirit, 'STATE', state), \
                     patch.object(spirit, 'LAYER_PROFILE', '1'), \
                     patch.object(spirit, 'EDITABLE', 'flake.nix'), \
                     patch.object(spirit.shutil, 'which', return_value='/usr/bin/agy'), \
                     patch.object(spirit.subprocess, 'run', side_effect=fake_bad):
                    with self.assertRaisesRegex(RuntimeError, expected):
                        spirit.run_agent('agy', 'add git', 'before')

            # API key mode passes --settings {"modelProvider":"gemini"}; keyring-only OAuth fails fast with guidance.
            (home / '.gemini/oauth_creds.json').unlink()
            with patch.dict(os.environ, env), \
                 patch.object(spirit, 'STATE', state), \
                 patch.object(spirit, 'LAYER_PROFILE', '1'), \
                 patch.object(spirit, 'EDITABLE', 'flake.nix'), \
                 patch.object(spirit.shutil, 'which', return_value='/usr/bin/agy'), \
                 patch.object(spirit.subprocess, 'run', side_effect=fake_run):
                spirit.run_agent('agy', 'add git', 'before')
            self.assertIn('--settings', captured['cmd'])
            self.assertIn('{"modelProvider":"gemini"}', captured['cmd'])

            no_key_env = {k: v for k, v in env.items() if k != 'GEMINI_API_KEY'}
            with patch.dict(os.environ, no_key_env, clear=True), \
                 patch.object(spirit, 'STATE', state), \
                 patch.object(spirit, 'LAYER_PROFILE', '1'), \
                 patch.object(spirit, 'EDITABLE', 'flake.nix'), \
                 patch.object(spirit.shutil, 'which', side_effect=lambda n: '/usr/bin/agy' if n == 'agy' else None):
                with self.assertRaisesRegex(RuntimeError, 'not signed in'):
                    spirit.run_agent('agy', 'add git', 'before')

            (home / '.config/antigravity').mkdir(parents=True, mode=0o700, exist_ok=True)
            (home / '.config/antigravity/credential-user-scope').write_text('scope-1\n')
            with patch.dict(os.environ, no_key_env, clear=True), \
                 patch.object(spirit, 'STATE', state), \
                 patch.object(spirit, 'LAYER_PROFILE', '1'), \
                 patch.object(spirit, 'EDITABLE', 'flake.nix'), \
                 patch.object(spirit.shutil, 'which', side_effect=lambda n: f'/usr/bin/{n}' if n in ('agy', 'claude') else None):
                with self.assertRaisesRegex(RuntimeError, 'desktop keyring.*oninix-spirit use claude'):
                    spirit.run_agent('agy', 'add git', 'before')


class ShippedInstructions(unittest.TestCase):
    def test_files_exist(self):
        self.assertGreaterEqual(len(SHIPPED), 9)
        for file in SHIPPED:
            self.assertTrue(file.is_file(), file)

    def test_no_personal_strings_or_forbidden_characters(self):
        for file in SHIPPED:
            text = file.read_text().replace(PUBLIC_URL, '')
            self.assertNotIn('ё', text, file)
            self.assertNotIn('Ё', text, file)
            self.assertNotIn('—', text, file)
            self.assertNotIn('–', text, file)
            lowered = text.lower()
            for word in FORBIDDEN:
                self.assertIsNone(re.search(r'(?<![a-z])' + re.escape(word) + r'(?![a-z])' if word.isalpha() else re.escape(word), lowered),
                                  f'{file} mentions {word}')
            for word in set(re.findall(r'[a-z0-9]+', lowered.replace(PUBLIC_URL, ''))):
                self.assertNotIn(hashlib.sha256(word.encode()).hexdigest()[:16], FORBIDDEN_WORDS, f'{file} contains a private word')

    def test_apply_step_placeholder_is_replaced(self):
        for file in (ROOT / 'nix/agents').rglob('*.md'):
            self.assertNotIn(APPLY_TOKEN, file.read_text(), file)

    def test_always_loaded_file_stays_short(self):
        self.assertLess(len((ROOT / 'nix/agents/system.md').read_bytes()), MAX_ALWAYS_LOADED)

    def test_system_file_points_only_at_shipped_files(self):
        shipped = {file.name for file in (ROOT / 'nix/agents').rglob('*.md') if 'skills' not in file.parts}
        skills = {file.parent.name for file in (ROOT / 'nix/agents/skills').rglob('SKILL.md')}
        text = (ROOT / 'nix/agents/system.md').read_text()
        for name in re.findall(r'/etc/oninix/agents/([A-Za-z.-]+)', text):
            self.assertIn(name, shipped)
        for name in re.findall(r'`(oninix-[a-z-]+)` skill', text):
            self.assertIn(name, skills)

    def test_skills_have_frontmatter_matching_their_folder(self):
        skills = sorted((ROOT / 'nix/agents/skills').rglob('SKILL.md'))
        self.assertEqual(len(skills), 2)
        for file in skills:
            match = re.match(r'---\nname: (\S+)\ndescription: (.+)\n---\n', file.read_text())
            self.assertIsNotNone(match, file)
            self.assertEqual(match[1], file.parent.name)

    def test_configuration_folder_pair_is_identical(self):
        self.assertEqual((ROOT / 'nix/template/AGENTS.md').read_bytes(), (ROOT / 'nix/template/CLAUDE.md').read_bytes())

    def test_tool_names_in_reference_exist_in_the_repository(self):
        text = (ROOT / 'nix/agents/reference/tools.md').read_text()
        desktop = {path.name for path in (ROOT / 'desktop/bin').iterdir()}
        for name in set(re.findall(r'`(oninix-[a-z-]+)`', text)):
            self.assertTrue(name in desktop or name == 'oninix-backup', name)

    def test_module_files_match_the_shipped_directory(self):
        module = (ROOT / 'nix/modules/agents.nix').read_text()
        listed = set(re.findall(r'"((?:reference/)?[a-z-]+\.md)"', module))
        shipped = {str(file.relative_to(ROOT / 'nix/agents')) for file in (ROOT / 'nix/agents').rglob('*.md') if 'skills' not in file.parts}
        self.assertEqual(listed, shipped)
        skills = set(re.findall(r'"(oninix-[a-z-]+)"', module))
        self.assertEqual(skills, {file.parent.name for file in (ROOT / 'nix/agents/skills').rglob('SKILL.md')})


if __name__ == '__main__':
    unittest.main()

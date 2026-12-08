import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'desktop/lib'))

from oninix_desktop import agents as desktop_agents

TOOL = ROOT / 'nix/agents/oninix-agents'
SHIPPED = [*sorted((ROOT / 'nix/agents').rglob('*.md')), ROOT / 'nix/template/AGENTS.md', ROOT / 'nix/template/CLAUDE.md']
FORBIDDEN = ('/home/',)
PUBLIC_URL = 'github.com/ilyakubryakov/fleetwright'
MAX_ALWAYS_LOADED = 3500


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
        self.env = {
            'PATH': os.environ['PATH'], 'HOME': str(self.home),
            'ONINIX_AGENTS_VAULT_TEMPLATE': str(vault), 'ONINIX_AGENTS_SUBAGENTS': str(subagents),
            'ONINIX_AGENTS_CONFIG_DOCS': str(docs),
        }
        self.temp = Path(temp.name)

    def run_tool(self, *args, check=True, **env):
        result = subprocess.run([sys.executable, '-I', str(TOOL), *args], env={**self.env, **env},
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

    def test_config_docs_adds_missing_files_only(self):
        target = self.temp / 'etc-nixos'
        target.mkdir()
        (target / 'CLAUDE.md').write_text('mine\n')
        output = self.run_tool('config-docs', '--target', str(target)).stdout
        self.assertIn('AGENTS.md: created', output)
        self.assertIn('CLAUDE.md: kept', output)
        self.assertEqual((target / 'CLAUDE.md').read_text(), 'mine\n')
        self.assertEqual((target / 'AGENTS.md').stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.run_tool('config-docs', '--target', str(self.temp / 'missing'), check=False).returncode, 1)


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
            with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(home / 'none')}), patch.object(desktop_agents.shutil, 'which', return_value=None):
                status = desktop_agents.harness()
            self.assertEqual(status['notes'], '~/Vault')
            self.assertFalse(status['installed'])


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

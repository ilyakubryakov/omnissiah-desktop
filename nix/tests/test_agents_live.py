import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / 'desktop'
sys.path.insert(0, str(DESKTOP / 'lib'))

import oninix_agents as agents_mod
import oninix_shell_policy as shell_policy

loader = importlib.machinery.SourceFileLoader('oninix_agents_live', str(DESKTOP / 'bin/oninix-agents-live'))
spec = importlib.util.spec_from_loader(loader.name, loader)
live = importlib.util.module_from_spec(spec)
loader.exec_module(live)

class AgentHelpersTests(unittest.TestCase):
    def test_shell_policy_splits_and_validates_pipelines(self):
        self.assertEqual(shell_policy.split_commands('cd /tmp && git status | head -n 5'),
                         [['cd', '/tmp'], ['git', 'status'], ['head', '-n', '5']])
        self.assertEqual(shell_policy.literal_pipeline('git status | grep modified'),
                         [['git', 'status'], ['grep', 'modified']])
        self.assertIsNone(shell_policy.literal_pipeline('echo $(id)'))

    def test_extra_agent_mode_and_launch_flags(self):
        self.assertEqual(agents_mod.extra_agent_mode('agy', ['--mode', 'auto']), 'interactive')
        self.assertEqual(agents_mod.extra_agent_mode('agy', ['-p', '/usage']), 'admin')
        self.assertEqual(agents_mod.extra_agent_mode('agy', ['-p', 'check tests']), 'headless')
        self.assertEqual(agents_mod.extra_agent_mode('agy', ['--input-format', 'stream-json']), 'headless')
        self.assertEqual(agents_mod.extra_agent_mode('opencode', ['run', 'check']), 'headless')
        self.assertEqual(agents_mod.extra_agent_mode('opencode', ['mcp']), 'admin')
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('ONINIX_AGENT_AUTO', None)
            self.assertEqual(agents_mod.default_launch_flags('agy'), [])
            self.assertEqual(agents_mod.default_launch_flags('claude'), [])
        with patch.dict(os.environ, ONINIX_AGENT_AUTO='1'):
            self.assertEqual(agents_mod.default_launch_flags('agy'), ['--mode', 'auto'])
            self.assertEqual(agents_mod.default_launch_flags('claude'), ['--permission-mode', 'auto'])
        self.assertEqual(agents_mod.peer_agents('agy'), ('codex', 'claude'))

    def test_agy_conversations_reads_sqlite_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'demo-repo'
            project.mkdir()
            db_path = Path(tmp) / 'conversation_summaries.db'
            conn = sqlite3.connect(db_path)
            conn.execute('''CREATE TABLE conversation_summaries (
                conversation_id TEXT, title TEXT, preview TEXT, step_count INTEGER,
                last_modified_time TEXT, status TEXT, workspace_uris TEXT,
                last_user_input_step_index INTEGER, parent_conversation_id TEXT,
                nesting_depth INTEGER, killed INTEGER)''')
            conn.execute(
                'INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                ('conv-1', 'Fix parser', 'preview', 12, '2026-12-10 10:00:00+00:00',
                 'CASCADE_RUN_STATUS_IDLE', json.dumps([project.as_uri()]), 2, '', 0, 0),
            )
            conn.commit()
            conn.close()
            rows = agents_mod.agy_conversations(directory=str(project), db_path=db_path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['id'], 'conv-1')
            self.assertEqual(rows[0]['title'], 'Fix parser')
            self.assertEqual(rows[0]['status'], 'idle')

class AgentsLiveTests(unittest.TestCase):
    def test_agy_action_unwraps_json_encoded_args(self):
        entries = [{
            'type': 'PLANNER_RESPONSE',
            'tool_calls': [{'name': 'edit_file', 'args': {'Path': '"/tmp/demo/file.py"'}}],
        }]
        self.assertEqual(live.agy_action(entries), ('writing', 'Edit file.py'))

        cmd_entries = [{
            'type': 'PLANNER_RESPONSE',
            'tool_calls': [{'name': 'run_command', 'args': {'CommandLine': '"git status"'}}],
        }]
        with patch.object(live, 'known_program', return_value=True):
            self.assertEqual(live.agy_action(cmd_entries), ('reading', 'git status'))
            self.assertIsNone(live.agy_net(cmd_entries))

            push_entries = [{
                'type': 'PLANNER_RESPONSE',
                'tool_calls': [{'name': 'run_command', 'args': {'CommandLine': '"git push origin main"'}}],
            }]
            self.assertEqual(live.agy_net(push_entries), 'git')

    def test_claude_and_codex_actions_and_prompts(self):
        claude_entries = [{'type': 'assistant', 'message': {'content': [
            {'type': 'tool_use', 'id': 't1', 'name': 'Edit', 'input': {'file_path': '/tmp/demo/app.py'}},
        ]}}]
        self.assertEqual(live.claude_action(claude_entries), ('writing', 'Edit app.py'))

        codex_entries = [{'type': 'event_msg', 'payload': {'type': 'task_complete'}}]
        self.assertEqual(live.codex_action(codex_entries), ('idle', 'Done'))

        rule = '─' * 16
        agy_screen = f'{rule}\n> \x1b[2mAsk anything...\x1b[0m\n{rule}\n'
        self.assertTrue(live.empty_prompt('agy', 2, 1, agy_screen))
        self.assertFalse(live.empty_prompt('agy', 2, 1, f'{rule}\n> user draft\n{rule}\n'))

        claude_screen = f'{rule}\n❯\n{rule}\n'
        self.assertTrue(live.empty_prompt('claude', 2, 1, claude_screen))

    def test_collector_tracks_claude_and_has_no_private_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp) / 'proc'
            claude = Path(tmp) / 'claude'
            work = Path(tmp) / 'demo-app'
            work.mkdir()
            (proc / '100').mkdir(parents=True)
            (proc / '100/comm').write_text('oninix-spirit\n')
            (proc / '100/cmdline').write_bytes(b'/usr/bin/oninix-spirit\0')
            (proc / '100/status').write_text('Name:\toninix-spirit\nPPid:\t1\n')

            (proc / '200').mkdir(parents=True)
            (proc / '200/comm').write_text('claude\n')
            (proc / '200/cmdline').write_bytes(b'claude\0-p\0check\0')
            (proc / '200/status').write_text('Name:\tclaude\nPPid:\t100\n')
            os.symlink(str(work), proc / '200/cwd')
            (proc / '200/stat').write_text('200 (claude) S 100 1 1 0 0 0 0 0 0 0 0 0 0 0 20 0 1 0 100 0 0\n')
            (proc / 'stat').write_text('btime 1700000000\n')

            collector = live.Collector(proc=proc, claude=claude, panes=lambda: {})
            snap = collector.collect(now=1700000500.0)
            self.assertEqual(len(snap['agents']), 1)
            agent = snap['agents'][0]
            self.assertEqual(agent['character'], 'claude')
            self.assertEqual(agent['task'], 'Machine Spirit')
            self.assertEqual(set(agents_mod.AGENTS), {'claude', 'codex', 'agy', 'opencode'})

if __name__ == '__main__':
    unittest.main()

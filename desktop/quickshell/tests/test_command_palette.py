"""Unified OniNix Command Palette tests using isolated fixtures only."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
DESKTOP = ROOT / "desktop"
QUICKSHELL = DESKTOP / "quickshell"
BIN = DESKTOP / "bin"
sys.path.insert(0, str(DESKTOP / "lib"))

import oninix_agent_tmux as agent_tmux
import oninix_commands as commands
import oninix_palette_sources as sources
import oninix_picker as picker
import oninix_shelf as shelf_mod


def load_launcher():
    loader = importlib.machinery.SourceFileLoader("oninix_launcher_test", str(BIN / "oninix-launcher"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def run_offscreen_qml(testcase, qml, *, helpers=None, state=None, prepare=None, desktop_entries=None):
    shell = shutil.which("quickshell")
    if not shell:
        testcase.skipTest("Quickshell required")
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        source = home / "quickshell"
        shutil.copytree(QUICKSHELL, source, ignore=shutil.ignore_patterns("assets", "tests"))
        runtime = home / "runtime"
        runtime.mkdir(mode=0o700)
        bin_dir = home / "bin"
        bin_dir.mkdir(parents=True)
        for name, script in (helpers or {}).items():
            helper = bin_dir / name
            helper.write_text(script)
            helper.chmod(0o700)
        for name, text in (state or {}).items():
            saved = home / "state" / name
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_text(text)
        if prepare:
            prepare(source, bin_dir)
        config = source / "palette-test.qml"
        config.write_text(qml)
        env = dict(
            os.environ,
            HOME=tmp,
            PATH=f"{bin_dir}:{os.environ.get('PATH', '')}",
            XDG_RUNTIME_DIR=str(runtime),
            XDG_CACHE_HOME=str(home / "cache"),
            XDG_CONFIG_HOME=str(home / "config"),
            XDG_STATE_HOME=str(home / "state"),
            ONINIX_PROJECTS=str(home / "Projects"),
            QT_QPA_PLATFORM="offscreen",
            QT_QUICK_BACKEND="software",
            TZ="UTC",
        )
        if desktop_entries is not None:
            data = home / "data"
            apps = data / "applications"
            apps.mkdir(parents=True)
            for name, title in desktop_entries.items():
                (apps / (name + ".desktop")).write_text(
                    f"[Desktop Entry]\nType=Application\nName={title}\nExec=false\nCategories=Utility;\n"
                )
            env.update(XDG_DATA_HOME=str(data), XDG_DATA_DIRS=str(home / "system-data"))
        for key in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "ONINIX_LAPTOP"):
            env.pop(key, None)
        env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=" + str(runtime / "no-bus")
        result = subprocess.run([shell, "--no-color", "-p", str(config)], env=env,
                                text=True, capture_output=True, timeout=12)
        output = result.stdout + result.stderr
        testcase.assertEqual(result.returncode, 0, output)
        return output


class CommandPaletteBackendTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = self.home = Path(tmp.name)
        env = patch.dict(
            os.environ,
            HOME=str(home),
            TMUX_TMPDIR=str(home),
            XDG_RUNTIME_DIR=str(home / "run"),
            XDG_STATE_HOME=str(home / "state"),
            XDG_CACHE_HOME=str(home / "cache"),
            XDG_CONFIG_HOME=str(home / "config"),
            ONINIX_PROJECTS=str(home / "Projects"),
        )
        env.start()
        self.addCleanup(env.stop)
        self.launched = []
        self.launcher = SimpleNamespace(
            PROJECTS=home / "Projects",
            CACHE=home / "cache",
            EXCLUDED={".git", "node_modules"},
            warm_cache=lambda: None,
            live_agents=lambda: [],
            workstation_actions=lambda **_: {},
            open_project=lambda path, action, **_: self.launched.append((path, action)),
            is_task_worktree=lambda _n: False,
            agent_list=lambda: [("Lake", "team/lake", "Agent project")],
            agent_directory=lambda value: home / "Projects" / value,
            launch=self.launched.append,
            open_agent_in=lambda path, action, **kw: self.launched.append((path, action, kw)),
            capabilities=lambda: dict(terminal=True, code=True, emacs=False, folder=True, agents=["claude"], hasAgent=True),
        )
        self.session = commands.Session(self.launcher)

    def test_launcher_cli_routes_all_scopes_via_ipc_and_offers_recovery(self):
        tools = (QUICKSHELL / "bar/ToolsPanel.qml").read_text()
        self.assertIn('["oninix-shell", "ipc", "call", "--", "cheat", "show"]', tools)
        main = runpy.run_path(str(BIN / "oninix-launcher"))["main"]
        with patch.dict(os.environ, WAYLAND_DISPLAY="", PATH="", USER=""), patch.object(sys, "argv", ["oninix-launcher"]), \
                patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"true\n")) as ipc:
            main()
            self.assertEqual(ipc.call_args.args[0], ["oninix-shell", "ipc", "call", "--", "commands", "toggle"])
            for flag, expected in (("actions", "actions"), ("agents", "agents"), ("projects", "projects"),
                                   ("shelf", "shelf"), ("apps", "apps"), ("files", "files"), ("search", "files")):
                sys.argv[:] = ["oninix-launcher", "--show-" + flag]
                main()
                self.assertEqual(ipc.call_args.args[0], ["oninix-shell", "ipc", "call", "--", "commands", "show", expected])
            for scope in ("projects", "files", "agents", "actions"):
                sys.argv[:] = ["oninix-launcher", scope]
                main()
                self.assertEqual(ipc.call_args.args[0][-2:], ["show", scope])
            warning = b"WARN: locale unavailable\nUsing a fallback.\n"
            ipc.return_value.stdout = warning + b"true\n"
            main()
            for code, reply in ((0, b"false\n"), (0, warning + b"false\n"), (0, b""),
                                (0, warning), (0, b"not true\n"), (1, warning + b"true\n")):
                ipc.return_value = SimpleNamespace(returncode=code, stdout=reply)
                with self.assertRaisesRegex(SystemExit, "oninix-panel-restart"):
                    main()
            ipc.side_effect = subprocess.TimeoutExpired("fixture", 2)
            with self.assertRaisesRegex(SystemExit, "oninix-panel-restart"):
                main()

    def test_live_sessions_attach_confirm_end_and_reject_stale(self):
        entry = agent_tmux.Session(20, "agy-demo", False, "Synthetic topic", "$2", "100:200", False)
        stopping = agent_tmux.Session(15, "claude-demo", True, "Stopping task", "$3", "100:201", True)
        self.launcher.live_agents = lambda: [
            ("Synthetic topic", "Antigravity · lake · background · 1 min ago · agy-demo · team/lake", "team/lake", entry),
            ("Stopping task", "Claude · lake · on screen · 2 min ago · force-close pending · claude-demo · team/lake", "team/lake", stopping),
        ]
        self.launcher.run_session = lambda rel, session, action: self.launched.append((session, action))
        self.launcher.resume_options = lambda _: [("Saved chat", "Recent", "opaque-id")]
        self.launcher.resume_agy = lambda _, key: self.launched.append(key)

        query = dict(op="query", kind="agents", serial=5, text="")
        reply = self.session.dispatch(query)
        rows = reply["rows"]
        self.assertTrue(rows[0]["live"] and not rows[0]["attached"] and not rows[0]["stopping"])
        self.assertTrue(rows[1]["live"] and rows[1]["attached"] and rows[1]["stopping"])
        self.assertNotIn(entry.id, str(rows))
        self.assertNotIn(entry.generation, str(rows))
        self.assertEqual(reply["capabilities"]["emacs"], False)

        # Attach live session
        request = dict(op="open", serial=5, index=0)
        self.session.dispatch(request)
        self.assertEqual(self.launched.pop(), (entry, "attach"))

        # End requires confirmation; invalid/replayed confirm is rejected
        prompt = self.session.dispatch(dict(request, action="end"))
        self.assertIn("Ask agy-demo to exit?", prompt["confirm"])
        self.assertFalse(self.launched)
        confirm = dict(request, op="confirm")
        with self.assertRaises(ValueError):
            self.session.dispatch(dict(confirm, index=1))
        with self.assertRaises(ValueError):
            self.session.dispatch(confirm)

        # Confirmed end runs for exact entry
        self.session.dispatch(dict(request, action="end"))
        self.session.dispatch(confirm)
        self.assertEqual(self.launched.pop(), (entry, "end"))

        # Stopping session asks for Force close
        force_prompt = self.session.dispatch(dict(op="open", serial=5, index=1, action="end"))
        self.assertIn("Force close claude-demo?", force_prompt["confirm"])

        # Resume agy returns opaque picker options
        options_reply = self.session.dispatch(dict(request, action="resume"))
        self.assertNotIn("opaque-id", str(options_reply))
        self.session.dispatch(dict(request, op="resume"))
        self.assertEqual(self.launched.pop(), "opaque-id")

        # Stale confirmation rejected after a new query
        self.session.dispatch(dict(request, action="end"))
        self.session.dispatch(dict(query, serial=6))
        with self.assertRaises(ValueError):
            self.session.dispatch(confirm)

    def test_two_similar_projects_actions_and_missing_tools_in_projects_and_all(self):
        launcher = load_launcher()
        oak_a = self.home / "Projects/work/Oak A"
        oak_b = self.home / "Projects/work/Oak B"
        for directory in (oak_a, oak_b):
            (directory / ".git").mkdir(parents=True)
        session = commands.Session(launcher)

        # Missing tools report cleanly without crashing
        with patch.object(launcher, "warm_cache"), \
                patch.object(launcher, "resolve_executable", return_value=None):
            caps = launcher.capabilities()
            self.assertEqual(caps, dict(terminal=False, code=False, emacs=False, folder=False, agents=[], hasAgent=False))
            reply = session.dispatch(dict(op="query", serial=1, kind="all", text="Oak"))
            self.assertEqual([r["title"] for r in reply["rows"] if r["kind"] == "projects"], ["Oak A", "Oak B"])
            oak_b_idx = next(r["index"] for r in reply["rows"] if r["kind"] == "projects" and r["title"] == "Oak B")
            self.assertEqual(session.dispatch(dict(op="open", serial=1, index=oak_b_idx, action="code"))["missingTool"], "VS Code")
            self.assertEqual(session.dispatch(dict(op="open", serial=1, index=oak_b_idx, action="emacs"))["missingTool"], "Emacs")
            self.assertEqual(session.dispatch(dict(op="open", serial=1, index=oak_b_idx, action="terminal"))["missingTool"], "Terminal (kitty)")
            self.assertTrue(session.dispatch(dict(op="open", serial=1, index=oak_b_idx, action="agent"))["missingAgent"])
            self.assertTrue(session.dispatch(dict(op="open", serial=1, index=oak_b_idx, action="resume"))["missingAgent"])

        # Installed tools dispatch cleanly on exact Oak B project (with xdg-open / emacs fallbacks)
        bins = {"kitty": "/bin/kitty", "code": "/bin/code", "emacs": "/bin/emacs",
                "xdg-open": "/bin/xdg-open", "claude": "/bin/claude"}
        calls = []
        with patch.object(launcher, "warm_cache"), \
                patch.object(launcher, "resolve_executable", side_effect=bins.get), \
                patch.object(launcher, "default_agent", return_value="claude"), \
                patch.object(launcher, "agent_sessions", return_value={}), \
                patch.object(launcher, "launch", side_effect=calls.append), \
                patch("shutil.which", return_value=None):
            reply = session.dispatch(dict(op="query", serial=2, kind="projects", text="Oak"))
            oak_b_idx = next(r["index"] for r in reply["rows"] if r["title"] == "Oak B")
            for action in ("folder", "terminal", "code", "emacs", "agent", "new", "resume"):
                res = session.dispatch(dict(op="open", serial=2, index=oak_b_idx, action=action))
                self.assertTrue(res["done"], action)
            self.assertEqual(calls[0], ["/bin/xdg-open", str(oak_b)])
            self.assertEqual(calls[1], ["/bin/kitty", "--detach", "--directory", str(oak_b)])
            self.assertEqual(calls[2], ["/bin/code", str(oak_b)])
            self.assertEqual(calls[3], ["/bin/emacs", str(oak_b)])
            self.assertIn(str(oak_b), calls[4])
            self.assertIn("--resume", calls[6])

        # Private draft op is rejected in OniNix
        with self.assertRaises(ValueError):
            session.dispatch(dict(op="draft", serial=2, text="hello"))

    def test_fleetwright_auto_and_explicit_engine(self):
        launcher = load_launcher()
        project = launcher.PROJECTS / "Demo"
        project.mkdir(parents=True)
        bins = {name: "/bin/" + name for name in ("agent", "fleet-search", "kitty", "codex", "agy")}
        with patch.object(launcher, "resolve_executable", side_effect=bins.get), \
                patch.object(launcher, "launch", side_effect=self.launched.append), \
                patch.object(launcher, "new_agent_session") as new, \
                patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="codex\n")) as run:
            launcher.open_project(project, "agent")
            self.assertEqual(self.launched.pop()[-1], "/bin/agent")
            launcher.open_project(project, "new")
            self.assertEqual(self.launched.pop()[-2:], ["/bin/agent", "--new"])
            launcher.open_project(project, "new", engine="agy")
            new.assert_called_once_with(project, "agy")
            run.assert_not_called()
            launcher.open_project(project, "resume")
            self.assertEqual(run.call_args.args[0], ["/bin/agent", "--which"])
            new.assert_called_with(project, "codex", "resume")

    def test_file_scope_includes_project_documents_without_hidden_or_task_files(self):
        launcher = load_launcher()
        project = launcher.PROJECTS / "Demo"
        name = "Fixture.txt"
        for folder in (project, project / "keys", project / ".internal", project / "demo-task-01234567"):
            folder.mkdir(parents=True)
            (folder / name).touch()
        session = commands.Session(launcher)
        reply = session.dispatch(dict(op="query", serial=1, kind="files", text="Fixture"))
        self.assertEqual([(r["title"], r["detail"]) for r in reply["rows"]], [(name, "Projects/Demo")])
        with patch.object(launcher, "launch", side_effect=self.launched.append), \
                patch.object(launcher, "resolve_executable", return_value="/bin/xdg-open"):
            session.dispatch(dict(op="open", serial=1, index=0))
            self.assertEqual(self.launched, [["/bin/xdg-open", str(project / name)]])

    def test_ollama_actions_use_the_fixed_unit_without_sudo(self):
        launcher = load_launcher()
        bins = {name: "/bin/" + name for name in ("kitty", "systemctl", "ollama")}
        with patch.object(launcher, "resolve_executable", side_effect=bins.get):
            actions = launcher.workstation_actions()
        for verb in ("start", "stop"):
            self.assertEqual(actions["ai-" + verb][2], [
                "/bin/kitty", "--hold", "-e", "/bin/systemctl", "--no-ask-password", verb, "ollama.service"
            ])

    def test_tmux_identity_verification_and_missing_tmux_fallback(self):
        launcher = load_launcher()
        project = self.home / "Projects/demo"
        project.mkdir(parents=True)
        live = agent_tmux.Session(100, "claude-demo", False, "Work", "$4", "55:999", False)
        changed = agent_tmux.Session(101, "claude-demo", False, "Work", "$4", "55:1000", False)

        # Changed generation is refused before attaching or ending
        with patch.object(launcher, "agent_sessions", return_value={os.path.realpath(project): [changed]}):
            with self.assertRaisesRegex(ValueError, "Session changed"):
                launcher.run_session("demo", live, "attach")
            with self.assertRaisesRegex(ValueError, "Session changed"):
                launcher.run_session("demo", live, "end")

        # Matching generation dispatches attach / end cleanly
        launched = []
        with patch.object(launcher, "agent_sessions", return_value={os.path.realpath(project): [live]}), \
                patch.object(launcher, "resolve_executable", return_value="/bin/kitty"), \
                patch.object(launcher, "launch", side_effect=launched.append):
            launcher.run_session("demo", live, "attach")
            self.assertEqual(launched.pop()[-5:], ["--attach", str(project), live.id, live.name, live.generation])
            launcher.run_session("demo", live, "end")
            self.assertEqual(launched.pop()[-2:], ["55:999", "graceful"])

        # Recheck inside the new terminal. Names and numeric ids can both be reused.
        for sid, generation in (("$5", live.generation), (live.id, changed.generation), (live.id, live.generation)):
            output = f"{project}\t10\t{live.name}\t0\t{sid}\t{generation}\t0\tTopic\n"
            with patch.object(agent_tmux, "list_sessions", return_value=SimpleNamespace(returncode=0, stdout=output)), \
                    patch.object(agent_tmux, "log"), patch("builtins.input"), patch("sys.stderr"), \
                    patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
                result = agent_tmux.attach(project, live.id, live.name, live.generation)
                if (sid, generation) == (live.id, live.generation):
                    self.assertEqual(result, 0)
                    self.assertIn(generation, run.call_args.args[0][-3])
                    self.assertIn("attach-session", run.call_args.args[0][-2])
                    self.assertEqual(run.call_args.args[0][-1], agent_tmux.REFUSED)
                else:
                    self.assertEqual(result, 1)
                    run.assert_not_called()

        # parse_sessions ignores malformed lines and sorts by activity
        parsed = agent_tmux.parse_sessions(
            f"{project}\t10\tclaude-demo\t0\t$2\t1:100\t0\t✳ Topic A\n"
            f"{project}\t20\tcodex-demo\t1\t$5\t1:101\t%1:243\tTopic B\n"
            "bad\tline\n"
        )
        entries = parsed[os.path.realpath(project)]
        self.assertEqual([(e.name, e.attached, e.stop_pending, e.topic) for e in entries],
                         [("codex-demo", True, True, "Topic B"), ("claude-demo", False, False, "Topic A")])

        # run_in_tmux falls back cleanly to execv when tmux is missing
        with patch("shutil.which", side_effect=lambda name: "/bin/claude" if name == "claude" else None), \
                patch("os.execv") as execv:
            agent_tmux.run_in_tmux("claude", ["claude", "--resume"])
            execv.assert_called_once_with("/bin/claude", ["/bin/claude", "--resume"])

    def test_duplicate_topics_keep_session_names_and_enable_socket_recovery(self):
        launcher = load_launcher()
        project = launcher.PROJECTS / "Demo"
        project.mkdir(parents=True)
        a = agent_tmux.Session(100, "codex-demo", False, "Topic", "$1", "55:999", False)
        b = a._replace(id="$2", name="codex-demo-2")
        session = commands.Session(launcher)
        with patch.object(launcher, "agent_sessions", return_value={str(project): [a, b]}) as discover:
            rows = session.dispatch(dict(op="query", serial=1, kind="agents", text="Topic"))["rows"]
            discover.assert_called_once_with(recover=True)
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["detail"], rows[1]["detail"])
        for row, entry in zip(rows, [b, a]):
            self.assertTrue(row["detail"].startswith(entry.name + " · "))
            prompt = session.dispatch(dict(op="open", action="end", serial=1, index=row["index"]))
            self.assertIn(entry.name + " ", prompt["confirm"])

    def test_failed_tmux_guards_report_refusal(self):
        project = self.home
        name, sid, generation = "codex-demo", "$0", "33:999"
        for pending in (False, True):
            token = "%1:243" if pending else ""
            output = f"{project}\t10\t{name}\t0\t{sid}\t{generation}\t{token}\tTopic\n"
            failed = SimpleNamespace(returncode=1, stderr="")
            with patch.object(agent_tmux, "list_sessions", return_value=SimpleNamespace(returncode=0, stdout=output)), \
                    patch.object(agent_tmux, "agent_pane", return_value=("%1", "243")), \
                    patch.object(agent_tmux, "tmux", return_value=failed) as command, \
                    patch.object(agent_tmux, "notify") as notify:
                self.assertEqual(agent_tmux.end_session(project, sid, name, generation, pending, token), 1)
                self.assertEqual(command.call_args.args[-1], agent_tmux.REFUSED)
                self.assertIn("refused", notify.call_args.args[0])
            with patch.object(agent_tmux, "list_sessions", return_value=SimpleNamespace(returncode=0, stdout=output)), \
                    patch.object(agent_tmux, "log"), patch("builtins.input") as wait, patch("sys.stderr"), \
                    patch.object(subprocess, "run", return_value=failed):
                self.assertEqual(agent_tmux.attach(project, sid, name, generation), 1)
                wait.assert_called_once()

    @unittest.skipUnless(shutil.which("tmux"), "requires a private tmux server")
    def test_force_close_is_bound_to_the_confirmed_process(self):
        server = ["tmux", "-f", "/dev/null", "-S", str(self.home / "force.sock")]
        tmux = agent_tmux.tmux
        name = Path(sys.executable).name + "-demo"

        def current():
            return agent_tmux.verified_sessions(agent_tmux.list_sessions().stdout)[str(self.home)][0]

        with patch.object(agent_tmux, "TMUX", server), patch.object(agent_tmux, "notify"), \
                patch.dict(os.environ, SHELL="/bin/sh"):
            try:
                agent = [sys.executable, "-c", "import signal,time; signal.signal(signal.SIGINT,signal.SIG_IGN); "
                         "open('ready','w').close(); time.sleep(15)"]
                tmux("new-session", "-d", "-c", str(self.home), "-s", name, "--", *agent).check_returncode()
                for _ in range(100):
                    if (self.home / "ready").exists():
                        break
                    time.sleep(.02)
                entry = current()
                old = ":".join(agent_tmux.agent_pane(entry.id, entry.tool))
                ticks = iter([0, 11])
                clock = SimpleNamespace(monotonic=lambda: next(ticks), sleep=lambda _: None)
                with patch.object(agent_tmux, "time", clock):
                    self.assertEqual(agent_tmux.end_session(self.home, entry.id, name, entry.generation, False), 1)
                self.assertEqual(current().pending_token, old)
                args = (self.home, entry.id, entry.name, entry.generation, True)
                tmux("respawn-pane", "-k", "-t", "%0", "--", *agent).check_returncode()
                self.assertFalse(current().stop_pending)
                self.assertEqual(agent_tmux.end_session(*args, old), 1)
                new = ":".join(agent_tmux.agent_pane(entry.id, entry.tool))
                self.assertNotEqual(old, new)
                tmux("set-option", "-t", entry.id, agent_tmux.STOP_PENDING, new).check_returncode()
                self.assertEqual(agent_tmux.end_session(*args, old), 1)
                self.assertEqual(current().pending_token, new)
                self.assertEqual(agent_tmux.end_session(*args, new), 0)
                self.assertNotEqual(tmux("has-session", "-t", entry.id).returncode, 0)
            finally:
                tmux("kill-server")

    @unittest.skipUnless(shutil.which("tmux"), "requires a private tmux server")
    def test_tmux_pane_identity_after_first_interrupt(self):
        for action in ("move", "move-sole", "respawn", "exit-split", "exit-session"):
            with self.subTest(action=action):
                self._replace_agent_pane(action)

    def _replace_agent_pane(self, action):
        # Never connect to the user's agent server or load the user's tmux configuration.
        socket_path = self.home / (action + ".sock")
        (self.home / "ready").unlink(missing_ok=True)
        (self.home / "interrupts").unlink(missing_ok=True)
        if action.startswith("exit-"):
            (self.home / "exit").touch()
        server = ["tmux", "-f", "/dev/null", "-S", str(socket_path)]
        tmux = agent_tmux.tmux
        with patch.object(agent_tmux, "TMUX", server), patch.object(agent_tmux, "notify") as notify, \
                patch.dict(os.environ, SHELL="/bin/sh"):
            try:
                agent = """import signal, time
from pathlib import Path
def interrupted(*args):
    with open("interrupts", "a") as out:
        out.write("x")
    if Path("exit").exists():
        raise SystemExit
signal.signal(signal.SIGINT, interrupted)
Path("ready").touch()
time.sleep(15)
"""
                tmux("new-session", "-d", "-c", str(self.home), "-s", "codex-demo",
                     "--", sys.executable, "-c", agent).check_returncode()
                for _ in range(100):
                    if (self.home / "ready").exists():
                        break
                    time.sleep(.02)
                self.assertTrue((self.home / "ready").exists())
                tmux("new-session", "-d", "-s", "other", "--", "sleep", "15").check_returncode()
                if action not in ("exit-session", "move-sole"):
                    tmux("split-window", "-t", "$0", "-d", "--", "sleep", "15").check_returncode()
                entries = agent_tmux.parse_sessions(agent_tmux.list_sessions().stdout)
                entry = next(s for s in entries[str(self.home)] if s.name == "codex-demo")
                results = []
                pane = agent_tmux.agent_pane(entry.id, Path(sys.executable).name)
                self.assertIsNotNone(pane)

                def move_after_first(*args):
                    result = tmux(*args)
                    if args[0] == "if-shell":
                        results.append(result.returncode)
                        if len(results) == 1:
                            for _ in range(100):
                                if (self.home / "interrupts").exists():
                                    break
                                time.sleep(.01)
                            if action.startswith("move"):
                                tmux("move-pane", "-s", "%0", "-t", "$1").check_returncode()
                            elif action == "respawn":
                                tmux("respawn-pane", "-k", "-t", "%0", "--", "sleep", "15").check_returncode()
                    return result

                with patch.object(agent_tmux, "tmux", side_effect=move_after_first), \
                        patch.object(agent_tmux, "agent_pane", return_value=pane):
                    rc = agent_tmux.end_session(self.home, entry.id, entry.name, entry.generation, False)
                self.assertEqual((self.home / "interrupts").read_text(), "x")
                if action.startswith("exit-"):
                    self.assertEqual(rc, 0)
                    notify.assert_not_called()
                    sessions = agent_tmux.parse_sessions(agent_tmux.list_sessions().stdout)
                    remaining = [entry for entries in sessions.values() for entry in entries if entry.id == "$0"]
                    self.assertEqual(len(remaining), int(action == "exit-split"))
                    self.assertFalse(any(entry.stop_pending for entry in remaining))
                    return
                self.assertEqual(rc, 1)
                self.assertEqual(results, [0, 1])
                self.assertEqual(tmux("display-message", "-t", "%0", "-p", "#{session_id}").stdout.strip(),
                                 "$1" if action.startswith("move") else "$0")
            finally:
                tmux("kill-server")

    def test_project_path_is_literal_in_tmux(self):
        project = "/tmp/Project #{pid} #(echo test) $USER"
        listing = SimpleNamespace(returncode=0, stdout="")
        with patch.object(agent_tmux, "in_agent_server", return_value=False), \
                patch.object(agent_tmux, "list_sessions", return_value=listing), \
                patch("shutil.which", side_effect=lambda n: "/bin/" + n), \
                patch("os.getcwd", return_value=project), patch("os.execvp"), \
                patch.object(subprocess, "run", return_value=listing) as run:
            agent_tmux.run_in_tmux("codex", ["codex"])
            argv = run.call_args_list[0].args[0]
            self.assertEqual(argv[argv.index("-c") + 1], "/tmp/Project ##{pid} ##(echo test) $USER")

    def test_live_sessions_follow_project_privacy_and_stale_paths(self):
        launcher = load_launcher()
        live = agent_tmux.Session(100, "codex-demo", False, "Work", "$4", "55:999", False)
        project = launcher.PROJECTS / "demo"
        hidden = launcher.PROJECTS / "keys" / "work"
        for folder in (project, hidden):
            folder.mkdir(parents=True)
        sessions = {str(project): [live, live._replace(name="shell-demo")], str(hidden): [live]}
        with patch.object(launcher, "agent_sessions", return_value=sessions), patch.object(launcher, "launch") as launch:
            self.assertEqual([row[3] for row in launcher.live_agents()], [live])
            project.rmdir()
            project.symlink_to(hidden)
            self.assertIsNone(launcher.agent_directory("demo"))
            with self.assertRaises(ValueError):
                launcher.run_session("demo", live, "end")
            launch.assert_not_called()

    def test_shelf_sources_public_filtering_and_recheck(self):
        view = self.home / "run/oninix-desktop/shelf/view.json"
        history = self.home / "state/oninix/shelf/history.json"
        for path in (view, history):
            path.parent.mkdir(parents=True)
        doc = self.home / "report.txt"
        doc.write_text("public")
        item = dict(id="live", name=doc.name, path=str(doc), sensitive=False, pinned=True)
        view.write_text(json.dumps({"items": [
            item,
            dict(item, id="secret", sensitive=True),
            dict(item, id="expired", expires=1),
            dict(item, id="--bad-flag"),
        ]}))
        history.write_text(json.dumps([
            item,
            dict(item, id="old", path=None, saved_to=[str(doc)]),
            dict(item, id="gone", path=str(self.home / "gone.txt")),
        ]))
        self.assertEqual(list(sources.shelf()), [
            ("report.txt", "Copy from Shelf · pinned", "live", None),
            ("report.txt", "Earlier · Put back on Shelf", "history:old", None),
        ])
        with patch("shutil.which", side_effect=lambda n, **_: f"/bin/{n}"), \
                patch.object(subprocess, "run") as run, patch.object(subprocess, "Popen") as popen:
            sources.open_shelf("live")
            self.assertEqual(run.call_args.args[0][1:], ["copy", "live"])
            sources.open_shelf("live", "open")
            self.assertEqual(popen.call_args.args[0], ["/bin/xdg-open", str(doc)])
            sources.open_shelf("history:old")
            self.assertEqual(run.call_args.args[0][1:], ["readd", "old"])
            with self.assertRaises(ValueError):
                sources.open_shelf("history:old", "open")

        # Opening a live remote path must not probe or launch it.
        with patch.object(sources, "is_remote_path", return_value=True), \
                patch.object(Path, "is_file", side_effect=AssertionError("unexpected stat")), self.assertRaises(ValueError):
            sources.open_shelf("live", "open")

        # Remote history entries are never stat'd
        view.write_text('{"items": []}')
        history.write_text(json.dumps([dict(item, id="remote")]))
        with patch.object(shelf_mod, "is_remote_path", return_value=True), \
                patch.object(Path, "is_file", side_effect=AssertionError("unexpected stat")):
            self.assertEqual(list(sources.shelf())[0][2], "history:remote")

    def test_bad_history_path_keeps_live_and_reusable_shelf_items(self):
        snapshot = self.home / "run/oninix-desktop/shelf/view.json"
        history = self.home / "state/oninix/shelf/history.json"
        for file in (snapshot, history):
            file.parent.mkdir(parents=True)
        live = dict(id="live", name="report.txt", sensitive=False)
        snapshot.write_text(json.dumps({"items": [live]}))
        bad = str(self.home / "private.txt")
        good = str(self.home / "saved.txt")
        history.write_text(json.dumps([dict(live, id="bad", path=bad), dict(live, id="saved", path=bad, saved_to=[good])]))
        with patch.object(Path, "is_file", side_effect=[PermissionError(), PermissionError(), True]):
            self.assertEqual([row[2] for row in sources.shelf()], ["live", "history:saved"])

    def test_narrow_path_resolves_direct_and_nested_executables_and_dnd(self):
        launcher = load_launcher()
        tools = self.home / ".local/bin"
        tools.mkdir(parents=True)
        for name in ("kitty", "oninix-desktop", "oninix-notify", "oninix-doctor", "pavucontrol", "folio",
                     "xdg-open", "oninix-shelf"):
            (tools / name).touch(mode=0o700)
        with patch.dict(os.environ, PATH=""), patch.object(subprocess, "Popen") as start, \
                patch("oninix_notify.modes", return_value=["do-not-disturb"]) as modes:
            self.assertNotIn("[off]", launcher.workstation_actions(probe=False)["dnd"][0])
            modes.assert_not_called()
            self.assertIn("[ON]", launcher.workstation_actions()["dnd"][0])
            launcher.run_action("mixer")
            self.assertEqual(start.call_args.args[0], [str(tools / "pavucontrol")])
            launcher.run_action("doctor")
            self.assertEqual(start.call_args.args[0], [str(tools / "kitty"), "--hold", "-e", str(tools / "oninix-doctor")])
            docs = self.home / "Documents"
            docs.mkdir()
            doc = docs / "fixture.txt"
            doc.touch()
            session = commands.Session(launcher)
            session.dispatch(dict(op="query", kind="files", text="fixture", serial=1))
            session.dispatch(dict(op="open", serial=1, index=0, action="reveal"))
            self.assertEqual(start.call_args.args[0], [str(tools / "folio"), "--", str(docs)])
            session.dispatch(dict(op="open", serial=1, index=0))
            self.assertEqual(start.call_args.args[0], [str(tools / "xdg-open"), str(doc)])
            view = self.home / "run/oninix-desktop/shelf/view.json"
            view.parent.mkdir(parents=True)
            view.write_text(json.dumps({"items": [dict(id="live", name="fixture.txt", path=str(doc), sensitive=False)]}))
            session.dispatch(dict(op="query", kind="shelf", text="", serial=2))
            with patch.object(subprocess, "run") as copy:
                session.dispatch(dict(op="open", serial=2, index=0))
                self.assertEqual(copy.call_args.args[0], [str(tools / "oninix-shelf"), "copy", "live"])
            start.side_effect = FileNotFoundError(2, "gone", str(tools / "xdg-open"))
            missing = session.dispatch(dict(op="open", serial=2, index=0, action="open"))
            self.assertEqual(missing["missingTool"], "File opener (xdg-open)")

    def test_actions_confirmation_and_notes_fallback_without_obsidian(self):
        launcher = load_launcher()
        vault = self.home / "Vault"
        vault.mkdir()
        note = vault / "Guide.md"
        note.write_text("# Guide\n")
        session = commands.Session(launcher)
        launched = []
        with patch.object(launcher, "resolve_executable", side_effect=lambda n: f"/bin/{n}" if n in ("oninix-panel-restart", "xdg-open") else None), \
                patch.object(launcher, "launch", side_effect=launched.append):
            actions = session.dispatch(dict(op="query", serial=1, kind="actions", text="restart"))["rows"]
            self.assertEqual(len(actions), 1)
            confirm = session.dispatch(dict(op="open", serial=1, index=0))
            self.assertIn("Restart the desktop panel?", confirm["confirm"])
            self.assertFalse(launched)
            session.dispatch(dict(op="confirm", serial=1, index=0))
            self.assertEqual(launched.pop(), ["/bin/oninix-panel-restart"])

            with patch.object(commands, "notes_roots", return_value=[vault]):
                notes = session.dispatch(dict(op="query", serial=2, kind="notes", text="Guide"))["rows"]
                self.assertEqual([r["title"] for r in notes], ["Guide"])
                session.dispatch(dict(op="open", serial=2, index=0))
                self.assertEqual(launched.pop(), ["/bin/xdg-open", str(note)])

    def test_picker_handles_missing_dependencies_and_valid_roundtrip(self):
        runtime = self.home / "run"
        runtime.mkdir(mode=0o700)
        with patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(OSError, "Command Palette unavailable"):
                picker.choose("Title", ["One", "Two"])

        # Round-trip choose over local socket
        def fake_run(cmd, **_kw):
            if "show" in cmd:
                return SimpleNamespace(returncode=0, stdout=f"{os.getpid()}\n".encode())
            ticket = cmd[-1]

            def client():
                sock = socket.socket(socket.AF_UNIX)
                sock.connect(str(runtime / ticket / "pick"))
                with sock:
                    payload = json.loads(sock.makefile("rb").readline())
                    assert payload["title"] == "Pick"
                    sock.sendall(b"1\n")

            threading.Thread(target=client, daemon=True).start()
            return SimpleNamespace(returncode=0, stdout=b"true\n")

        with patch("shutil.which", side_effect=lambda n, **_: f"/bin/{n}"), \
                patch.object(subprocess, "run", side_effect=fake_run):
            self.assertEqual(picker.choose("Pick", ["First", "Second"]), 1)

        tools = self.home / "tools"
        tools.mkdir()
        for name in ("systemctl", "oninix-shell"):
            (tools / name).touch(mode=0o700)
        env = dict(PATH=str(tools), XDG_RUNTIME_DIR=str(runtime))
        with patch.dict(os.environ, PATH="", XDG_RUNTIME_DIR="/missing"), \
                patch.object(subprocess, "run", side_effect=fake_run) as execute:
            self.assertEqual(picker._request("Pick", ["First", "Second"], "", env=env), 1)
            self.assertEqual(execute.call_args.args[0][0], str(tools / "oninix-shell"))

    def test_rofi_removed_and_no_private_references(self):
        self.assertFalse((DESKTOP / "hypr/launcher.rasi").exists())
        self.assertFalse((DESKTOP / "themes/templates/rofi.tpl").exists())
        for path in (
            DESKTOP / "hypr/rules.lua",
            DESKTOP / "bin/oninix-launcher",
            DESKTOP / "bin/oninix-cheatsheet-helper",
            DESKTOP / "lib/oninix_shelf.py",
            ROOT / "nix/modules/desktop.nix",
            ROOT / "nix/layer/package.nix",
        ):
            text = path.read_text()
            self.assertIsNone(re.search(r"\brofi\b", text, re.I), str(path))

        binds = (DESKTOP / "hypr/binds.lua").read_text()
        self.assertIn('bind("SUPER + space", hl.dsp.exec_cmd("oninix-launcher")', binds)
        self.assertIn('bind("SUPER + K", hl.dsp.exec_cmd("oninix-launcher")', binds)

        layer = (ROOT / "nix/layer/package.nix").read_text()
        for tool in ("tmux", "xdg-utils"):
            self.assertIn(tool, layer.split())
        private_tokens = ("/home/", "station-launcher", "station-context", "STATION_", "op://")
        for path in (
            DESKTOP / "bin/oninix-launcher",
            DESKTOP / "lib/oninix_commands.py",
            DESKTOP / "lib/oninix_agent_tmux.py",
            DESKTOP / "lib/oninix_palette_sources.py",
            DESKTOP / "lib/oninix_picker.py",
            QUICKSHELL / "bar/CommandPalette.qml",
            QUICKSHELL / "bar/CommandCategories.qml",
            QUICKSHELL / "bar/CommandLogic.js",
            QUICKSHELL / "bar/CommandPicker.qml",
        ):
            text = path.read_text()
            for token in private_tokens:
                self.assertNotIn(token, text, f"{path} leaked private reference {token}")


class CommandPaletteQmlOffscreenTest(unittest.TestCase):
    def test_sidebar_drag_compact_mode_and_tab_query_preservation(self):
        # The source shebang uses /usr/bin/env until patchShebangs runs at
        # install time. Use the test interpreter to run the real worker here.
        helper = f"""#!{sys.executable}
import runpy
runpy.run_path({str(BIN / 'oninix-launcher')!r}, run_name="__main__")
"""

        def prepare(source, _bin_dir):
            docs = source.parent / "Documents"
            docs.mkdir()
            for name in ("Fixture A.pdf", "Fixture B.pdf"):
                (docs / name).write_text("fixture")

        output = run_offscreen_qml(self, """import QtQuick
import QtTest
import Quickshell
import "bar"

ShellRoot {
    TestCase { id: pointer; when: false }
    FloatingWindow {
        implicitWidth: 928; implicitHeight: 540
        Loader {
            id: loader
            anchors.fill: parent
            sourceComponent: CommandPalette {}
        }
    }
    Timer {
        running: true; interval: 220
        onTriggered: {
            const palette = loader.item
            const tabs = pointer.findChild(palette, "category-apps").parent
            const apps = pointer.findChild(tabs, "category-apps")
            const files = pointer.findChild(tabs, "category-files")
            const actions = pointer.findChild(tabs, "category-actions")
            pointer.mouseClick(files, files.width / 2, files.height / 2)
            console.log("Click", palette.scope)
            palette.searchText = "fixture"
            for (let i = 0; i < 40 && palette.rows.length < 2; i++) pointer.wait(30)
            console.log("FileResults", palette.rows.length, palette.online)
            palette.move(1)
            const selected = palette.selection?.key
            pointer.mousePress(apps, apps.width / 2, apps.height / 2)
            pointer.mouseMove(actions, actions.width / 2, actions.height / 2, 20, Qt.LeftButton)
            console.log("Drag", tabs.dragging, tabs.destination)
            pointer.mouseRelease(actions, actions.width / 2, actions.height / 2)
            console.log("Preserved", !!selected && selected === palette.selection?.key)
            console.log("Dropped", palette.scope, palette.scopeIndex, palette.searchText, tabs.order.join(","))
            pointer.mousePress(files, files.width / 2, files.height / 2)
            pointer.mouseMove(tabs, 5, tabs.height + 30, 20, Qt.LeftButton)
            pointer.mouseRelease(tabs, 5, tabs.height + 30)
            console.log("Outside", tabs.order.join(","))
            pointer.keyClick(Qt.Key_Tab)
            console.log("Next", palette.scope, palette.searchText)
            palette.selectSource("apps")
            pointer.keyClick(Qt.Key_Tab)
            console.log("Wrap", palette.scope)
            pointer.keyClick(Qt.Key_Backtab)
            console.log("Back", palette.scope)
            loader.active = false
            loader.active = true
            console.log("Reopened", loader.item.scope, pointer.findChild(loader.item, "category-apps").position)
            loader.anchors.fill = undefined
            loader.width = 610
            loader.height = 480
            pointer.wait(60)
            const compactTabs = pointer.findChild(loader.item, "category-all").parent
            const first = pointer.findChild(loader.item, "category-all")
            const last = pointer.findChild(loader.item, "category-apps")
            console.log("Compact", compactTabs.narrow, last.y > first.y)
            pointer.mousePress(last, last.width / 2, last.height / 2)
            pointer.mouseMove(first, first.width / 2, first.height / 2, 20, Qt.LeftButton)
            pointer.mouseRelease(first, first.width / 2, first.height / 2)
            console.log("ReorderedCompact", loader.item.scope, last.position, first.position)
            Qt.quit()
        }
    }
    Timer { running: true; interval: 6000; onTriggered: Qt.quit() }
}
""", helpers={"oninix-launcher": helper}, prepare=prepare, desktop_entries={"fixture": "Fixture app"})
        order = "all,files,windows,settings,projects,agents,meetings,shelf,notes,actions,apps"
        for check in (
            "Click files",
            "FileResults 2 true",
            "Drag 1 10",
            "Preserved true",
            "Dropped files 1 fixture " + order,
            "Outside " + order,
            "Next windows fixture",
            "Wrap all",
            "Back apps",
            "Reopened all 10",
            "Compact true true",
            "ReorderedCompact all 0 1",
        ):
            self.assertIn(check, output, output)
        self.assertNotRegex(output, r"TypeError|ReferenceError|Binding loop|Cannot assign|WARN.*CommandCategories")

    def test_loading_picker_can_be_cancelled_before_the_server_replies(self):
        server = socket.socket(socket.AF_UNIX)
        self.addCleanup(server.close)

        def prepare(source, _bin):
            ticket = source.parent / "runtime/command-01234567"
            ticket.mkdir(mode=0o700)
            server.bind(str(ticket / "pick"))
            server.listen(1)

        output = run_offscreen_qml(self, """import QtQuick
import QtTest
import Quickshell
import "bar"

ShellRoot {
    TestCase { id: keys; when: false }
    FloatingWindow {
        implicitWidth: 640; implicitHeight: 420
        CommandPicker {
            id: picker; anchors.fill: parent; ticket: "command-01234567"
            onDismiss: console.log("LoadingCancelled", !question)
        }
    }
    Timer { running: true; interval: 180; onTriggered: {
        console.log("Waiting", !picker.question, !picker.finished)
        keys.keyClick(Qt.Key_Escape)
        keys.wait(60)
        Qt.quit()
    } }
    Timer { running: true; interval: 2500; onTriggered: Qt.quit() }
}
""", prepare=prepare, desktop_entries={})
        self.assertIn("Waiting true true", output, output)
        self.assertIn("LoadingCancelled true", output, output)

    def test_hidden_engine_menu_and_deferred_close(self):
        helper = f"""#!{sys.executable}
import sys
for line in sys.stdin:
    pass
"""
        output = run_offscreen_qml(self, """import QtQuick
import QtTest
import Quickshell
import "bar"

ShellRoot {
    TestCase { id: keys; when: false }
    property int exits: 0
    FloatingWindow {
        implicitWidth: 700; implicitHeight: 500
        CommandPalette {
            id: palette; anchors.fill: parent
            onDismiss: exits++
        }
    }
    Timer {
        running: true; interval: 200
        onTriggered: {
            palette.localRows = [{kind: "projects", title: "Test", detail: "", index: 0, serial: 1, score: 0}]
            palette.engineMenu = true
            console.log("Shown", palette.showEngines, palette.engineMenu)
            palette.localRows = []
            console.log("Hidden", palette.showEngines, palette.engineMenu)
            palette.enterScope("projects")
            palette.engineMenu = true
            palette.opening = {key: "old"}
            palette.enterScope("projects")
            console.log("Cleared", palette.engineMenu, palette.opening === null)
            palette.executing = true
            keys.keyClick(Qt.Key_0, Qt.AltModifier)
            console.log("Busy", palette.engineMenu)
            palette.executing = false
            palette.back()
            palette.finish()
            console.log("Deferred", exits)
            keys.wait(60)
            console.log("Closed", exits)
            Qt.quit()
        }
    }
    Timer { running: true; interval: 2500; onTriggered: Qt.quit() }
}
""", helpers={"oninix-launcher": helper}, desktop_entries={})
        for check in ("Shown true true", "Hidden false false", "Cleared false true",
                      "Busy false", "Deferred 0", "Closed 1"):
            self.assertIn(check, output, output)

    def test_keyboard_navigation_two_similar_projects_caret_and_confirm_cancel(self):
        helper = f"""#!{sys.executable}
import json, sys
for line in sys.stdin:
    r = json.loads(line)
    if r["op"] == "query":
        if r["kind"] == "agents":
            rows = [dict(kind="agents", title="Live Oak", detail="Claude · Oak", serial=r["serial"],
                         index=0, score=0, live=True, attached=False, stopping=False, engine="claude")]
        else:
            rows = [dict(kind="projects", title=title, detail="Fixture", serial=r["serial"], index=i, score=5)
                    for i, title in enumerate(["Oak A", "Oak B"])]
        print(json.dumps(dict(serial=r["serial"], rows=rows,
                              capabilities=dict(terminal=True, code=True, emacs=False, hasAgent=True))), flush=True)
    elif r["op"] == "open" and r.get("action") == "end":
        print(json.dumps(dict(serial=r["serial"], confirm="Ask this agent to exit?")), flush=True)
    elif r["op"] == "confirm":
        print(json.dumps(dict(serial=r["serial"], done=True)), flush=True)
    else:
        correct = r["op"] == "open" and r["index"] == 1 and r.get("action") == "code"
        print(json.dumps(dict(serial=r["serial"], done=correct)), flush=True)
"""
        output = run_offscreen_qml(self, """import QtQuick
import QtTest
import Quickshell
import "bar"

ShellRoot {
    TestCase { id: keys; when: false }
    FloatingWindow {
        implicitWidth: 928; implicitHeight: 624
        CommandPalette {
            id: palette; anchors.fill: parent
            onDismiss: { console.log("Opened exact project in Code"); Qt.quit() }
        }
    }
    Timer {
        running: true; interval: 220
        onTriggered: {
            const input = keys.findChild(palette, "command-input")
            // First verify Agents confirmation defaults to Cancel and Esc/Enter cancels safely
            keys.keyClick(Qt.Key_7, Qt.ControlModifier)
            for (let i = 0; i < 40 && palette.rows.length < 1; i++) keys.wait(30)
            keys.keyClick(Qt.Key_Space, Qt.ControlModifier)
            // Select last action (End session)
            for (let i = 0; i < palette.rows.length - 1; i++) keys.keyClick(Qt.Key_Down)
            keys.keyClick(Qt.Key_Return)
            for (let i = 0; i < 40 && palette.selection?.kind !== "cancel"; i++) keys.wait(30)
            console.log("ConfirmDefault", palette.selection?.kind, palette.selection?.title)
            keys.keyClick(Qt.Key_Return)
            console.log("AfterCancel", !!palette.subview, palette.selection?.title)

            // Now test All & Projects with two similarly named projects and caret restoration
            palette.searchText = "oak"
            keys.keyClick(Qt.Key_6, Qt.ControlModifier)
            for (let i = 0; i < 40 && palette.rows.length < 2; i++) keys.wait(30)
            keys.keyClick(Qt.Key_Down)
            input.cursorPosition = 3
            keys.keyClick(Qt.Key_Left)
            console.log("Editing", palette.scope, input.cursorPosition, palette.selection?.title)
            keys.keyClick(Qt.Key_0, Qt.AltModifier)
            keys.keyClick(Qt.Key_3)
            console.log("Engine", palette.engineIndex)
            keys.keyClick(Qt.Key_0, Qt.AltModifier)
            keys.keyClick(Qt.Key_Down)
            keys.keyClick(Qt.Key_Escape)
            console.log("EngineCancel", palette.engineIndex)
            keys.keyClick(Qt.Key_0, Qt.AltModifier)
            keys.keyClick(Qt.Key_Up)
            keys.keyClick(Qt.Key_Return)
            console.log("EngineSelect", palette.engineIndex, palette.selection?.title, palette.executing)
            keys.keyClick(Qt.Key_Space, Qt.ControlModifier)
            console.log("Actions", palette.pickingAction, palette.rows.some(r => r.action === "emacs"), palette.selection?.title)
            keys.keyClick(Qt.Key_Escape)
            console.log("Returned", palette.searchText, palette.selection?.title, input.cursorPosition)
            keys.keyClick(Qt.Key_Return, Qt.AltModifier)
            keys.keyClick(Qt.Key_2)
        }
    }
    Timer { running: true; interval: 6000; onTriggered: Qt.quit() }
}
""", helpers={"oninix-launcher": helper}, desktop_entries={})
        for check in (
            "ConfirmDefault cancel Cancel",
            "AfterCancel false Live Oak",
            "Editing projects 2 Oak B",
            "Engine 3",
            "EngineCancel 3",
            "EngineSelect 2 Oak B false",
            "Actions true false Terminal",
            "Returned oak Oak B 2",
            "Opened exact project in Code",
        ):
            self.assertIn(check, output, output)
        self.assertNotRegex(output, r"TypeError|ReferenceError|Binding loop|Cannot assign|WARN.*CommandPalette")

    def test_missing_tool_error_large_packets_and_broken_worker(self):
        helper = f"""#!{sys.executable}
import json, sys
sys.path.insert(0, {str(DESKTOP / 'lib')!r})
from oninix_commands import packets
for line in sys.stdin:
    request = json.loads(line)
    if request['op'] == 'open':
        print(json.dumps(dict(error=True, missingTool='VS Code', serial=request['serial'])), flush=True)
    elif request['text'] == 'broken':
        print('malformed reply', flush=True)
    else:
        rows = [dict(kind='projects', title='Project ' + str(i), detail='Detail ' + str(i),
                     index=i, serial=request['serial'], score=i) for i in range(20)]
        for reply in packets(dict(rows=rows, serial=request['serial'])):
            print(json.dumps(reply), flush=True)
"""
        output = run_offscreen_qml(self, """import QtQuick
import Quickshell
import "bar"

ShellRoot {
    property int step: 0
    FloatingWindow {
        implicitWidth: 640; implicitHeight: 500
        CommandPalette {
            id: palette; anchors.fill: parent
            onLocalRowsChanged: if (localRows.length && localRows.length !== 20) console.log("PartialResults")
            onDismiss: console.log("UnexpectedDismiss")
        }
    }
    Timer {
        interval: 50; repeat: true; running: true
        onTriggered: {
            if (step === 0 && palette.online) {
                palette.selectSource("projects")
                palette.searchText = "project"
                step++
            } else if (step === 1 && palette.localRows.length === 20 && !palette.pending) {
                console.log("Loaded", palette.rows.length, palette.rows[19].index)
                palette.shortcut("code")
                step++
            } else if (step === 2 && palette.error) {
                console.log("MissingTool", palette.error)
                palette.searchText = "broken"
                step++
            } else if (step === 3 && palette.unavailable) {
                palette.searchText = "other"
                console.log("Stopped", palette.pending, palette.executing, palette.queued, palette.localRows.length)
                Qt.quit()
            }
        }
    }
    Timer { running: true; interval: 6000; onTriggered: { console.log("Timeout", step, palette.error); Qt.quit() } }
}
""", helpers={"oninix-launcher": helper}, desktop_entries={})
        self.assertIn("Loaded 20 19", output, output)
        self.assertIn("MissingTool VS Code is not installed on this device.", output, output)
        self.assertIn("Stopped false false false 0", output, output)
        self.assertNotRegex(output, r"UnexpectedDismiss|PartialResults|TypeError|ReferenceError|Binding loop|WARN.*CommandPalette")


if __name__ == "__main__":
    unittest.main()

import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "desktop/bin/oninix-frametimes"
SPEC = importlib.util.spec_from_loader("oninix_frametimes", importlib.machinery.SourceFileLoader(
    "oninix_frametimes", str(SCRIPT)))
frametimes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(frametimes)

CSV = """v1
0.8.4
---------------------SYSTEM INFO---------------------
os,cpu,gpu,ram,kernel,driver,cpuscheduler
Steam Runtime 4,CPU,NVIDIA GeForce RTX 5080,129483124,7.3.6,610.48,performance
--------------------FRAME METRICS--------------------
fps,frametime,cpu_load,cpu_power,gpu_load,cpu_temp,gpu_temp,gpu_core_clock,gpu_mem_clock,gpu_vram_used,gpu_power,ram_used,swap_used,process_rss,cpu_mhz,elapsed
100,10,24,0,95,61,55,0,0,10,319,14,0,0,5494,10000000
50,20,24,0,95,61,55,0,0,10,319,14,0,0,5494,30000000
10,100,24,0,95,61,55,0,0,10,319,14,0,0,5494,130000000
0,nan,24,0,95,61,55,0,0,10,319,14,0,0,5494,140000000
0,0,24,0,95,61,55,0,0,10,319,14,0,0,5494,150000000
0,200
"""

class FrametimeTest(unittest.TestCase):
    def setUp(self):
        self.state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.state / "oninix/frametimes"
        self.root.mkdir(parents=True)

    def cli(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPT), *arguments],
                              env=dict(os.environ, XDG_STATE_HOME=str(self.state)),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=5)

    def fixture(self, relative, csv=CSV):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(csv)
        return path

    def test_reads_versioned_frame_data_and_ignores_incomplete_rows(self):
        path = self.fixture("Game_2026-11-14_14-00-00.csv")
        result = frametimes.read_log(self.root, path.name)
        self.assertEqual(result["game"], "Game")
        self.assertEqual(result["nvidia_driver"], "610.48")
        self.assertIsNone(result["scx_mode"])
        metrics = result["metrics"]
        self.assertEqual(metrics["samples"], 3)
        self.assertAlmostEqual(metrics["avg_fps"], 3000 / 130)
        self.assertEqual(metrics["low_1_fps"], 10)
        self.assertEqual(metrics["low_0_1_fps"], 10)
        self.assertEqual(metrics["p99_ms"], 100)
        self.assertEqual(metrics["stutters"], 1)

    def test_low_tails_and_p99_use_distinct_order_statistics(self):
        result = frametimes.metrics([10] * 990 + [20] * 9 + [100])
        self.assertAlmostEqual(result["low_1_fps"], 1000 / 28)
        self.assertEqual(result["low_0_1_fps"], 10)
        self.assertEqual(result["p99_ms"], 10)
        self.assertEqual(result["stutters"], 1)

    def test_fast_sessions_count_stalls_and_compare_by_frame_count(self):
        frames = [7, 8] * 498 + [17, 18, 35, 35]
        short = frametimes.metrics(frames)
        long = frametimes.metrics(frames * 3)
        self.assertEqual(short["stutters"], 2)
        self.assertEqual(long["stutters"], 6)
        self.assertEqual(short["stutters_per_1000_frames"], 2.0)
        result = frametimes.compare({"game": "Game", "metrics": short},
                                    {"game": "Game", "metrics": long})
        self.assertEqual(result["delta"]["stutters_per_1000_frames"], 0.0)
        self.assertNotIn("stutters", result["delta"])

    def test_list_and_compare_two_sessions_of_the_same_game(self):
        a = self.fixture("before/Game_2026-11-14_14-00-00.csv")
        b = self.fixture("after/Game_2026-11-15_14-00-00.csv", "fps,frametime\n100,10\n100,10\n100,10\n")
        self.fixture("Game_2026-11-14_14-00-00_summary.csv", "Average FPS\n10\n")
        for path, mode in ((a, "auto"), (b, "gaming")):
            (path.parent / "session.json").write_text(json.dumps({"game": "A Game", "scx_mode": mode}))
        listed = self.cli("list", "a game", "--json")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(len(json.loads(listed.stdout)), 2)
        result = self.cli("compare", str(a.relative_to(self.root)), str(b.relative_to(self.root)), "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        comparison = json.loads(result.stdout)
        self.assertEqual(comparison["a"]["scx_mode"], "auto")
        self.assertEqual(comparison["b"]["scx_mode"], "gaming")
        self.assertAlmostEqual(comparison["delta"]["stutters_per_1000_frames"], -1000 / 3)
        self.assertEqual(comparison["delta"]["p99_ms"], -90)
        other = self.fixture("AnotherGame_2026-11-14_14-00-00.csv")
        mismatch = self.cli("compare", str(a), str(other))
        self.assertNotEqual(mismatch.returncode, 0)
        self.assertIn("same game", mismatch.stderr)

    def test_summary_and_log_without_usable_data_are_rejected(self):
        summary = self.fixture("Game_2026-11-14_14-00-00_summary.csv", "Average FPS\n10\n")
        invalid = self.fixture("bad.csv", "fps,frametime\n0,inf\n")
        self.assertNotEqual(self.cli("show", str(summary)).returncode, 0)
        self.assertIn("no valid", self.cli("show", str(invalid)).stderr)

    def test_run_keeps_hud_settings_and_scopes_environment_to_child(self):
        with patch.dict(os.environ, {
            "XDG_STATE_HOME": str(self.state),
            "MANGOHUD_CONFIG": "toggle_logging=F8,autostart_log=2",
            "ONINIX_SYSTEM_COMMIT": "abc123",
            "ONINIX_NVIDIA_DRIVER": "610.48",
            "ONINIX_SCX_MODE": "scx_lavd/gaming",
        }):
            result = self.cli("run", "The Game", "--", sys.executable, "-c",
                              'import os; print(os.environ["MANGOHUD_CONFIG"])')
            self.assertEqual(os.environ["MANGOHUD_CONFIG"], "toggle_logging=F8,autostart_log=2")
        self.assertEqual(result.returncode, 0, result.stderr)
        session, = self.root.glob("*/session.json")
        settings = dict(setting.split("=", 1) for setting in result.stdout.strip().split(","))
        self.assertEqual(settings["toggle_logging"], "F8")
        self.assertEqual(settings["output_folder"], str(session.parent))
        self.assertEqual(settings["read_cfg"], "1")
        self.assertEqual(settings["log_interval"], "0")
        self.assertEqual(settings["autostart_log"], "0")
        self.assertEqual(settings["upload_logs"], "0")
        metadata = json.loads(session.read_text())
        self.assertEqual(metadata["game"], "The Game")
        self.assertEqual(metadata["system_commit"], "abc123")
        self.assertEqual(metadata["nvidia_driver"], "610.48")
        self.assertEqual(metadata["scx_mode"], "scx_lavd/gaming")
        self.assertEqual(self.cli("list", "--json").stdout.strip(), "[]")

    def test_run_execs_original_command_when_log_path_is_blocked(self):
        self.root.rmdir()
        self.root.touch()
        with patch.dict(os.environ, {"MANGOHUD_CONFIG": "toggle_logging=F8"}):
            result = self.cli("run", "Game", "--", sys.executable, "-c",
                              'import json, os, sys; print(json.dumps([sys.argv[1:], '
                              'os.environ["MANGOHUD_CONFIG"]]))', "--game-arg", "with spaces")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout),
                         [["--game-arg", "with spaces"], "toggle_logging=F8"])

    def test_run_uses_unmodified_environment_when_metadata_write_fails(self):
        environment = {
            "XDG_STATE_HOME": str(self.state),
            "MANGOHUD_CONFIG": "toggle_logging=F8",
            "ONINIX_SYSTEM_COMMIT": "abc123",
            "ONINIX_NVIDIA_DRIVER": "610.48",
            "ONINIX_SCX_MODE": "auto",
        }
        command = ["game", "--game-arg"]
        with patch.dict(os.environ, environment, clear=True), \
             patch.object(sys, "argv", [str(SCRIPT), "run", "Game", "--", *command]), \
             patch.object(Path, "write_text", side_effect=OSError("disk full")), \
             patch.object(os, "execvp") as fallback, patch.object(os, "execvpe") as instrumented:
            frametimes.main()
            self.assertEqual(dict(os.environ), environment)
        fallback.assert_called_once_with(command[0], command)
        instrumented.assert_not_called()

if __name__ == "__main__":
    unittest.main()

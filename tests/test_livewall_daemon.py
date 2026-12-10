from pathlib import Path
import select
import sys
import time
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop/lib'))
from oninix_livewall import config as wall_config
from oninix_livewall import daemon as wall_daemon
from oninix_livewall import frames as wall_frames
from oninix_livewall import gpu as wall_gpu
from oninix_livewall import library as wall_library
from oninix_livewall import overlay as wall_overlay
from oninix_livewall import renderer as wall_renderer
from oninix_livewall import session as wall_session
from oninix_livewall import state as wall_state
from oninix_livewall import status as wall_status
import oninix_wallpaper

class FakeRenderer:
    instances = []
    fail_start = False
    pause_ok = True
    clock = staticmethod(lambda: 0.0)

    def __init__(self, item, output, placement=None, properties=(), frame=None):
        self.item, self.output = item, output
        self.placement, self.properties = placement, list(properties)
        self.paused, self.running, self.stopped = False, False, False
        self.pauses = []
        self.size = None
        self.unloaded = False
        self.frame = frame
        self.started_at, self.ran, self.settled = 0.0, 0.0, False
        self.surface_at = 0.0
        self.paused_at = 0.0
        self.frame_play = 0.0
        self.proc = type('P', (), {'pid': 4242})()
        FakeRenderer.instances.append(self)

    def start(self):
        if FakeRenderer.fail_start:
            raise OSError('exec failed')
        if wall_gpu.llm_active():
            raise wall_state.NoVram('The local LLM is using the GPU')
        if self.item['type'] != 'video' and not wall_gpu.vram_allows_start():
            raise wall_state.NoVram('Waiting for GPU memory')
        if self.item['type'] != 'video' and wall_session.screen_locked():
            raise wall_state.Deferred('Lock began')
        self.waiting_vram = False
        self.running = True
        self.started_at, self.ran, self.settled = time.monotonic(), 0.0, False
        self.surface_at = FakeRenderer.clock()

    def alive(self):
        return self.running or self.unloaded

    def configure(self, placement, properties):
        self.placement, self.properties = placement, list(properties)

    def pause(self, value):
        self.pauses.append(value)
        if not FakeRenderer.pause_ok:
            return False
        if value == self.paused:
            return True
        if not value and self.unloaded:
            try:
                self.start()
            except wall_state.NoVram:
                self.waiting_vram = True
                return False
            self.unloaded = False
        self.paused = value
        self.paused_at = time.monotonic() if value else 0.0
        return True

    def unload(self):
        self.unloads = getattr(self, 'unloads', 0) + 1
        self.running, self.unloaded, self.paused = False, True, True

    def stop(self):
        self.running, self.stopped = False, True

    def yield_gpu(self):
        self.stop()
        self.unloaded, self.paused, self.waiting_vram = True, True, True

ITEM = {'id': '7', 'type': 'video', 'supported': True, 'reason': '', 'path': '/w/7', 'file': '/w/7/a.mp4', 'preview': ''}

class Daemon(unittest.TestCase):
    def setUp(self):
        FakeRenderer.instances, FakeRenderer.fail_start, FakeRenderer.pause_ok = [], False, True
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = {'mode': 'live', 'item': '7', 'placement': {}, 'properties': {}, 'broken': []}
        self.game, self.reason, self.stamp, self.mapped = False, '', 1.0, True
        self.wallpapers = []
        self.shown = None
        self.surface = None
        self.now = 0
        FakeRenderer.clock = staticmethod(lambda: self.now)
        self.statuses = []
        self.still = Path(tmp.name) / 'still.png'
        self.gpu_free = None
        self.llm = False
        wall_daemon.STILL_FAILED.clear()
        wall_daemon.CURRENT_RENDERER[0] = None

        def show_image(output, path):
            if not path:
                return False
            self.wallpapers.append(str(path))
            self.shown = str(path)
            return True
        stat = type('S', (), {})
        patches = [
            patch.object(wall_session, 'session_env', return_value=True),
            patch.object(wall_session, 'hypr_events', side_effect=lambda: self.socket),
            patch.object(select, 'select', side_effect=self.select),
            patch.object(wall_status, 'main_output', return_value='DP-3'),
            patch.object(wall_config, 'read_config', side_effect=lambda: dict(self.config)),
            patch.object(wall_state, 'CONFIG', type('C', (), {'stat': lambda _: setattr(stat, 'st_mtime', self.stamp) or stat})()),
            patch.object(wall_library, 'find_item', side_effect=lambda i: dict(ITEM) if i == '7' else None),
            patch.object(wall_session, 'game_mode', side_effect=lambda: self.game),
            patch.object(wall_renderer, 'Renderer', FakeRenderer),
            patch.object(wall_frames, 'show_image', side_effect=show_image),
            patch.object(wall_frames, 'surface_recreated',
                         side_effect=lambda output, since: self.surface is not None and self.surface > since),
            patch.object(wall_frames, 'forget_image'),
            patch.object(wall_state, 'CACHE', Path(tmp.name) / 'cache'),
            patch.object(wall_frames, 'image_shown', side_effect=lambda output: self.shown),
            patch.object(wall_frames, 'static_wallpaper', return_value='/static.png'),
            patch.object(wall_frames, 'still_frame', side_effect=lambda *a: self.still),
            patch.object(wall_session, 'pause_reason', side_effect=lambda *a: self.reason),
            patch.object(wall_session, 'hypr', return_value=[]),
            patch.object(wall_session, 'screen_locked', return_value=False),
            patch.object(wall_session, 'renderer_mapped', side_effect=lambda output, group: self.mapped),
            patch.object(wall_gpu, 'gpu_measure', side_effect=lambda: ('none', None) if self.gpu_free is None
                         else ('unknown', None) if self.gpu_free == 'fail' else ('ok', self.gpu_free)),
            patch.object(wall_gpu, 'llm_active', side_effect=lambda *a, **k: self.llm),
            patch.dict(wall_gpu.GPU, {'at': -1e9, 'status': 'unknown', 'free': None, 'hold_until': 0.0,
                                      'strikes': 0, 'last_strike': -1e9}),
            patch.object(wall_config, 'write_json', side_effect=lambda path, data, *a: self.statuses.append(data)),
            patch.object(time, 'sleep'),
            patch('builtins.print'),
        ]
        test = self

        class Socket:
            def recv(self, size):
                if not test.pending:
                    raise BlockingIOError
                test.pending = False
                return test.event_line

            def close(self):
                pass
        self.socket, self.pending = Socket(), False
        self.event_line = b'configreloaded>>\n'
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def select(self, readers, *_):
        self.now += 1
        for action in self.schedule.pop(self.now, []):
            action()
        return (readers if self.pending else []), [], []

    def event(self):
        self.pending = True

    def drive(self, ticks, schedule=None):
        self.now, self.schedule = 0, dict(schedule or {})
        wall_daemon._daemon_loop(ticks=ticks)

    def change(self, **values):
        self.config.update(values)
        self.stamp += 1

    def test_live_plays_over_its_still(self):
        self.drive(1)
        self.assertEqual(self.wallpapers, [str(self.still)])
        self.assertTrue(FakeRenderer.instances[0].running)
        self.assertEqual(self.statuses[-1]['state'], 'playing')

    def test_live_to_static_puts_the_static_wallpaper_back(self):
        self.drive(2, {2: [lambda: self.change(mode='static')]})
        self.assertTrue(FakeRenderer.instances[0].stopped)
        self.assertEqual(self.wallpapers, [str(self.still), '/static.png'])

    def test_sigterm_releases_the_live_underlay_without_touching_other_outputs(self):
        callbacks = {}
        loop = wall_daemon._daemon_loop

        def terminate_after_a_tick(*, underlays):
            self.schedule = {}
            loop(ticks=1, underlays=underlays)
            self.assertEqual(oninix_wallpaper.shown('DP-3'), str(self.still))
            callbacks[wall_daemon.signal.SIGTERM]()

        with patch.dict('os.environ', XDG_RUNTIME_DIR=str(self.still.parent)), \
                patch.object(wall_frames, 'show_image', wraps=lambda output, path: oninix_wallpaper.set(path, output) is None), \
                patch.object(wall_frames, 'forget_image', side_effect=oninix_wallpaper.clear), \
                patch.object(wall_daemon, '_daemon_loop', side_effect=terminate_after_a_tick), \
                patch.object(wall_daemon.signal, 'signal', side_effect=callbacks.__setitem__):
            oninix_wallpaper.set('/default.png')
            oninix_wallpaper.set('/other.png', 'DP-4')
            with self.assertRaises(SystemExit) as stopped:
                wall_daemon.daemon()
            self.assertEqual(stopped.exception.code, 0)
            oninix_wallpaper.set('/next.png')
            self.assertEqual(oninix_wallpaper.shown('DP-3'), '/next.png')
            self.assertEqual(oninix_wallpaper.shown('DP-4'), '/other.png')
            self.assertTrue(FakeRenderer.instances[0].stopped)

    def test_sigterm_while_publishing_the_underlay_still_releases_it(self):
        callbacks = {}
        loop = wall_daemon._daemon_loop
        self.schedule = {}

        def terminate_after_writing(output, path):
            oninix_wallpaper.set(path, output)
            callbacks[wall_daemon.signal.SIGTERM]()

        with patch.dict('os.environ', XDG_RUNTIME_DIR=str(self.still.parent)), \
                patch.object(wall_frames, 'show_image', side_effect=terminate_after_writing), \
                patch.object(wall_frames, 'forget_image', side_effect=oninix_wallpaper.clear), \
                patch.object(wall_daemon, '_daemon_loop', side_effect=lambda **kw: loop(ticks=1, **kw)), \
                patch.object(wall_daemon.signal, 'signal', side_effect=callbacks.__setitem__):
            oninix_wallpaper.set('/default.png')
            with self.assertRaises(SystemExit):
                wall_daemon.daemon()
            self.assertEqual(oninix_wallpaper.shown('DP-3'), '/default.png')

    def test_game_mode_unloads_and_keeps_the_still(self):
        self.drive(2, {2: [lambda: setattr(self, 'game', True)]})
        self.assertTrue(FakeRenderer.instances[0].stopped)
        self.assertEqual(self.wallpapers[-1], str(self.still))
        self.assertNotIn('/static.png', self.wallpapers)
        self.assertEqual(self.statuses[-1], {'state': 'unloaded', 'reason': 'game', 'error': '', 'output': 'DP-3'})

    def test_game_mode_scene_still_is_shown_only_after_the_renderer_stops(self):
        frame = Path('/cache/frame.png')
        order = []
        original = wall_frames.show_image.side_effect
        def record(output, path):
            renderer = FakeRenderer.instances[-1] if FakeRenderer.instances else None
            order.append((str(path), bool(renderer and renderer.running)))
            return original(output, path)
        scene = dict(ITEM, type='scene', file='', preview='/w/7/preview.gif')
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene) if i == '7' else None), \
                patch.object(wall_frames, 'frame_path', return_value=frame), \
                patch.object(wall_frames, 'frame_ready', side_effect=lambda path: self.game), \
                patch.object(wall_frames, 'show_image', side_effect=record):
            self.drive(2, {2: [lambda: setattr(self, 'game', True)]})
        self.assertTrue(FakeRenderer.instances[0].stopped)
        self.assertIn((str(frame), False), order)
        self.assertNotIn((str(frame), True), order)
        self.assertEqual(self.wallpapers[-1], str(frame))

    def test_game_mode_during_the_still_prevents_the_start(self):
        def still(*a):
            self.game = True
            return self.still
        with patch.object(wall_frames, 'still_frame', side_effect=still):
            self.drive(1)
        self.assertEqual(FakeRenderer.instances, [])
        self.assertEqual(self.statuses[-1]['state'], 'unloaded')

    def test_crashed_renderer_restarts_then_backs_off(self):
        crash = lambda: setattr(FakeRenderer.instances[-1], 'running', False)
        self.drive(4, {2: [crash], 3: [crash], 4: [crash]})
        self.assertEqual(len(FakeRenderer.instances), 3)
        self.assertEqual(self.statuses[-1]['state'], 'error')
        self.assertEqual(self.wallpapers[-1], '/static.png')

    def test_failed_start_reports_and_shows_static(self):
        FakeRenderer.fail_start = True
        self.drive(1)
        self.assertEqual(self.statuses[-1]['state'], 'error')
        self.assertIn('exec failed', self.statuses[-1]['error'])
        self.assertEqual(self.wallpapers[-1], '/static.png')

    def test_new_renderer_plays_until_mapped_then_pauses(self):
        self.reason, self.mapped = 'covered', False
        clock = {'now': 100.0}
        with patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(4, {2: [lambda: clock.update(now=103.0)],
                           3: [lambda: self.__setattr__('mapped', True)]})
        self.assertEqual(FakeRenderer.instances[0].pauses[:2], [False, False])
        self.assertEqual(FakeRenderer.instances[0].pauses[-1], True)
        self.assertEqual(self.statuses[-1]['state'], 'paused')

    def test_scene_waits_for_gpu_memory_on_its_still(self):
        scene = dict(ITEM, type='scene', file='')
        self.gpu_free = 3400
        freed = lambda: setattr(self, 'gpu_free', 10000)
        clock = {'now': 100.0}
        tick = lambda: clock.update(now=clock['now'] + 3.0)
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', return_value=True), \
                patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(4, {2: [tick], 3: [tick, freed], 4: [tick]})
        states = [(st['state'], st['reason']) for st in self.statuses]
        self.assertIn(('waiting', 'gpu'), states)
        self.assertEqual(self.wallpapers, ['/cache/frame.png'])
        self.assertTrue(FakeRenderer.instances[-1].running)
        self.assertEqual(self.statuses[-1]['error'], '')

    def test_scene_dying_short_of_memory_waits_with_a_hold(self):
        scene = dict(ITEM, type='scene', file='')
        self.gpu_free = 9000
        clock = {'now': 100.0}
        step = lambda s: (lambda: clock.update(now=clock['now'] + s))
        def crash():
            FakeRenderer.instances[-1].running = False
            self.gpu_free = 700
        freed = lambda: setattr(self, 'gpu_free', 9000)
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', return_value=True), \
                patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(4, {2: [step(3), crash], 3: [step(3), freed], 4: [step(3)]})
        self.assertFalse(any(r.running for r in FakeRenderer.instances))
        self.assertEqual(self.statuses[-1]['state'], 'waiting')
        self.assertNotIn('keeps crashing', self.statuses[-1]['error'])

    def test_unknown_gpu_memory_does_not_start_blind(self):
        scene = dict(ITEM, type='scene', file='')
        self.gpu_free = 'fail'
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', return_value=True):
            self.drive(2)
        self.assertFalse(any(r.running for r in FakeRenderer.instances))
        self.assertEqual(self.statuses[-1]['state'], 'waiting')

    def test_running_scene_yields_the_gpu_holds_then_comes_back(self):
        scene = dict(ITEM, type='scene', file='')
        self.gpu_free = 9000
        clock = {'now': 100.0}
        step = lambda s: (lambda: clock.update(now=clock['now'] + s))
        low = lambda: setattr(self, 'gpu_free', 600)
        freed = lambda: setattr(self, 'gpu_free', 9000)
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', return_value=True), \
                patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(5, {2: [step(31), low], 3: [step(5), freed], 4: [step(5)], 5: [step(61)]})
        r = FakeRenderer.instances[0]
        self.assertTrue(r.running)
        self.assertEqual(len(FakeRenderer.instances), 1)
        waits = [st['state'] for st in self.statuses]
        self.assertIn('waiting', waits)
        self.assertNotIn('/static.png', self.wallpapers)

    def test_live_items_yield_to_the_local_llm_and_return_without_a_hold(self):
        for kind in ('scene', 'video'):
            with self.subTest(kind=kind):
                FakeRenderer.instances, self.statuses, self.wallpapers = [], [], []
                item = dict(ITEM, type=kind, file='' if kind == 'scene' else ITEM['file'])
                self.gpu_free, self.llm = 9000, False
                clock = {'now': 100.0}
                step = lambda s: (lambda: clock.update(now=clock['now'] + s))
                load = lambda: setattr(self, 'llm', True)
                unload = lambda: setattr(self, 'llm', False)
                with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(item)), \
                        patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                        patch.object(wall_frames, 'frame_ready', return_value=True), \
                        patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
                    self.drive(4, {2: [step(5), load], 3: [step(5), unload], 4: [step(1)]})
                r = FakeRenderer.instances[0]
                self.assertTrue(r.running)
                self.assertEqual(len(FakeRenderer.instances), 1)
                self.assertEqual(wall_gpu.GPU['strikes'], 0)
                self.assertIn('waiting', [st['state'] for st in self.statuses])
                self.assertNotIn('/static.png', self.wallpapers)

    def test_scene_waits_for_its_frame_but_not_forever(self):
        scene = dict(ITEM, type='scene', file='')
        self.reason = 'covered'
        clock = {'now': 100.0}
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', return_value=False), \
                patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            tick = lambda: clock.update(now=clock['now'] + 1.0)
            with patch('builtins.print') as log:
                self.drive(20, {n: [tick] for n in range(2, 21)})
        pauses = FakeRenderer.instances[0].pauses
        self.assertEqual(pauses[:10], [False] * 10)
        self.assertEqual(pauses[-1], True)
        self.assertTrue(any('without its frame' in str(c) for c in log.call_args_list))

    def test_lock_outranks_covered_and_skips_the_grace(self):
        self.reason, self.mapped = 'covered', False
        with patch.object(wall_session, 'screen_locked', return_value=True):
            self.drive(1)
        self.assertEqual(FakeRenderer.instances[0].pauses, [True])
        self.assertEqual(self.statuses[-1]['reason'], 'locked')

    def test_lock_outranks_gpu_wait_when_no_renderer_can_start(self):
        self.llm = True
        locked = {'value': True}
        with patch.object(wall_session, 'screen_locked', side_effect=lambda: locked['value']):
            self.drive(3, {2: [lambda: locked.update(value=False)]})
        self.assertEqual([(st['state'], st['reason']) for st in self.statuses],
                         [('paused', 'locked'), ('waiting', 'gpu')])
        self.assertFalse(any(renderer.running for renderer in FakeRenderer.instances))

    def test_locked_scene_stays_paused_after_llm_unloads(self):
        self.llm = True
        scene = dict(ITEM, type='scene', file='')
        with (patch.object(wall_library, 'find_item', return_value=scene),
              patch.object(wall_frames, 'frame_path', return_value=None),
              patch.object(wall_session, 'screen_locked', return_value=True)):
            self.drive(2, {2: [lambda: setattr(self, 'llm', False)]})
        self.assertEqual([(st['state'], st['reason']) for st in self.statuses], [('paused', 'locked')])
        self.assertFalse(any(renderer.running for renderer in FakeRenderer.instances))

    def test_settled_grace_does_not_reopen(self):
        self.reason = 'maximized'
        clock = {'now': 100.0}
        with patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(4, {2: [lambda: clock.update(now=102.0)],
                           3: [lambda: clock.update(now=103.0), lambda: setattr(self, 'mapped', None), self.event],
                           4: [lambda: clock.update(now=104.0), self.event]})
        pauses = FakeRenderer.instances[0].pauses
        self.assertEqual(pauses[-2:], [True, True])

    def test_paused_time_does_not_count_toward_the_grace(self):
        self.reason, self.mapped = 'dpms', False
        clock = {'now': 100.0}
        with patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(3, {2: [lambda: clock.update(now=120.0)],
                           3: [lambda: clock.update(now=121.0), lambda: setattr(self, 'reason', 'covered'), self.event]})
        self.assertEqual(FakeRenderer.instances[0].pauses[-1], False)

    def test_long_paused_scene_is_unloaded_and_comes_back(self):
        scene = dict(ITEM, type='scene', file='')
        self.reason = 'locked'
        clock = {'now': 100.0}
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(4, {2: [lambda: clock.update(now=200.0), self.event],
                           3: [lambda: clock.update(now=500.0), self.event],
                           4: [lambda: clock.update(now=501.0), lambda: setattr(self, 'reason', ''), self.event]})
        renderer = FakeRenderer.instances[0]
        self.assertEqual(getattr(renderer, 'unloads', 0), 1)
        self.assertTrue(renderer.running)
        self.assertEqual(self.statuses[-1]['state'], 'playing')

    def unload_at_tick_2(self, **extra):
        def unload():
            renderer = FakeRenderer.instances[0]
            renderer.item = dict(ITEM, type='scene', file='')
            renderer.running, renderer.unloaded, renderer.paused = False, True, True
            for key, value in extra.items():
                setattr(renderer, key, value)
        return unload

    def test_failed_resume_is_a_start_failure_not_a_crash(self):
        def start_fails():
            raise wall_state.Fail('Wallpaper Engine is not installed in Steam')
        self.drive(2, {2: [self.unload_at_tick_2(start=start_fails)]})
        self.assertEqual(self.statuses[-1]['state'], 'error')
        self.assertIn('not installed', self.statuses[-1]['error'])

    def test_unloaded_scene_stays_unloaded_in_game_mode(self):
        self.drive(2, {2: [self.unload_at_tick_2(), lambda: setattr(self, 'game', True)]})
        self.assertFalse(FakeRenderer.instances[0].running)

    def test_missing_frame_gets_one_start_under_covering_windows(self):
        with patch.object(wall_frames, 'frame_ready', return_value=False):
            self.drive(2, {2: [self.unload_at_tick_2(frame=Path('/cache/frame.png')),
                               lambda: setattr(self, 'reason', 'covered'), self.event]})
        renderer = FakeRenderer.instances[0]
        self.assertTrue(renderer.running)

    def test_missing_frame_retry_stays_covered_while_the_llm_is_busy(self):
        with patch.object(wall_frames, 'frame_ready', return_value=False):
            self.drive(2, {2: [self.unload_at_tick_2(frame=Path('/cache/frame.png')),
                               lambda: setattr(self, 'reason', 'covered'),
                               lambda: setattr(self, 'llm', True), self.event]})
        self.assertFalse(FakeRenderer.instances[0].running)
        self.assertEqual((self.statuses[-1]['state'], self.statuses[-1]['reason']), ('paused', 'covered'))

    def test_missing_frame_start_is_bounded_and_scene_only(self):
        with patch.object(wall_frames, 'frame_ready', return_value=False):
            self.drive(2, {2: [self.unload_at_tick_2(frame=Path('/cache/frame.png'), frame_play=15.0),
                               lambda: setattr(self, 'reason', 'covered'), self.event]})
        self.assertFalse(FakeRenderer.instances[0].running)
        FakeRenderer.instances.clear()
        web = lambda: setattr(FakeRenderer.instances[0], 'item', dict(ITEM, type='web', file=''))
        with patch.object(wall_frames, 'frame_ready', return_value=False):
            self.drive(2, {2: [self.unload_at_tick_2(frame=Path('/cache/frame.png')), web,
                               lambda: setattr(self, 'reason', 'covered'), self.event]})
        self.assertFalse(FakeRenderer.instances[0].running)

    def test_video_is_never_unloaded_for_a_long_pause(self):
        self.reason = 'locked'
        clock = {'now': 100.0}
        with patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            self.drive(3, {2: [lambda: clock.update(now=1000.0), self.event]})
        self.assertEqual(getattr(FakeRenderer.instances[0], 'unloads', 0), 0)

    def test_empty_own_frame_is_captured_from_the_screen_once(self):
        scene = dict(ITEM, type='scene', file='')
        clock = {'now': 100.0}
        tick = lambda: clock.update(now=clock['now'] + 2.0)
        done = []
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame-x.png')), \
                patch.object(wall_frames, 'frame_failed', side_effect=lambda p: not done), \
                patch.object(wall_overlay, 'overlay_capture', side_effect=lambda *a: done.append(1) or 'saved') as capture, \
                patch.object(time, 'monotonic', side_effect=lambda: clock['now']):
            wall_daemon.CAPTURE_TRIED.clear()
            self.drive(5, {n: [tick] for n in range(2, 6)})
        self.assertEqual(capture.call_count, 1)
        self.assertTrue(FakeRenderer.instances[0].stopped)
        self.assertNotEqual(self.statuses[-1]['state'], 'error')

    def test_display_off_pauses_at_once(self):
        self.reason, self.mapped = 'dpms', False
        self.drive(1)
        self.assertEqual(FakeRenderer.instances[0].pauses, [True])

    def test_covering_windows_pause_on_an_event(self):
        wall_daemon.START_GRACE = 0
        self.addCleanup(setattr, wall_daemon, 'START_GRACE', 1.0)
        self.drive(3, {2: [lambda: setattr(self, 'reason', 'covered'), self.event]})
        self.assertEqual(self.statuses[-1]['state'], 'paused')
        self.assertEqual(FakeRenderer.instances[0].pauses[-1], True)

    def test_pause_not_confirmed_is_retried(self):
        wall_daemon.START_GRACE = 0
        self.addCleanup(setattr, wall_daemon, 'START_GRACE', 1.0)
        self.reason = 'covered'
        FakeRenderer.pause_ok = False
        states = []
        self.drive(2, {2: [lambda: states.append(self.statuses[-1]['state']), lambda: setattr(FakeRenderer, 'pause_ok', True)]})
        self.assertEqual(states, ['starting'])
        self.assertEqual(self.statuses[-1]['state'], 'paused')
        self.assertEqual(FakeRenderer.instances[0].pauses[-1], True)

    def test_theme_changing_the_default_leaves_the_renderer_alone(self):
        self.drive(3, {2: [self.event]})
        self.assertEqual(self.wallpapers, [str(self.still)])
        self.assertEqual(len(FakeRenderer.instances), 1)
        self.assertTrue(FakeRenderer.instances[0].running)

    def test_another_image_on_the_output_is_put_back_at_the_next_start(self):
        self.drive(3, {2: [lambda: setattr(self, 'shown', '/other.png'), self.event]})
        self.assertEqual(self.wallpapers, [str(self.still)])
        self.assertEqual(len(FakeRenderer.instances), 1)

    def test_recreated_wallpaper_surface_restarts_the_renderer_on_top(self):
        self.drive(4, {2: [lambda: setattr(self, 'surface', self.now)]})
        self.assertEqual(len(FakeRenderer.instances), 2)
        self.assertTrue(FakeRenderer.instances[0].stopped)
        self.assertTrue(FakeRenderer.instances[1].running)
        self.assertEqual(self.wallpapers, [str(self.still)])

    def test_recreated_wallpaper_waits_for_the_display_to_wake(self):
        starts_while_off = []
        self.drive(9, {
            2: [lambda: setattr(self, 'reason', 'dpms'), self.event],
            3: [lambda: setattr(self, 'surface', self.now)],
            6: [lambda: starts_while_off.append(len(FakeRenderer.instances))],
            7: [lambda: setattr(self, 'reason', ''), self.event],
        })
        self.assertEqual(starts_while_off, [1])
        self.assertEqual(len(FakeRenderer.instances), 2)
        self.assertTrue(FakeRenderer.instances[1].running)

    def test_recreated_surface_does_not_start_an_unloaded_renderer(self):
        self.drive(4, {2: [lambda: setattr(self, 'game', True)], 3: [lambda: setattr(self, 'surface', self.now)]})
        self.assertEqual(len(FakeRenderer.instances), 1)
        self.assertEqual(self.statuses[-1]['state'], 'unloaded')

    def test_underlay_is_never_changed_under_a_running_renderer(self):
        scene = dict(ITEM, type='scene', file='')
        ready = {'now': False}
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', side_effect=lambda p: ready['now']):
            self.drive(5, {3: [lambda: ready.update(now=True), self.event], 4: [self.event]})
        self.assertEqual(self.wallpapers, ['/static.png'])
        self.assertEqual(len(FakeRenderer.instances), 1)

    def test_underlay_that_cannot_be_set_does_not_loop_restarts(self):
        with patch.object(wall_frames, 'show_image', return_value=False):
            self.drive(5, {3: [self.event]})
        self.assertEqual(len(FakeRenderer.instances), 1)

    def test_switching_items_stops_the_old_renderer(self):
        other = dict(ITEM, id='8', file='/w/8/b.mp4')
        with patch.object(wall_library, 'find_item', side_effect=lambda i: {'7': dict(ITEM), '8': other}.get(i)):
            self.drive(2, {2: [lambda: self.change(item='8')]})
        self.assertTrue(FakeRenderer.instances[0].stopped)
        self.assertEqual(FakeRenderer.instances[1].item['id'], '8')

    def test_new_static_choice_reaches_the_main_screen(self):
        self.config['mode'] = 'static'
        choice = {'path': '/static.png'}
        with patch.object(wall_frames, 'static_wallpaper', side_effect=lambda: choice['path']) as resolve, \
                patch.object(wall_daemon, 'wallpaper_stamp', side_effect=lambda: (choice['path'],)):
            self.drive(3, {2: [lambda: choice.update(path='/new.png')]})
        self.assertEqual(self.wallpapers, ['/static.png', '/new.png'])
        self.assertEqual(resolve.call_count, 2)

    def test_static_window_events_do_not_refresh_the_output_or_wallpaper(self):
        self.config['mode'] = 'static'
        self.event_line = b'activewindow>>kitty,test\n'
        with patch.object(wall_frames, 'static_wallpaper', return_value='/static.png') as resolve, \
                patch.object(wall_config, 'read_config', side_effect=lambda: dict(self.config)) as config, \
                patch.object(wall_status, 'main_output', return_value='DP-3') as output:
            self.drive(4, {2: [self.event], 3: [self.event], 4: [self.event]})
        resolve.assert_called_once_with()
        config.assert_called_once_with()
        self.assertEqual(output.call_count, 2)
        self.assertEqual(self.wallpapers, ['/static.png'])

    def test_event_batches_and_split_messages_filter_by_event_name(self):
        events, tail = wall_daemon.event_types(b'', b'workspace>>1\nmonit')
        self.assertEqual((events, tail), ({b'workspace'}, b'monit'))
        events, tail = wall_daemon.event_types(tail, b'oraddedv2>>1,DP-3,LG\n')
        self.assertEqual((events, tail), ({b'monitoraddedv2'}, b''))

    def test_switching_to_static_reads_the_new_choice_at_once(self):
        scene = dict(ITEM, type='scene', file='')
        choice = {'path': '/static.png'}
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(scene)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', return_value=False), \
                patch.object(wall_frames, 'static_wallpaper', side_effect=lambda: choice['path']):
            self.drive(2, {2: [lambda: choice.update(path='/new.png'), lambda: self.change(mode='static')]})
        self.assertEqual(self.wallpapers, ['/static.png', '/new.png'])

    def test_unloaded_web_item_gets_its_frame_underneath(self):
        web = dict(ITEM, type='web', file='')
        ready = {'now': False}

        def unload():
            renderer = FakeRenderer.instances[-1]
            renderer.unloaded = True
            ready['now'] = True
        with patch.object(wall_library, 'find_item', side_effect=lambda i: dict(web)), \
                patch.object(wall_frames, 'frame_path', return_value=Path('/cache/frame.png')), \
                patch.object(wall_frames, 'frame_ready', side_effect=lambda p: ready['now']):
            self.drive(3, {2: [unload]})
        self.assertEqual(self.wallpapers, ['/static.png', '/cache/frame.png'])

    def test_missing_item_reports_error_on_static(self):
        self.change(item='99')
        self.drive(1)
        self.assertEqual(self.statuses[-1]['state'], 'error')
        self.assertEqual(self.wallpapers[-1], '/static.png')

if __name__ == '__main__':
    unittest.main()

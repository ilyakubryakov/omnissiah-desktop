import array
import fcntl
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import socket
import socketserver
import subprocess
import threading
import time
import wave

import oninix_meetings as speech
import oninix_duck
from oninix_notebook import atomic

import oninix_hypr

STATE = Path(os.environ.get('ONINIX_DICTATION_STATE', str(Path.home() / '.local/state/oninix/dictation')))
CONFIG = Path(os.environ.get('ONINIX_DICTATION_CONFIG', str(Path.home() / '.config/oninix/dictation.json')))
SESSION_RUNTIME = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
DEFAULT_RUNTIME = SESSION_RUNTIME / f'oninix-dictation-{os.getuid()}'
RUNTIME = Path(os.environ.get('ONINIX_DICTATION_RUNTIME', DEFAULT_RUNTIME))
SOCKET = RUNTIME / 'socket'
LIMIT = 90
ASSISTANT = Path(shutil.which('oninix-spirit') or '/run/current-system/sw/bin/oninix-spirit')
TERMINALS = {'kitty', 'foot', 'alacritty', 'org.wezfurlong.wezterm', 'com.mitchellh.ghostty',
             'org.kde.konsole', 'org.gnome.terminal', 'org.gnome.console', 'xfce4-terminal'}
SHIFT_INSERT = {'emacs', 'xterm', 'uxterm', 'urxvt'}

def settings(values=None):
    value = dict(model=speech.profile().get('model', 'base'), language='auto', vocabulary='')
    value.update(speech.read(CONFIG, {}))
    if values:
        value.update({k:v for k,v in values.items() if k in ('model','language','vocabulary')})
    if value['model'] not in speech.MODELS or not speech.LANGUAGE.fullmatch(str(value['language'])):
        raise ValueError('Choose a Whisper model and a language code or auto.')
    if not isinstance(value['vocabulary'], str):
        raise ValueError('Vocabulary must be text.')
    value['vocabulary'] = speech.vocabulary(value['vocabulary'])
    if values is not None:
        speech.write(CONFIG, value)
    return value

def focus(allow_empty=False):
    locked = oninix_hypr.query('locked', timeout=2)
    if locked.get('locked', True):
        raise ValueError('Dictation is unavailable on the lock screen.')
    window = oninix_hypr.query('activewindow', timeout=2)
    if not window.get('address') or not window.get('pid'):
        if allow_empty:
            return {}
        raise ValueError('Focus a text field in an application first.')
    return {key:window.get(key) for key in ('address','pid','class','title','monitor','xwayland')}

def same_window(original, current):
    return all(original.get(k) == current.get(k) for k in ('address','pid','class'))

def text_from(result):
    parts = []
    for item in result.get('transcription', []):
        text = item.get('text', '').strip()
        if text and not re.fullmatch(r'\[.*\]|\(.*\)', text):
            parts.append(text)
    text = ' '.join(' '.join(parts).split())
    return ''.join(c for c in text if ord(c) >= 32 and ord(c) != 127)[:12000]

def executable(name):
    found = shutil.which(name)
    if not found:
        candidate = Path.home() / '.local/share/oninix/tools' / name / 'bin' / name
        if candidate.is_file():
            found = str(candidate)
    if not found:
        raise ValueError(name + ' is not installed.')
    return found

def paste_shortcut(target):
    name = str(target.get('class') or '').lower()
    if name in TERMINALS:
        return 'CTRL SHIFT', 'code:55'
    if name in SHIFT_INSERT:
        return 'SHIFT', 'code:118'
    return 'CTRL', 'code:55'

def clipboard_content(paste, mime_type):
    return subprocess.run([paste, '--no-newline', '--type', mime_type],
                          capture_output=True, timeout=3, check=True).stdout

def restore_clipboard(command, saved, plain):
    options = dict(input=saved, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=True)
    if plain is None:
        subprocess.run(command, **options)
        return
    with os.fdopen(os.memfd_create('oninix-clipboard'), 'w+b') as data:
        data.write(plain)
        data.seek(0)
        fd = data.fileno()
        subprocess.run([*command, '--plain-text-fd', str(fd)], pass_fds=(fd,), **options)

def insert_text(text, target, cancelled):
    paste = executable('wl-paste')
    copy = executable('wl-copy')
    types = subprocess.run([paste,'--list-types'],capture_output=True,timeout=3)
    offered = types.stdout.decode().splitlines()
    plain_type = next((t for t in ('text/plain', 'text/plain;charset=utf-8', 'UTF8_STRING') if t in offered), None)
    saved_type = next((t for t in offered if t.startswith('image/')), None)
    saved_type = saved_type or next((t for t in ('text/uri-list', 'text/html') if t in offered), plain_type)
    if offered and not saved_type:
        raise ValueError('Clipboard format cannot be preserved. Copy the dictation manually.')
    saved, plain = None, None
    command = [copy, '--clear']
    if saved_type:
        sensitive = ['--sensitive'] if 'x-kde-passwordManagerHint' in offered else []
        restore = copy
        if plain_type and plain_type != saved_type:
            restore = os.environ.get('ONINIX_CLIPBOARD_RESTORE')
            if not restore:
                raise ValueError('Clipboard formats cannot be preserved. Copy the dictation manually.')
            plain = clipboard_content(paste, plain_type)
        saved = clipboard_content(paste, saved_type)
        command = [restore, *sensitive, '--type', saved_type]
    elif types.returncode == 0:
        raise ValueError('Clipboard could not be read. Copy the dictation manually.')

    owner = subprocess.Popen([copy,'--foreground','--sensitive','--type','text/plain;charset=utf-8'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        owner.stdin.write(text.encode()); owner.stdin.close()
        if cancelled.wait(.15) or owner.poll() is not None:
            raise ValueError('Clipboard paste interrupted. Your dictation is kept.')
        if not same_window(target,focus()):
            raise ValueError('Focus changed before paste. Your dictation is kept.')
        address = target.get('address','')
        if not re.fullmatch(r'0x[0-9a-f]+', address):
            raise ValueError('Window address is unknown. Your dictation is kept.')
        mods, key = paste_shortcut(target)
        dispatch = f"hl.dsp.send_shortcut({{mods='{mods}', key='{key}', window='address:{address}'}})"
        speech.run(oninix_hypr.argv('dispatch', dispatch), cancelled, timeout=3)
        time.sleep(.6)
    finally:
        try:
            if owner.poll() is None:
                restore_clipboard(command, saved, plain)
        finally:
            if owner.poll() is None:
                owner.terminate()
            owner.wait(timeout=3)

class Dictation:
    def __init__(self):
        RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.finished = set()
        self.keys_up = threading.Event()
        self.process = None
        self.thread = None
        self.token = ''
        self.mode = 'dictation'
        self.target = {}
        self.started = 0
        self.level = 0
        self.draft = RUNTIME / 'draft.txt'
        legacy = STATE / 'draft.txt'
        if legacy != self.draft and legacy.exists():
            if not self.draft.exists():
                atomic(self.draft, legacy.read_text(encoding='utf-8'))
            legacy.unlink()
        self.text = self.draft.read_text(encoding='utf-8') if self.draft.exists() else ''
        self.phase = 'review' if self.text else 'error' if (RUNTIME / 'voice.wav').exists() else 'idle'
        self.message = 'Recovered text. Copy it when ready.' if self.text else 'An interrupted recording can be retried.' if self.phase == 'error' else ''
        self.nodes = []
        self.nodes_at = 0
        self._nodes_refreshing = False
        self.download = {}
        self.downloading = False
        self.blocked = 0
        self.closed = False
        self.ducked = False
        self._duck_gen = 0
        self._duck_holders = set()
        self._seq = 0
        self._boot = f'{os.getpid()}-{int(time.time() * 1000)}'
        self._watchers = []
        self._watchers_lock = threading.Lock()
        threading.Thread(target=self.monitor, daemon=True).start()

    def add_watcher(self, wfile):
        entry = (wfile, threading.Lock())
        with self._watchers_lock:
            self._watchers.append(entry)
        return entry

    def remove_watcher(self, entry):
        with self._watchers_lock:
            try:
                self._watchers.remove(entry)
            except ValueError:
                pass

    def _send_watcher(self, entry, payload):
        wfile, wlock = entry
        try:
            with wlock:
                wfile.write(payload)
                wfile.flush()
            return True
        except OSError:
            return False

    def notify(self):
        with self.lock:
            self._seq += 1
        with self._watchers_lock:
            watchers = list(self._watchers)
        if not watchers:
            return
        payload = (json.dumps({'event': 'status', 'data': self.status()}, ensure_ascii=False) + '\n').encode()
        dead = [entry for entry in watchers if not self._send_watcher(entry, payload)]
        if dead:
            with self._watchers_lock:
                for entry in dead:
                    try:
                        self._watchers.remove(entry)
                    except ValueError:
                        pass

    def _refresh_devices_async(self):
        with self.lock:
            if self._nodes_refreshing or self.closed:
                return
            self._nodes_refreshing = True
        def worker():
            try:
                nodes = [n for n in speech.devices() if n['kind'] == 'mic']
                with self.lock:
                    self.nodes = nodes
                    self.nodes_at = time.monotonic()
            except Exception:
                pass
            finally:
                with self.lock:
                    self._nodes_refreshing = False
        threading.Thread(target=worker, daemon=True).start()

    def _duck_async(self, gen):
        holder = f'dictation-{gen}'
        def worker():
            try:
                ducked = oninix_duck.duck(holder) >= 0
            except Exception:
                return
            if not ducked:
                return
            to_restore = []
            with self.lock:
                if self._duck_gen == gen and self.phase in ('recording', 'transcribing'):
                    for old in list(self._duck_holders):
                        if old != holder:
                            self._duck_holders.discard(old)
                            to_restore.append(old)
                    self._duck_holders.add(holder)
                    self.ducked = True
                else:
                    to_restore.append(holder)
            for old_holder in to_restore:
                try:
                    oninix_duck.restore(old_holder)
                except Exception:
                    with self.lock:
                        self._duck_holders.add(old_holder)
        threading.Thread(target=worker, daemon=True).start()

    def devices(self, allow_stale=False):
        age = time.monotonic() - self.nodes_at
        if allow_stale and self.nodes:
            if age > 3:
                self._refresh_devices_async()
            return self.nodes
        if age > 30 or not self.nodes:
            self.nodes = [n for n in speech.devices() if n['kind'] == 'mic']
            self.nodes_at = time.monotonic()
        return self.nodes

    def status(self):
        with self.lock:
            nodes = self.nodes
            return dict(phase=self.phase, mode=self.mode, message=self.message, text=self.text, level=self.level,
                        seconds=max(0,time.monotonic()-self.started) if self.phase=='recording' else 0, limit=LIMIT,
                        monitor=self.target.get('monitor',-1), settings=settings(), devices=nodes,
                        microphone=speech.read(STATE/'device.json',{}).get('name','default'),
                        ready=speech.model_ready(settings()['model']) and speech.vad_ready(), download=self.download,
                        blocked=self.blocked, seq=self._seq, boot=self._boot)

    def stop_capture(self):
        if self.process:
            speech.stop_process(self.process)
            self.process = None
        self.level = 0

    def clear_audio(self):
        for name in ('voice.wav','input.wav','result.json'):
            (RUNTIME / name).unlink(missing_ok=True)

    def handle(self, request):
        op = request.get('op'); token = request.get('token','')
        if op == 'status': return self.status()
        if op in ('press','release','keys-up') and not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', token):
            raise ValueError('Invalid shortcut token.')
        with self.lock:
            if op == 'devices':
                self.nodes_at=0; self.devices()
            elif op == 'settings':
                settings(request.get('settings',{}))
            elif op == 'microphone':
                name=request.get('name')
                if name != 'default' and name not in [n['name'] for n in self.devices()]:
                    raise ValueError('Microphone is unavailable.')
                speech.write(STATE/'device.json',dict(name=name))
            elif op == 'download':
                if self.downloading: return self.status()
                self.downloading=True
                threading.Thread(target=self.download_models, daemon=True).start()
            elif op == 'press':
                if token in self.finished: return self.status()
                if self.phase in ('recording','transcribing','cancelling'):
                    return self.status()
                if self.text and self.phase == 'copied':
                    self.text=''; self.draft.unlink(missing_ok=True)
                if self.text:
                    self.blocked+=1
                    self.message='Previous text is still waiting. Copy or dismiss it, then hold the key again.'
                else:
                    voice = speech.profile()
                    if voice and not voice.get('enabled', True):
                        self.phase = 'error'
                        self.message = 'Voice is off: ' + voice.get('reason', '') + ' Run oninix-voice-profile --force to enable it.'
                    else:
                        config = settings()
                        if not speech.model_ready(config['model']) or not speech.vad_ready():
                            self.phase = 'error'
                            self.message = 'Download the dictation models in Notebook → Meet → Setup.'
                        else:
                            assistant = request.get('mode') == 'assistant'
                            self.mode = 'assistant' if assistant else 'dictation'
                            self.target = focus(allow_empty=assistant)
                            expected = request.get('target')
                            if not assistant and expected is not None and (not isinstance(expected, dict) or
                                    any(expected.get(k) != self.target.get(k) for k in ('address', 'pid'))):
                                raise ValueError('Focus changed before recording started. Hold Right Alt again in the text field.')
                            if assistant and not ASSISTANT.exists():
                                raise ValueError('The machine spirit is not set up yet.')
                            if not assistant:
                                executable('wl-copy')
                                executable('wl-paste')
                            nodes = self.devices(allow_stale=True)
                            selected = speech.read(STATE / 'device.json', {}).get('name', 'default')
                            node = next((n for n in nodes if n['default']), nodes[0] if nodes else None) if selected == 'default' else next((n for n in nodes if n['name'] == selected), None)
                            if not node and self.nodes_at > 0:
                                self.nodes_at = 0
                                nodes = self.devices()
                                node = next((n for n in nodes if n['default']), nodes[0] if nodes else None) if selected == 'default' else next((n for n in nodes if n['name'] == selected), None)
                            if not node:
                                raise ValueError('Choose an available microphone in dictation settings.')
                            self.clear_audio(); self.cancelled.clear(); self.keys_up.clear()
                            self.token = token; self.config = config; self.microphone = node['name']
                            self.message = 'Hold Right Ctrl to talk to the machine spirit' if assistant else 'Hold Right Alt to speak'
                            self.started = time.monotonic()
                            self.started_wall = time.time()
                            self.process = subprocess.Popen([speech.binary('pw-record'), '--target', self.microphone, '--rate', '16000', '--channels', '1', '--format', 's16', '--properties', '{ node.name = oninix-dictation node.dont-reconnect = true }', str(RUNTIME / 'voice.wav')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                            self.phase = 'recording'
                            self._duck_gen += 1
                            self._duck_async(self._duck_gen)
            elif op == 'release':
                if token == self.token and request.get('keys_up') is True:
                    self.keys_up.set()
                if token != self.token:
                    self.finished.add(token)
                elif self.phase=='recording':
                    self.stop_capture()
                    if time.monotonic()-self.started < .3:
                        self.clear_audio(); self.phase='idle'; self.message=''; self.finished.add(token)
                    else:
                        self.launch_recognition(True)
            elif op == 'keys-up':
                if token == self.token:
                    self.keys_up.set()
                else:
                    self.finished.add(token)
            elif op == 'cancel':
                self.cancelled.set(); self.stop_capture()
                self.finished.add(self.token)
                if self.phase=='transcribing':
                    self.phase='cancelling'; self.message='Cancelling…'
                else:
                    self.clear_audio(); self.phase='idle'; self.message=''; self.text=''
                    self.draft.unlink(missing_ok=True)
            elif op == 'retry':
                if self.phase not in ('error','review') or not (RUNTIME/'voice.wav').exists():
                    raise ValueError('There is no recording to retry.')
                self.cancelled.clear(); self.config=settings(); self.launch_recognition(False)
            elif op == 'copy':
                if not self.text: raise ValueError('There is no text to copy.')
                subprocess.run(['wl-copy', '--sensitive'],input=self.text.encode(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3,check=True)
                self.phase='copied'; self.message='Copied. Paste it where you need it.'
            elif op == 'dismiss':
                if self.phase in ('recording','transcribing','cancelling'): return self.status()
                self.text=''; self.phase='idle'; self.message=''
                self.clear_audio(); self.draft.unlink(missing_ok=True)
            else: raise ValueError('Unknown dictation action.')
            if len(self.finished)>128: self.finished={self.token}
            self._seq += 1
        snap = self.status()
        self.notify()
        return snap

    def launch_recognition(self, auto_insert):
        self.phase='transcribing'; self.message='Recognizing speech locally…'
        self.thread=threading.Thread(target=self.recognize,args=(auto_insert, self.token),daemon=True)
        self.thread.start()

    def recognize(self, auto_insert, rec_token=None):
        rec_token = self.token if rec_token is None else rec_token
        try:
            speech.run([speech.binary('ffmpeg'),'-nostdin','-y','-v','error','-ignore_length','1','-i',str(RUNTIME/'voice.wav'),'-ar','16000','-ac','1','-c:a','pcm_s16le',str(RUNTIME/'input.wav')],self.cancelled,timeout=30)
            with wave.open(str(RUNTIME/'input.wav')) as f:
                samples=array.array('h',f.readframes(f.getnframes()))
            text=''
            if samples and max(abs(s) for s in samples)>32:
                (RUNTIME/'result.json').unlink(missing_ok=True)
                command=[speech.binary('whisper-cli'),'-m',str(speech.model_path(self.config['model'])),'-f',str(RUNTIME/'input.wav'),'-l',self.config['language'],*speech.prompt_args(self.config.get('vocabulary', '')),'-t','4','--vad','-vm',str(speech.VAD),'-oj','-of',str(RUNTIME/'result'),'-np']
                try:
                    speech.run(command,self.cancelled,timeout=300)
                except ValueError:
                    if self.cancelled.is_set(): raise
                    (RUNTIME/'result.json').unlink(missing_ok=True)
                    speech.run(command[:-1]+['-ng','-t','8','-np'],self.cancelled,timeout=300)
                value=speech.read(RUNTIME/'result.json',{})
                if not isinstance(value.get('transcription'),list): raise ValueError('Whisper did not return a transcript. Retry the recording.')
                text=text_from(value)
            with self.lock:
                if self.cancelled.is_set(): raise ValueError('Cancelled')
                self.text=text
                if not text:
                    self.phase='empty'; self.message='No speech detected'; self._seq += 1; self.clear_audio(); return
                atomic(self.draft,text)
            if auto_insert and self.mode=='assistant':
                result=subprocess.run([str(ASSISTANT),'ask'],input=text,text=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=20)
                with self.lock:
                    if self.cancelled.is_set():
                        raise ValueError('Cancelled')
                    if result.returncode:
                        raise ValueError('The machine spirit did not take the text. Copy it and retry.')
                    self.phase='handed'; self.message='Sent to the machine spirit'; self.text=''; self._seq += 1
                    self.draft.unlink(missing_ok=True); self.clear_audio()
                return
            if auto_insert:
                for _ in range(50):
                    if self.keys_up.wait(.1) or self.cancelled.is_set(): break
            with self.lock:
                if self.cancelled.is_set(): raise ValueError('Cancelled')
                if auto_insert and self.keys_up.is_set() and same_window(self.target,focus()):
                    insert_text(text,self.target,self.cancelled)
                    self.phase='inserted'; self.message='Text inserted'; self.text=''
                    self.draft.unlink(missing_ok=True)
                else:
                    self.phase='review'; self.message='Text is ready. Focus changed or a shortcut key is still held; copy it when ready.'
                self._seq += 1
                self.clear_audio()
        except Exception as exc:
            with self.lock:
                if self.cancelled.is_set() and not self.closed:
                    self.phase='idle'; self.text=''; self.message=''; self.clear_audio(); self.draft.unlink(missing_ok=True)
                else:
                    self.phase='review' if self.text else 'error'
                    self.message=str(exc) if isinstance(exc,ValueError) else 'Dictation failed. Your recording is kept; check the microphone and retry.'
                self._seq += 1
        finally:
            with self.lock:
                self.finished.add(rec_token)
                self._seq += 1
            self.notify()

    def monitor(self):
        previous = time.time()
        last_tidy = 0.0
        last_idle_dev = 0.0
        self._refresh_devices_async()
        while not self.closed:
            time.sleep(.25)
            now = time.time()
            mono = time.monotonic()
            gap = now - previous
            previous = now
            restore_holders = []
            do_tidy = (mono - last_tidy) >= 10
            if do_tidy:
                last_tidy = mono
            changed = False
            check_dev = False
            check_focus = False
            mode = 'dictation'
            mic = ''
            rec_token = ''
            with self.lock:
                if (self.ducked or self._duck_holders) and self.phase not in ('recording', 'transcribing'):
                    self.ducked = False
                    restore_holders = list(self._duck_holders) or ['dictation']
                    self._duck_holders.clear()
                if self.phase == 'recording':
                    try:
                        if gap > 10:
                            raise ValueError('Recording interrupted by sleep. Retry or dismiss it.')
                        if mono - self.started > LIMIT:
                            self.stop_capture(); self.keys_up.set(); self.launch_recognition(False)
                            self._seq += 1
                            changed = True
                        elif self.process and self.process.poll() is not None:
                            raise ValueError('Microphone recording stopped. Check the input device.')
                        else:
                            check_dev = (mono - self.nodes_at) > 3
                            check_focus = int(mono * 4) % 4 == 0
                            mode = self.mode
                            mic = self.microphone
                            rec_token = self.token
                            path = RUNTIME / 'voice.wav'
                            if path.exists() and path.stat().st_size > 4096:
                                with path.open('rb') as f:
                                    f.seek(-4096, 2); values = array.array('h', f.read(4096))
                                self.level = min(1, (sum(x * x for x in values) / len(values)) ** .5 / 8192)
                    except Exception as exc:
                        self.stop_capture(); self.phase = 'error'; self.message = str(exc)
                        self._seq += 1
                        changed = True
                elif (mono - last_idle_dev) >= 45:
                    last_idle_dev = mono
                    self._refresh_devices_async()
            for holder in restore_holders:
                try:
                    oninix_duck.restore(holder)
                except Exception:
                    with self.lock:
                        self._duck_holders.add(holder)
            if do_tidy:
                try:
                    oninix_duck.tidy()
                except Exception:
                    pass
            if check_dev:
                try:
                    live = [n for n in speech.devices() if n['kind'] == 'mic']
                    with self.lock:
                        self.nodes = live
                        self.nodes_at = time.monotonic()
                        if self.phase == 'recording' and self.token == rec_token and mic not in [n['name'] for n in live]:
                            self.stop_capture(); self.phase = 'error'; self.message = 'The microphone disconnected.'
                            self._seq += 1
                            changed = True
                except Exception:
                    pass
            if check_focus:
                try:
                    focus(allow_empty=mode == 'assistant')
                except Exception as exc:
                    with self.lock:
                        if self.phase == 'recording' and self.token == rec_token:
                            self.stop_capture(); self.phase = 'error'; self.message = str(exc)
                            self._seq += 1
                            changed = True
            if changed:
                self.notify()

    def download_models(self):
        try:
            key=settings()['model']
            self.download=dict(state='downloading',progress=0); self.notify()
            speech.Meetings.download_model(self, key)
            if not speech.model_ready(key) or not speech.vad_ready():
                raise ValueError('Whisper download failed.')
            self.download=dict(state='ready',progress=100)
            if self.phase=='error': self.message='Models ready. Hold Right Alt in a text field.'
        except Exception:
            self.download=dict(state='error',message='Model download failed. Check your connection and retry.')
        finally:
            self.downloading=False
            self.notify()

def serve():
    os.umask(0o077)
    speech.private_directory(STATE, create=True)
    speech.private_directory(RUNTIME, create=True)
    guard=(RUNTIME/'lock').open('a');fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    manager=Dictation()
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            request={}
            try:
                raw=self.rfile.readline(65537)
                if not raw:
                    return
                if len(raw)>65536:raise ValueError('Request too large.')
                request=json.loads(raw)
                if request.get('op')=='watch':
                    self.connection.settimeout(1.0)
                    entry=manager.add_watcher(self.wfile)
                    try:
                        initial=(json.dumps({'event':'status','data':manager.status()},ensure_ascii=False)+'\n').encode()
                        if not manager._send_watcher(entry,initial):
                            return
                        while not manager.closed:
                            try:
                                ready,_,_=select.select([self.connection],[],[],1.0)
                                if not ready:
                                    continue
                                chunk=self.connection.recv(1)
                                if not chunk:
                                    break
                            except OSError:
                                break
                    finally:
                        manager.remove_watcher(entry)
                    return
                result=dict(ok=True,data=manager.handle(request))
            except ValueError as exc:
                changed=False
                with manager.lock:
                    if request.get('op') in ('press','retry') and manager.phase not in ('recording','transcribing','cancelling'):
                        manager.phase='error';manager.message=str(exc);manager._seq+=1;changed=True
                if changed:
                    manager.notify()
                result=dict(ok=False,message=str(exc))
            except Exception:result=dict(ok=False,message='Dictation action failed. Your draft is kept.')
            result['requestId']=request.get('requestId')
            self.wfile.write((json.dumps(result,ensure_ascii=False)+'\n').encode())
    SOCKET.unlink(missing_ok=True)
    with socketserver.ThreadingUnixStreamServer(str(SOCKET),Handler) as server:
        def close(*_):
            manager.closed=True;manager.cancelled.set()
            threading.Thread(target=server.shutdown,daemon=True).start()
        signal.signal(signal.SIGTERM,close);signal.signal(signal.SIGINT,close)
        try:
            server.serve_forever()
        finally:
            manager.closed=True;manager.cancelled.set()
            with manager.lock:
                manager.stop_capture()

def tail_level(path, position, previous):
    try: size = path.stat().st_size
    except OSError: return 0, previous * .7
    if size < position: position = 0
    size -= size % 2
    start = max(position, size - 2048, 44); start += start % 2
    if size - start < 2: return position, previous * .7
    try:
        with path.open('rb') as f:
            f.seek(start); data = f.read(size - start)
    except OSError: return 0, previous * .7
    values = array.array('h', data[:len(data) - len(data) % 2])
    if not values: return position, previous * .7
    return size, min(1, (sum(x * x for x in values) / len(values)) ** .5 / 8192)

def levels(output, rate=30, limit=LIMIT + 30):
    path = RUNTIME / 'voice.wav'; position = 0; level = 0; ends = time.monotonic() + limit
    try: position = path.stat().st_size
    except OSError: pass
    while time.monotonic() < ends:
        position, level = tail_level(path, position, level)
        try: output.write(f'{round(level * 100)}\n'); output.flush()
        except OSError: return
        time.sleep(1 / rate)

def rpc(request):
    speech.private_directory(RUNTIME)
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
        client.settimeout(12);client.connect(str(SOCKET))
        client.sendall((json.dumps(request)+'\n').encode())
        return json.loads(client.makefile().readline(1024*1024))

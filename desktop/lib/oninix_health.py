import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from socket import gethostname
from time import time

from oninix_files import read_json

CACHE = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'oninix'
COREDUMP = 'fc2e22bc6ee647b6b90729ab34a250b1'
BROWSERS = {'chrome', 'chromium', '.chromium-wrapped', 'google-chrome', 'msedge'}
JOB_FINISHED = '39f53479d3a045ac8e11786248231fbf'
MAINTENANCE = {
    'oninix-backup.service': 'Backup',
    'oninix-backup-check.service': 'Backup restore check',
    'nix-gc.service': 'Nix garbage collection',
    'fstrim.service': 'SSD trim',
    'fwupd-refresh.service': 'Firmware metadata refresh',
    'oninix-update-check.service': 'OniNix update check',
}

def command(*args, timeout=15):
    try:
        return subprocess.run(args, capture_output=True, text=True, errors='replace',
                              timeout=timeout, env={**os.environ, 'LC_ALL': 'C.UTF-8'})
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(args, 127, '', str(error))

def journal(*matches, fields, since='24 hours ago', limit=100):
    count = [] if limit is None else ['-n', str(limit)]
    result = command('journalctl', '--since', since, '--no-pager', '--quiet', '--output=json',
                     '--output-fields=' + ','.join(fields), *count, *matches)
    entries = []
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            try:
                entry = json.loads(line)
                if isinstance(entry, dict):
                    entries.append(entry)
            except ValueError:
                continue
    return result.returncode == 0, entries

def coredumps(since='24 hours ago'):
    available, entries = journal('MESSAGE_ID=' + COREDUMP,
                                 fields=['COREDUMP_COMM', 'COREDUMP_UID', 'COREDUMP_EXE', 'COREDUMP_CMDLINE',
                                         'COREDUMP_PID', 'COREDUMP_USER_UNIT', 'COREDUMP_CGROUP'],
                                 since=since, limit=None)
    return available, [entry for entry in entries if event_time_us(entry) > 0]

def crash_name(entry):
    return Path(str(entry.get('COREDUMP_EXE') or '')).name or str(entry.get('COREDUMP_COMM') or 'Process')

SESSION_UNIT = re.compile(r'^wayland-wm@[^/]+\.service$')
COMPOSITOR = re.compile(r'\.?hyprland(?:-wrapped)?$', re.I)

LAYER_CONFIG = re.compile(r'/nix/store/[0-9a-z]{32}-oninix-share-[^/]+/share/oninix/hypr/hyprland\.lua')
LAYER_SESSION = re.compile(r'/user\.slice/(?:user-[0-9]+\.slice/)?(?:session-[^/]+\.scope|user@[0-9]+\.service)')

def layer_compositor(entry):
    line = entry.get('COREDUMP_CMDLINE')
    cgroup = entry.get('COREDUMP_CGROUP')
    if not isinstance(line, str) or not isinstance(cgroup, str) or not LAYER_SESSION.fullmatch(cgroup):
        return False
    try:
        args = shlex.split(line)[1:]
    except ValueError:
        return False
    if '--verify-config' in args:
        return False
    return (
        any(flag in ('--config', '-c') and LAYER_CONFIG.fullmatch(path) for flag, path in zip(args, args[1:]))
        or any(arg.startswith('--config=') and LAYER_CONFIG.fullmatch(arg[len('--config='):]) for arg in args)
    )

def session_compositor(entry):
    return bool(COMPOSITOR.fullmatch(crash_name(entry)) and (
        SESSION_UNIT.fullmatch(str(entry.get('COREDUMP_USER_UNIT') or ''))
        or any(SESSION_UNIT.fullmatch(part) for part in str(entry.get('COREDUMP_CGROUP') or '').split('/'))
        or layer_compositor(entry)))

def tooling_crash(entry):
    exe = str(entry.get('COREDUMP_EXE') or '')
    if COMPOSITOR.fullmatch(crash_name(entry)) and not session_compositor(entry):
        return 'outside the desktop session'
    if exe.startswith('/tmp/'):
        return 'in dev builds'
    line = entry.get('COREDUMP_CMDLINE')
    if crash_name(entry) in BROWSERS and isinstance(line, str):
        try:
            args = shlex.split(line)[1:]
        except ValueError:
            return None
        if any(arg == '--headless' or arg.startswith('--headless=') for arg in args):
            return 'headless browser'
    return None

def failed_units(*scope):
    result = command('systemctl', *scope, 'list-units', '--failed', '--plain', '--no-legend',
                     '--no-pager')
    if result.returncode:
        return None
    return [line.split()[0] for line in result.stdout.splitlines() if line.split()]

def event_time(entry):
    return event_time_us(entry) // 1000000

def event_time_us(entry):
    try:
        return int(entry['__REALTIME_TIMESTAMP'])
    except (KeyError, ValueError, TypeError):
        return 0

def timeline(crashes):
    _, jobs = journal('MESSAGE_ID=' + JOB_FINISHED, fields=['UNIT', 'USER_UNIT', 'JOB_RESULT', 'MESSAGE'])
    noise = re.compile(r'^(?:app-|session-|user@|dbus-)')
    events = []
    for job in jobs:
        unit = job.get('UNIT', job.get('USER_UNIT', ''))
        result = job.get('JOB_RESULT', 'done')
        if str(job.get('MESSAGE', '')).startswith(('Condition check resulted in ', 'Skipped ')):
            continue
        if unit in MAINTENANCE or unit.startswith('btrfs-scrub@') or (unit and result != 'done' and not noise.match(unit)):
            label = MAINTENANCE.get(unit, unit)
            outcome = '' if result == 'done' else f' ({result})'
            events.append({'at': event_time(job), 'level': 'ok' if result == 'done' else 'fail',
                           'text': label + outcome})
    for entry in crashes:
        if tooling_crash(entry):
            continue
        events.append({'at': event_time(entry), 'level': 'warn', 'text': crash_name(entry) + ' crashed'})
    _, modes = journal('SYSLOG_IDENTIFIER=oninix-mode', fields=['MESSAGE'])
    events.extend({'at': event_time(entry), 'level': 'info', 'text': entry['MESSAGE']}
                  for entry in modes if isinstance(entry.get('MESSAGE'), str))
    history = read_json(CACHE / 'oom.json', [], value_type=list)
    for event in history:
        if (isinstance(event, dict) and isinstance(event.get('name'), str) and type(event.get('at')) is int
                and 0 <= time() - event['at'] <= 86400):
            events.append({'at': event['at'], 'level': 'info', 'text': 'Out of memory: ' + event['name']})
    try:
        boot = Path('/proc/stat').read_text()
    except OSError:
        boot = ''
    for line in boot.splitlines():
        if line.startswith('btime '):
            start = int(line.split()[1])
            if start >= time() - 86400:
                events.append({'at': start, 'level': 'info', 'text': 'Booted'})
    return sorted(events, key=lambda event: event['at'], reverse=True)[:40]

def report(results, rebuild, crashes):
    return {
        'checked': int(time()),
        'host': gethostname(),
        'level': max((item['level'] for item in results), key=('ok', 'warn', 'fail').index),
        'results': results,
        'rebuild': rebuild,
        'events': timeline(crashes),
    }

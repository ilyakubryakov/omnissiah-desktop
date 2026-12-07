import subprocess
import time

from oninix_ollama import models

GPU_MIN_FREE_MB = 4096
GPU_PRESSURE_MB = 1024
GPU_CHECK = 30.0
GPU_HOLD = 60.0
GPU = {'at': -1e9, 'status': 'unknown', 'free': None, 'hold_until': 0.0, 'strikes': 0, 'last_strike': -1e9}

def gpu_measure():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.total,memory.free', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=3)
    except FileNotFoundError:
        return 'none', None
    except (OSError, subprocess.SubprocessError):
        return 'unknown', None
    rows = []
    for line in out.stdout.splitlines():
        try:
            total, free = (int(v) for v in line.split(','))
            rows.append((total, free))
        except ValueError:
            continue
    if out.returncode != 0 or not rows:
        return 'unknown', None
    return 'ok', max(rows)[1]

def gpu_free_mb(max_age=GPU_CHECK):
    if time.monotonic() - GPU['at'] >= max_age:
        GPU['status'], GPU['free'] = gpu_measure()
        GPU['at'] = time.monotonic()
    return GPU['status'], GPU['free']

LLM_CHECK = 2.0
LLM_STALE = 30.0
LLM = {'at': -1e9, 'active': False, 'answered': -1e9}

def llm_active(max_age=LLM_CHECK):
    now = time.monotonic()
    if now - LLM['at'] >= max_age:
        rows = models(running=True)
        if rows is not None:
            LLM.update(active=any(isinstance(row.get('size_vram'), int) and row['size_vram'] > 0
                                  for row in rows), answered=now)
        elif now - LLM['answered'] > LLM_STALE:
            LLM['active'] = False
        LLM['at'] = now
    return LLM['active']

def vram_allows_start(fresh=False):
    if time.monotonic() < GPU['hold_until']:
        return False
    status, free = gpu_free_mb(max_age=0.0 if fresh else 2.0)
    return status == 'none' or (status == 'ok' and free >= GPU_MIN_FREE_MB)

def vram_strike():
    now = time.monotonic()
    GPU['strikes'] = GPU['strikes'] + 1 if now - GPU['last_strike'] < 600 else 1
    GPU['last_strike'] = now
    GPU['hold_until'] = now + min(600.0, GPU_HOLD * 2 ** (GPU['strikes'] - 1))
    GPU['at'] = -1e9

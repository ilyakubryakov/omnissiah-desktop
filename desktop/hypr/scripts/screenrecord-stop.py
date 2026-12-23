#!/usr/bin/env python3
"""Stop only the recorder selected by the panel, even across a unit restart."""
import os
import re
import select
import signal
import subprocess
import sys


def recorder_pid(token):
    result = subprocess.run(
        ['systemctl', '--user', 'show', '-p', 'ActiveState', '-p', 'MainPID',
         '-p', 'InvocationID', 'oninix-screenrecord.service'],
        capture_output=True, check=True, text=True, timeout=3,
    )
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    if fields.get('ActiveState') != 'active' or fields.get('InvocationID') != token:
        return None
    pid = int(fields.get('MainPID', '0'))
    return pid if pid > 1 else None


def stop(token):
    if not re.fullmatch('[a-f0-9]{32}', token):
        return False
    try:
        pid = recorder_pid(token)
        if pid is None:
            return False
        # Both recorders are the direct MainPID of the transient unit. Pin the
        # process before rechecking identity, then use its configured SIGINT.
        fd = os.pidfd_open(pid)
        try:
            if recorder_pid(token) != pid:
                return False
            finished = select.poll()
            finished.register(fd, select.POLLIN)
            signal.pidfd_send_signal(fd, signal.SIGINT)
            # Match the transient service's stop timeout. Never escalate by
            # unit name or by numeric PID, which may now identify another job.
            if finished.poll(90_000):
                return True
            if recorder_pid(token) != pid:
                return False
            signal.pidfd_send_signal(fd, signal.SIGKILL)
            return bool(finished.poll(5_000))
        finally:
            os.close(fd)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


if __name__ == '__main__':
    sys.exit(0 if len(sys.argv) == 2 and stop(sys.argv[1]) else 1)

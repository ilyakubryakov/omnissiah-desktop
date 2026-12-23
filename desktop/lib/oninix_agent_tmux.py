"""Session discovery, launch and socket recovery for OniNix's dedicated agent tmux server."""

import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
from typing import NamedTuple

TMUX = ["tmux", "-L", "agents"]
# if-shell returns success for a false condition without an explicit else.
REFUSED = 'run-shell "exit 1"'
STOP_PENDING = "@oninix-launcher-stop-pending"
SESSION_FORMAT = ("#{session_path}\t#{session_activity}\t#{session_name}\t#{session_attached}\t"
                  "#{session_id}\t#{pid}:#{session_created}\t#{" + STOP_PENDING + "}\t#{pane_title}")


class Session(NamedTuple):
    activity: int
    name: str
    attached: bool
    topic: str
    id: str
    generation: str
    stop_pending: bool
    pending_token: str = ""

    @property
    def tool(self):
        return self.name.partition("-")[0]


def tmux_env():
    # This is a new terminal client, not a command for the launching pane.
    env = {key: value for key, value in os.environ.items() if key not in {"TMUX", "TMUX_PANE"}}
    # Under a non-UTF-8 locale (LC_ALL=C in tool shells) tmux prints tabs and every
    # non-ASCII character of a format as "_": the session list then parses as empty.
    locale = env.get("LC_ALL") or env.get("LC_CTYPE") or env.get("LANG") or ""
    if "utf-8" not in locale.lower() and "utf8" not in locale.lower():
        env["LC_ALL"] = "C.UTF-8"
    return env


def tmux(*args):
    return subprocess.run([*TMUX, *args], env=tmux_env(), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, errors="replace", timeout=2)


def log(message):
    try:
        subprocess.run(["logger", "-t", "oninix-agent", "--", message],
                       capture_output=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        pass


def restore_socket(path, proc=Path("/proc")):
    """Signal only the same-user tmux that owns the exact missing listener."""
    if sys.platform != "linux" or path.exists() or not path.parent.is_dir():
        return False
    try:
        parent = path.parent.stat()
        lines = (proc / "net/unix").read_text().split("\n")
        listeners = set()
        for line in lines[1:]:
            fields = line.split(maxsplit=7)
            if (len(fields) == 8 and fields[7] == str(path)
                    and fields[3:6] == ["00010000", "0001", "01"]):
                listeners.add(f"socket:[{fields[6]}]")
        if not listeners:
            return False
        for entry in proc.iterdir():
            if not entry.name.isdecimal():
                continue
            try:
                if entry.stat().st_uid != os.getuid():
                    continue
                with_pid = os.pidfd_open(int(entry.name))
                try:
                    if Path(os.readlink(entry / "exe")).name not in {"tmux", "tmux (deleted)"}:
                        continue
                    # PrivateTmp servers can bind the same spelled path but
                    # recreate it in a different directory. Compare mounts via
                    # the server's view before treating an fd as the right one.
                    server_parent = (entry / "root" / path.parent.relative_to("/")).stat()
                    if not os.path.samestat(server_parent, parent):
                        continue
                    for fd in (entry / "fd").iterdir():
                        try:
                            owns_socket = os.readlink(fd) in listeners
                        except FileNotFoundError:
                            continue
                        if owns_socket and not path.exists():
                            signal.pidfd_send_signal(with_pid, signal.SIGUSR1)
                            return True
                finally:
                    os.close(with_pid)
            except OSError:
                continue
    except OSError:
        pass
    return False


def list_sessions(recover=False, format_string=SESSION_FORMAT):
    args = ("list-sessions", "-F", format_string)
    result = tmux(*args)
    if recover and result.returncode:
        # Use the client-reported path so TMPDIR/TMUX_TMPDIR and tmux's compiled
        # socket directory cannot send us looking for the wrong server.
        missing = re.fullmatch(r"(?:error connecting to (/.+) \(No such file or directory\)|"
                               r"no server running on (/.+))", result.stderr.strip())
        path = Path(missing[1] or missing[2]) if missing else None
        if path is not None and path.name == TMUX[-1] and restore_socket(path):
            log(f"Asked tmux to recreate {path}")
            for _ in range(10):
                time.sleep(0.05)
                result = tmux(*args)
                if result.returncode == 0:
                    break
    return result


def parse_sessions(output):
    sessions = {}
    hostname = socket.gethostname()
    # Only a newline ends a record, not Unicode line or paragraph separators.
    for line in output.split("\n"):
        fields = line.split("\t", 7)
        if len(fields) != 8:
            continue
        path, activity, name, attached, sid, generation, pending, title = fields
        if (not path.startswith("/") or not activity.isascii() or not activity.isdecimal()
                or not re.fullmatch(r"\$[0-9]+", sid) or not re.fullmatch(r"[0-9]+:[0-9]+", generation)
                or not name or any(ord(char) < 32 or ord(char) == 127 for char in path + name)):
            continue
        # Strip leading status glyphs. The default hostname is not a topic.
        title = re.sub(r"^[^\w(\[]+", "", title).strip()
        # Legacy boolean flags cannot authorize an unknown process.
        token = pending if re.fullmatch(r"%[0-9]+:[1-9][0-9]*", pending) else ""
        sessions.setdefault(os.path.realpath(path), []).append(
            Session(int(activity), name, attached != "0", "" if title == hostname else title,
                    sid, generation, bool(token), token))
    for entries in sessions.values():
        entries.sort(key=lambda entry: (entry.activity, int(entry.id[1:])), reverse=True)
    return sessions


def matching_session(entries, sid, name):
    return next((entry for entry in entries if entry.id == sid and entry.name == name), None)


def in_agent_server():
    current = os.environ.get("TMUX", "").split(",", 1)[0]
    if not current or not shutil.which("tmux"):
        return False
    try:
        result = subprocess.run([*TMUX, "display-message", "-p", "#{socket_path}"],
                                capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == current


def run_in_tmux(name, command):
    """Run an agent command in the dedicated tmux server, falling back cleanly if tmux is absent."""
    executable = shutil.which(command[0]) if command else None
    if not executable:
        raise FileNotFoundError(command[0] if command else name)
    command = [executable, *command[1:]]
    if not shutil.which("tmux") or in_agent_server():
        os.execv(executable, command)
        return
    suffix = re.sub(r"[^A-Za-z0-9_-]", "_", Path.cwd().name)[:64] or "home"
    base = f"{name}-{suffix}"
    listing = list_sessions(recover=True, format_string="#{session_name}")
    existing = set(listing.stdout.splitlines()) if listing.returncode == 0 else set()
    env, unset = [], []
    local_bin = str(Path.home() / ".local" / "bin")
    path = os.environ.get("PATH", "")
    if local_bin not in path.split(os.pathsep):
        os.environ["PATH"] = local_bin + (os.pathsep + path if path else "")
    for key in ("PATH", "WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "XDG_SESSION_ID",
                "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
                "SSH_AUTH_SOCK", "COLORTERM", "TERM_PROGRAM", "CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        if key in os.environ:
            env += ["-e", f"{key}={os.environ[key]}"]
        else:
            # Drop server leftovers without turning absent XDG paths into empty paths.
            unset += ["-u", key]
    env_bin = shutil.which("env") or "/usr/bin/env"
    scope = []
    if listing.returncode and sys.platform == "linux" and shutil.which("systemd-run"):
        scope = ["systemd-run", "--user", "--scope", "--quiet", "--collect",
                 f"--unit=agents-tmux-{os.getpid()}", "--"]
    # tmux expands -c as a format, even when passed as a separate argv item.
    directory = os.getcwd().replace("#", "##")
    n = 1
    while True:
        session = base if n == 1 else f"{base}-{n}"
        n += 1
        if session in existing:
            continue
        argv = [*scope, *TMUX, "new-session", "-d", "-s", session, "-c", directory, *env,
                "--", env_bin, *unset, *command]
        result = subprocess.run(argv, capture_output=True, text=True)
        if result.returncode == 0:
            break
        if f"duplicate session: {session}" not in result.stderr.splitlines():
            sys.stderr.write(result.stderr)
            result.check_returncode()
        scope = []  # The conflicting session proves a server already exists.
    subprocess.run([*TMUX, "bind-key", "-n", "C-z", "display-message",
                    "Ctrl+Z is off in agent sessions (nothing to fg back to)"], check=False)
    os.environ.pop("TMUX", None)
    os.environ.pop("TMUX_PANE", None)
    os.execvp("tmux", [*TMUX, "attach-session", "-t", f"={session}"])


def session_condition(sid, generation):
    # Both values come from the strict numeric fields validated in parse_sessions.
    return "#{==:#{session_id}:#{pid}:#{session_created}," + sid + ":" + generation + "}"


def attach(directory, sid, name, generation):
    """Run the tmux client on the terminal PTY and keep the window open on failure."""
    try:
        result = list_sessions(recover=True)
        if result.returncode:
            raise ValueError(result.stderr.strip() or f"tmux exited with status {result.returncode}")
        entries = parse_sessions(result.stdout).get(os.path.realpath(directory), [])
        target = matching_session(entries, sid, name)
        if target is None or target.generation != generation:
            raise ValueError("The session changed or is no longer live in this directory.")
        # A server restart between listing and attaching can recycle the session id.
        condition = session_condition(target.id, target.generation)
        command = shlex.join(["attach-session", "-t", target.id])
        result = subprocess.run([*TMUX, "if-shell", "-F", "-t", target.id, condition, command, REFUSED],
                                env=tmux_env(), stderr=subprocess.PIPE, text=True, errors="replace")
        if result.returncode == 0:
            return 0
        reason = result.stderr.strip() or f"tmux exited with status {result.returncode}. Check the live session."
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        reason = str(error)
    message = f"Cannot attach to {name}: {reason}"
    print(message, file=sys.stderr)
    log(message)
    try:
        result = list_sessions()
        entries = parse_sessions(result.stdout).get(os.path.realpath(directory), [])
        summary = (", ".join(entry.name for entry in entries) or "none") if not result.returncode else "unavailable"
    except (OSError, subprocess.TimeoutExpired):
        summary = "unavailable"
    print(f"Live sessions in {directory}: {summary}", file=sys.stderr)
    try:
        input("Press Enter to close. ")
    except (EOFError, KeyboardInterrupt):
        pass
    return 1


def notify(message):
    log(message)
    try:
        subprocess.run(["notify-send", "--hint=boolean:suppress-sound:true", "--", "Agent session", message],
                       capture_output=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        pass


def agent_pane(sid, tool):
    result = tmux("list-panes", "-s", "-t", sid, "-F", "#{pane_id}\t#{pane_pid}\t#{pane_dead}\t#{pane_start_command}")
    if result.returncode:
        return None
    for line in result.stdout.split("\n"):
        fields = line.split("\t", 3)
        if (len(fields) != 4 or fields[2] != "0" or not re.fullmatch(r"%[0-9]+", fields[0])
                or not re.fullmatch(r"[1-9][0-9]*", fields[1])):
            continue
        try:
            argv = shlex.split(fields[3])
        except ValueError:
            continue
        if argv and Path(argv[0]).name == "env":
            # Strip env wrapper inserted before the actual agent command.
            argv = argv[1:]
            while argv[:1] == ["-u"] and len(argv) >= 2:
                argv = argv[2:]
        if argv and Path(argv[0]).name == tool:
            return fields[0], fields[1]
    return None


def verified_sessions(output):
    sessions = parse_sessions(output)
    for entries in sessions.values():
        for index, entry in enumerate(entries):
            if entry.stop_pending and agent_pane(entry.id, entry.tool) != tuple(entry.pending_token.split(":")):
                entries[index] = entry._replace(stop_pending=False, pending_token="")
    return sessions


def end_session(directory, sid, name, generation, force, expected_token=""):
    def current():
        result = list_sessions(recover=True)
        if result.returncode:
            # No server normally means its last session just ended.
            if result.stderr.startswith("no server running on ") or "No such file or directory" in result.stderr:
                return None
            raise ValueError(result.stderr.strip() or f"tmux exited with status {result.returncode}")
        entries = verified_sessions(result.stdout).get(os.path.realpath(directory), [])
        target = matching_session(entries, sid, name)
        return target if target is not None and target.generation == generation else None

    def guarded(*command, pane=None):
        # Check again inside tmux. A restart can recycle ids between client
        # calls, including the pane id used for the second Ctrl+C.
        condition = session_condition(sid, generation)
        if force:
            condition = "#{&&:" + condition + ",#{==:#{" + STOP_PENDING + "}," + session.pending_token + "}}"
        target = sid
        if pane:
            # move-pane can change the owner, and respawn-pane can reuse both
            # ids. Check the original process and its owner inside tmux.
            target, pid = pane
            identity = "#{pane_id}:#{pane_pid}:#{pane_dead}"
            expected = target + ":" + pid + ":0"
            condition = "#{&&:" + condition + ",#{==:" + identity + "," + expected + "}}"
        # A leading % followed by a colon-bearing token is a tmux parser
        # directive even though shlex considers it safe without quotes.
        action = shlex.join(command)
        if command[0] == "set-option":
            action = shlex.join(command[:-1]) + " '" + command[-1] + "'"
        result = tmux("if-shell", "-F", "-t", target, condition, action, REFUSED)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "Session or pane changed. Action refused.")

    def exited(pane):
        # A split can outlive the agent. Check all sessions to distinguish
        # disappearance from move-pane. Never adopt a replacement process.
        result = tmux("list-panes", "-a", "-F", "#{pane_id}\t#{session_id}\t#{pane_pid}\t#{pane_dead}")
        if result.returncode:
            if current() is None:
                return True
            raise ValueError(result.stderr.strip() or "Cannot verify the original pane.")
        for line in result.stdout.splitlines():
            fields = line.split("\t")
            if len(fields) != 4 or fields[0] != pane[0]:
                continue
            if fields[1:3] != [sid, pane[1]]:
                raise ValueError("The agent pane moved or restarted. Action refused.")
            return fields[3] == "1"
        return True

    try:
        session = current()
        if (session is None or force != session.stop_pending
                or (force and expected_token != session.pending_token)):
            notify(f"{name} changed or is no longer live. Nothing was closed.")
            return 1
        if force:
            guarded("kill-session", "-t", sid, pane=tuple(session.pending_token.split(":")))
            return 0
        # Pin the pane that actually started the agent. Do not interrupt a shell
        # in a split, or switch targets if the first Ctrl+C closes the pane.
        pane = agent_pane(sid, session.tool)
        if not pane:
            raise ValueError("No matching agent process. Nothing was closed.")
        deadline = time.monotonic() + 10
        guarded("send-keys", "-t", pane[0], "C-c", pane=pane)
        time.sleep(0.5)
        try:
            guarded("send-keys", "-t", pane[0], "C-c", pane=pane)
        except ValueError:
            # The agent can exit between the first and second interrupts.
            if exited(pane):
                return 0
            raise
        while time.monotonic() < deadline:
            if exited(pane):
                return 0
            time.sleep(0.25)
        if exited(pane):
            return 0
        try:
            guarded("set-option", "-t", sid, STOP_PENDING, ":".join(pane), pane=pane)
        except ValueError:
            if exited(pane):
                return 0
            raise
        notify(f"{name} did not exit. Open Actions again to offer Force close.")
        return 1
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        notify(f"Could not end {name}: {error}")
        return 1

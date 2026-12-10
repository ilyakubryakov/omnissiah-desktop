import contextlib
import fcntl
import json
import os
from pathlib import Path
import tempfile

@contextlib.contextmanager
def file_lock(path, *, mode=0o600):
    lock_path = Path(path) if str(path).endswith('.lock') else Path(str(path) + '.lock')
    lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, mode)
    with os.fdopen(fd, 'a+') as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield handle
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

def locked_atomic_write(path, data, *, lock_path=None, mode=0o600, **write_options):
    with file_lock(lock_path or path):
        atomic_write(path, data, mode=mode, **write_options)

def locked_atomic_update(path, transform, *, default=None, value_type=None,
                         lock_path=None, mode=0o600, **write_options):
    with file_lock(lock_path or path):
        current = read_json(path, default, value_type=value_type)
        updated = transform(current)
        write_json(path, updated, mode=mode, **write_options)
        return updated

def atomic_write(path, data, *, replace=True, mode=None, parent_mode=0o777,
                 fsync=False, fsync_parent=False, encoding='utf-8'):
    path = Path(path)
    if isinstance(data, str):
        data = data.encode(encoding)
    if parent_mode is not None:
        path.parent.mkdir(parents=True, exist_ok=True, mode=parent_mode)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            if mode is not None:
                os.fchmod(stream.fileno(), mode)
            if fsync or fsync_parent:
                stream.flush()
                os.fsync(stream.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
        if fsync_parent:
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)

def read_json(path, default=None, *, value_type=None, encoding=None):
    try:
        value = json.loads(Path(path).read_text(encoding=encoding))
    except (OSError, ValueError):
        return default
    return value if value_type is None or isinstance(value, value_type) else default

def write_json(path, value, *, newline=False, ensure_ascii=True, indent=None,
               separators=None, allow_nan=True, **write_options):
    text = json.dumps(value, ensure_ascii=ensure_ascii, indent=indent,
                      separators=separators, allow_nan=allow_nan)
    atomic_write(path, text + ('\n' if newline else ''), **write_options)

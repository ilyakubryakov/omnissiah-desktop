import os
from pathlib import Path
import re

from oninix_files import write_json

LAUNCHER_MATCH = '--match=type=signal,interface=com.canonical.Unity.LauncherEntry,member=Update'
OWNER_MATCH = '--match=type=signal,sender=org.freedesktop.DBus,interface=org.freedesktop.DBus,member=NameOwnerChanged'
DESKTOP_ID = re.compile(r'application://([A-Za-z0-9._+-]{1,200})\.desktop')
UNIQUE_NAME = re.compile(r':\d+\.\d+')

def cache_path():
    root = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    return root / 'oninix/comms-unread.json'

class Unread:
    def __init__(self, path=None):
        self.path = cache_path() if path is None else path
        self.entries = {}
        self.last = None
        self.publish()

    def publish(self):
        counts = {app: count for app, (_, count, visible) in self.entries.items() if count > 0 and visible}
        if counts != self.last:
            write_json(self.path, {'launcher': counts}, newline=True)
            self.last = counts

    def feed(self, message):
        if message.get('type') != 'signal':
            return
        interface, member = message.get('interface'), message.get('member')
        values = (message.get('payload') or {}).get('data')
        if not isinstance(values, list):
            return
        if interface == 'com.canonical.Unity.LauncherEntry' and member == 'Update' and len(values) == 2:
            uri, fields = values
            sender = message.get('sender') or ''
            match = DESKTOP_ID.fullmatch(uri) if isinstance(uri, str) else None
            if not match or not UNIQUE_NAME.fullmatch(sender) or not isinstance(fields, dict):
                return
            app = match[1].casefold()
            owner, count, visible = self.entries.get(app, ('', 0, False))
            if owner != sender:
                count, visible = 0, False
            if 'count' in fields:
                field = fields['count']
                value = field.get('data') if isinstance(field, dict) else None
                if type(value) is not int:
                    return
                count = max(0, min(value, 2**31 - 1))
            if 'count-visible' in fields:
                field = fields['count-visible']
                value = field.get('data') if isinstance(field, dict) else None
                if type(value) is not bool:
                    return
                visible = value
            if app not in self.entries and len(self.entries) >= 1024:
                self.entries.pop(next(iter(self.entries)))
            self.entries[app] = (sender, count, visible)
        elif (interface == 'org.freedesktop.DBus' and member == 'NameOwnerChanged' and len(values) == 3
              and message.get('sender') == 'org.freedesktop.DBus'):
            name, old, new = values
            if not isinstance(name, str) or not UNIQUE_NAME.fullmatch(name) or name != old or new:
                return
            self.entries = {app: entry for app, entry in self.entries.items() if entry[0] != name}
        else:
            return
        self.publish()

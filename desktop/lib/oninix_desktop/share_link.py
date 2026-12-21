import asyncio
import json
import re
import sys
from urllib.parse import unquote, urlsplit, parse_qsl

PRIVATE_KEY = re.compile(
    r'token|password|passwd|secret|signature|api.?key|auth|credential|session|'
    r'(?:^|[^a-z0-9])(?:code|sig|key|jwt|sid|ticket|otp|access|pwd|pass|sso)(?:$|[^a-z0-9])', re.I)

def looks_signed(text):
    for token in re.findall(r'[A-Za-z0-9_=-]{28,}', text):
        if len(set(token)) >= 15 and re.search(r'[A-Z0-9]', token) or re.fullmatch(r'[0-9a-f]{32,}', token, re.I):
            return True
    return False

def valid(url):
    if not isinstance(url, str) or not 1 <= len(url) <= 4096 or any(
            c.isspace() or not c.isprintable() or c == '\\' for c in url):
        return False
    try:
        parts = urlsplit(url)
        if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None or '%' in parts.netloc:
            return False
        if parts.port == 0:
            return False
        if looks_signed(unquote(parts.path)) or re.search(
                r'/(?:token|auth|reset-password|invite|credential|secret|otp|session)/[^/]+', unquote(parts.path), re.I):
            return False
        for section in (parts.query, parts.fragment):
            section = unquote(section).replace('?', '&').replace(';', '&')
            if looks_signed(section) or any(PRIVATE_KEY.search(key)
                    for key, _ in parse_qsl(section, keep_blank_values=True)):
                return False
    except ValueError:
        return False
    return True

async def send(request):
    from dbus_next import Message, MessageFlag, MessageType
    from dbus_next.aio import MessageBus
    ident, url = request['id'], request['url']
    if not re.fullmatch(r'[A-Za-z0-9_]{1,128}', ident) or not valid(url):
        return False
    bus = await MessageBus().connect()
    try:
        result = await bus.call(Message(destination='org.kde.kdeconnect', flags=MessageFlag.NO_AUTOSTART,
            path='/modules/kdeconnect/devices/' + ident + '/share', interface='org.kde.kdeconnect.device.share',
            member='shareUrls', signature='as', body=[[url]]))
        return result.message_type == MessageType.METHOD_RETURN
    finally:
        bus.disconnect()

if __name__ == '__main__':
    try:
        ok = asyncio.run(asyncio.wait_for(send(json.loads(sys.stdin.buffer.read(32768))), timeout=8))
    except Exception:
        ok = False
    sys.exit(0 if ok else 1)

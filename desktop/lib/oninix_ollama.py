import http.client
import json

def models(*, running=False):
    conn = http.client.HTTPConnection('127.0.0.1', 11434, timeout=0.5)
    limit = 1024 * 1024
    try:
        conn.request('GET', '/api/ps' if running else '/api/tags')
        reply = conn.getresponse()
        if reply.status != 200:
            return None
        payload = reply.read(limit + 1)
        if len(payload) > limit:
            return None
        data = json.loads(payload)
        rows = data.get('models') if isinstance(data, dict) else None
        if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
            return rows
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        conn.close()

import json
from pathlib import Path
import re

from . import state as wall_state

def vdf_paths(text):
    return [Path(m.replace('\\\\', '\\')) for m in re.findall(r'"path"\s+"([^"]+)"', text)]

def libraries():
    roots = []
    for root in wall_state.STEAM_ROOTS:
        vdf = root / 'steamapps/libraryfolders.vdf'
        try:
            roots += vdf_paths(vdf.read_text(errors='replace'))
        except OSError:
            continue
    roots += wall_state.STEAM_ROOTS
    seen, out = set(), []
    for root in roots:
        try:
            key = root.resolve()
        except OSError:
            continue
        if key not in seen and (root / 'steamapps').is_dir():
            seen.add(key)
            out.append(root)
    return out

def app_dir():
    for root in libraries():
        path = root / 'steamapps/common/wallpaper_engine'
        if (path / 'assets').is_dir():
            return path
    return None

def workshop_dirs():
    return [d for d in (root / 'steamapps/workshop/content' / wall_state.APPID for root in libraries()) if d.is_dir()]

def inside(folder, name):
    if not isinstance(name, str) or not name or '\0' in name:
        return None
    try:
        root = folder.resolve()
        path = (folder / name).resolve()
    except (OSError, RuntimeError):
        return None
    return path if path.is_relative_to(root) and path.is_file() else None

def project_item(folder):
    try:
        project = json.loads((folder / 'project.json').read_text(encoding='utf-8-sig'))
        updated = int(folder.stat().st_mtime)
    except (OSError, ValueError):
        return None
    if not isinstance(project, dict):
        return None
    kind = str(project.get('type', '')).strip().lower()
    preview = inside(folder, project.get('preview'))
    preview = preview if preview and preview.suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.webp'} else None
    video = inside(folder, project.get('file'))
    video = video if video and video.suffix.lower() in {'.mp4', '.webm', '.mkv', '.mov', '.avi', '.m4v'} else None
    tags = [str(t) for t in project.get('tags') or [] if isinstance(t, (str, int))] if isinstance(project.get('tags'), list) else []
    item = {
        'id': folder.name,
        'title': str(project.get('title') or folder.name),
        'type': kind or 'unknown',
        'preview': str(preview) if preview else '',
        'tags': tags,
        'rating': str(project.get('contentrating') or ''),
        'supported': True,
        'reason': '',
        'path': str(folder),
        'file': str(video) if video else '',
        'updated': updated,
    }
    if kind not in wall_state.RENDERABLE:
        item.update(supported=False, reason=f'{kind or "Unknown"} wallpapers do not run on Linux')
    elif kind == 'video' and not video:
        item.update(supported=False, reason='Video file is missing')
    return item

def library():
    items = []
    folders = []
    for root in workshop_dirs():
        try:
            folders += [d for d in root.iterdir() if d.is_dir()]
        except OSError:
            continue
    app = app_dir()
    if app and (app / 'projects/defaultprojects').is_dir():
        try:
            folders += [d for d in (app / 'projects/defaultprojects').iterdir() if d.is_dir()]
        except OSError:
            pass
    for folder in folders:
        item = project_item(folder)
        if item:
            items.append(item)
    items.sort(key=lambda i: i['updated'], reverse=True)
    return items

def find_item(item_id):
    for item in library():
        if item['id'] == str(item_id):
            return item
    return None

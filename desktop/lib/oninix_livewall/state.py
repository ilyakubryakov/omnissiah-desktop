import os
from pathlib import Path

APPID = '431960'
HOME = Path.home()
STATE_DIR = Path(os.environ.get('XDG_STATE_HOME', str(HOME / '.local/state')))
CONFIG = STATE_DIR / 'theme/livewall.json'
STATUS = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'oninix-livewall/status.json'
RUNTIME = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'oninix-livewall'
KEY_CACHE = RUNTIME / 'webapi-key'
KEY_FILE = STATE_DIR / 'oninix/livewall/steam-webapi-key'
CACHE = Path(os.environ.get('XDG_CACHE_HOME', str(HOME / '.cache'))) / 'oninix/livewall'
MODE_FILE = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / 'oninix-desktop/mode.json'
STEAM_ROOTS = [HOME / '.local/share/Steam', HOME / '.steam/steam']
QUERY_URL = 'https://api.steampowered.com/IPublishedFileService/QueryFiles/v1/'

TYPES = ['Scene', 'Video', 'Web', 'Application']
RATINGS = ['Everyone', 'Questionable', 'Mature']
GENRES = ['Abstract', 'Animal', 'Anime', 'Cartoon', 'CGI', 'Cyberpunk', 'Fantasy', 'Game',
          'Girls', 'Guys', 'Landscape', 'Medieval', 'Memes', 'MMD', 'Music', 'Nature',
          'Pixel art', 'Relaxing', 'Retro', 'Sci-Fi', 'Sports', 'Technology', 'Television',
          'Vehicle', 'Unspecified']
RESOLUTIONS = ['1920 x 1080', '2560 x 1440', '3840 x 2160', '2560 x 1080', '3440 x 1440',
               '5120 x 1440', 'Dynamic resolution', 'Other resolution']
MISC = ['Audio responsive', 'Customizable']
SORTS = {'trend': 3, 'newest': 1, 'top': 0, 'subscribed': 9, 'updated': 21}
RENDERABLE = {'video', 'scene', 'web'}
VIDEO_FORMATS = 'mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi'
IMAGE_FORMATS = 'png_pipe,jpeg_pipe,gif,webp_pipe,image2'

class Fail(Exception):
    pass

class Deferred(Fail):
    pass

class NoVram(Deferred):
    pass

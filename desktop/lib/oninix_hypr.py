import json
import subprocess

def argv(*args, binary='hyprctl'):
    return [binary, *args]

def run(*args, binary='hyprctl', **options):
    return subprocess.run(argv(*args, binary=binary), **options)

def check_output(*args, binary='hyprctl', **options):
    return subprocess.check_output(argv(*args, binary=binary), **options)

def query(*args, json_last=False, binary='hyprctl', **options):
    flags = (*args, '-j') if json_last else ('-j', *args)
    return json.loads(check_output(*flags, binary=binary, **options))

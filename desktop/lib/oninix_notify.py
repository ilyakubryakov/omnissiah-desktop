import subprocess

def argv(*args, binary='notify-send'):
    return [binary, *args]

def send(*args, binary='notify-send', **options):
    return subprocess.run(argv(*args, binary=binary), **options)

def spawn(*args, binary='notify-send', **options):
    return subprocess.Popen(argv(*args, binary=binary), **options)

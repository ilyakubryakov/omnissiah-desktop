import re
import shlex

_SHELL_TOKEN = re.compile(r""" +|\||(?:[\w./:@%+,=\-]+|'[^']*'|"[^"\\$`!]*")+""")

def tokenize(command, punctuation_chars=';&|', *, comments=True):
    lexer = shlex.shlex(command, posix=True, punctuation_chars=punctuation_chars)
    lexer.whitespace_split = True
    if not comments:
        lexer.commenters = ''
    return list(lexer)

def split_commands(command, separators=';&|', *, comments=True):
    punctuation = set(separators)
    parts, current = [], []
    for token in tokenize(command, separators, comments=comments):
        if token and set(token) <= punctuation:
            if current:
                parts.append(current)
            current = []
        else:
            current.append(token)
    if current:
        parts.append(current)
    return parts

def literal_pipeline(command):
    segments = [[]]
    end = 0
    for token in _SHELL_TOKEN.finditer(command):
        if token.start() != end:
            return None
        end = token.end()
        word = token[0]
        if word == "|":
            if not segments[-1]:
                return None
            segments.append([])
        elif not word.startswith(" "):
            segments[-1].append(shlex.split(word)[0])
    if end == len(command) and segments[-1]:
        return segments
    return None

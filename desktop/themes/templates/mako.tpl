# theme:out=mako.conf
max-history=50
default-timeout=7000

[urgency=critical]
default-timeout=0
ignore-timeout=1

[actionable=0]
on-notify=exec sh -c '[ -n "$XDG_RUNTIME_DIR" ] && touch "$XDG_RUNTIME_DIR/oninix-mako-notify"'
invisible=1

[actionable=1]
on-notify=exec sh -c '[ -n "$XDG_RUNTIME_DIR" ] && touch "$XDG_RUNTIME_DIR/oninix-mako-notify"'
invisible=1

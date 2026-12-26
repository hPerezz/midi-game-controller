"""Understand the key a person types, like "w", "space" or "left click"."""

SPECIAL = {
    "space", "enter", "tab", "esc", "shift", "ctrl", "alt", "cmd", "backspace", "delete",
    "up", "down", "left", "right", "home", "end", "page_up", "page_down", "caps_lock",
    *(f"f{number}" for number in range(1, 13)),
}
# Names shown on the screen, when they differ from the ones in the files.
SHOWN = {
    "space": "espaço", "up": "seta pra cima", "down": "seta pra baixo",
    "left": "seta esquerda", "right": "seta direita",
}
ALIASES = {
    **{shown: key for key, shown in SHOWN.items()},
    "espaco": "space", "barra de espaço": "space", "barra de espaco": "space",
    "seta cima": "up", "seta baixo": "down", "seta pra esquerda": "left", "seta pra direita": "right",
    "escape": "esc", "return": "enter", "control": "ctrl", "command": "cmd", "option": "alt",
    "spacebar": "space", "page up": "page_up", "page down": "page_down", "caps lock": "caps_lock",
    "up arrow": "up", "down arrow": "down", "left arrow": "left", "right arrow": "right",
}
# The first name of each one is the one shown.
MOUSE = {
    "clique esquerdo": {"mouse": "left"}, "clique direito": {"mouse": "right"},
    "clique do meio": {"mouse": "middle"},
    "mouse x": {"mouse_move": "x"}, "mouse y": {"mouse_move": "y"},
    "rolar pra cima": {"scroll": 1}, "rolar pra baixo": {"scroll": -1},
    "left click": {"mouse": "left"}, "right click": {"mouse": "right"},
    "middle click": {"mouse": "middle"},
    "scroll up": {"scroll": 1}, "scroll down": {"scroll": -1},
}
KINDS = ("key", "mouse", "mouse_move", "scroll")


def parse(text):
    """Return what to send, like {"key": "w"}, or None if it is not a key."""
    text = " ".join(text.lower().split())
    if text in MOUSE:
        return dict(MOUSE[text])
    text = ALIASES.get(text, text)
    if len(text) == 1 or text in SPECIAL:
        return {"key": text}
    return None


def sends(item):
    """Keep only the part of an action or binding that says what is sent."""
    return {kind: item[kind] for kind in KINDS if kind in item}


def name(item):
    """The key as a person would type it."""
    output = sends(item)
    if "key" in output:
        return SHOWN.get(output["key"], output["key"].replace("_", " "))
    return next((text for text, value in MOUSE.items() if value == output), str(output))

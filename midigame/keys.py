"""Understand the key a person types, like "w", "space" or "left click"."""

SPECIAL = {
    "space", "enter", "tab", "esc", "shift", "ctrl", "alt", "cmd", "backspace", "delete",
    "up", "down", "left", "right", "home", "end", "page_up", "page_down", "caps_lock",
    *(f"f{number}" for number in range(1, 13)),
}
ALIASES = {
    "escape": "esc", "return": "enter", "control": "ctrl", "command": "cmd", "option": "alt",
    "espaço": "space", "espaco": "space", "spacebar": "space", "space bar": "space",
    "page up": "page_up", "page down": "page_down", "caps lock": "caps_lock",
    "arrow up": "up", "arrow down": "down", "arrow left": "left", "arrow right": "right",
    "up arrow": "up", "down arrow": "down", "left arrow": "left", "right arrow": "right",
}
MOUSE = {
    "left click": {"mouse": "left"}, "right click": {"mouse": "right"},
    "middle click": {"mouse": "middle"},
    "mouse x": {"mouse_move": "x"}, "mouse y": {"mouse_move": "y"},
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
        return output["key"].replace("_", " ")
    return next((text for text, value in MOUSE.items() if value == output), str(output))

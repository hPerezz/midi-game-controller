"""Load, check and save the JSON files in controllers/, games/ and mappings/."""
import json
import re
from pathlib import Path

from . import keys

ROOT = Path(__file__).resolve().parent.parent
CONTROL_TYPES = ("button", "fader", "jog")
MIDI_KINDS = ("note", "cc", "pitch")


class ProfileError(Exception):
    """A profile file is missing or has a mistake in it."""


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value, low, high):
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _need(condition, where, problem):
    if not condition:
        raise ProfileError(f"{where}: {problem}")


def _read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ProfileError(f"{path} does not exist") from None
    except json.JSONDecodeError as error:
        raise ProfileError(f"{path}: invalid JSON ({error})") from None
    _need(isinstance(data, dict), path, "must be a JSON object")
    return data


def check_controller(data, where):
    _need(isinstance(data.get("name"), str), where, "needs a name")
    _need(isinstance(data.get("ports"), list) and data["ports"]
          and all(isinstance(p, str) and p for p in data["ports"]),
          where, "ports must list at least one text to look for in the MIDI port name")
    _need(isinstance(data.get("controls"), dict), where, "needs controls")
    for name, control in data["controls"].items():
        at = f"{where}: control '{name}'"
        _need(isinstance(control, dict), at, "must be an object")
        _need(control.get("type") in CONTROL_TYPES, at, f"type must be one of {CONTROL_TYPES}")
        _need(control.get("midi") in MIDI_KINDS, at, f"midi must be one of {MIDI_KINDS}")
        channel = control.get("channel")
        _need(channel is None or _is_int(channel, 1, 16), at, "channel must be 1-16, or null for any")
        if control["midi"] != "pitch":
            _need(_is_int(control.get("number"), 0, 127), at, "number must be 0-127")
        if control["type"] == "jog":
            _need(control["midi"] == "cc", at, "a jog must use cc")
            _need(control.get("encoding", "center64") in ("center64", "twos_complement"),
                  at, "encoding must be center64 or twos_complement")


def check_game(data, where):
    _need(isinstance(data.get("name"), str), where, "needs a name")
    _need(isinstance(data.get("actions"), dict), where, "needs actions")
    for name, action in data["actions"].items():
        at = f"{where}: action '{name}'"
        _need(isinstance(action, dict), at, "must be an object")
        check_sends(action, at)


def check_sends(item, at):
    kinds = list(keys.sends(item))
    _need(len(kinds) == 1, at, f"needs exactly one of {keys.KINDS}")
    value = item[kinds[0]]
    if kinds[0] == "key":
        _need(isinstance(value, str) and value, at, "key must be a key name")
    elif kinds[0] == "mouse":
        _need(value in ("left", "right", "middle"), at, "mouse must be left, right or middle")
    elif kinds[0] == "mouse_move":
        _need(value in ("x", "y"), at, "mouse_move must be x or y")
    else:
        _need(_is_int(value, -100, 100) and value != 0, at, "scroll must be a whole number, not 0")


def action_of(binding, game):
    """A binding points to a game action, or says directly which key it sends."""
    return game["actions"].get(binding["action"]) if "action" in binding else binding


def check_mapping(data, controller, game, where):
    _need(isinstance(data.get("bindings"), list), where, "needs bindings")
    for index, binding in enumerate(data["bindings"], 1):
        at = f"{where}: binding {index}"
        _need(isinstance(binding, dict), at, "must be an object")
        control = controller["controls"].get(binding.get("control"))
        action = action_of(binding, game)
        _need(control is not None, at, f"unknown control '{binding.get('control')}'")
        _need(action is not None, at, f"unknown action '{binding.get('action')}'")
        check_sends(action, at)
        if "mouse_move" in action:
            _need(control["type"] != "button", at, "a button cannot move the mouse, use a jog or fader")
            _need(_is_number(binding.get("sensitivity", 1)), at, "sensitivity must be a number")
        elif control["type"] == "fader":
            _need(("above" in binding) != ("below" in binding), at, "a fader needs either above or below")
            for field in ("above", "below", "hysteresis"):
                _need(_is_number(binding.get(field, 0)), at, f"{field} must be a number")
        elif control["type"] == "jog":
            _need(binding.get("turn") in ("left", "right"), at, "a jog needs turn: left or right")


def _load_folder(folder, check):
    result = {}
    for path in sorted((ROOT / folder).glob("*.json")):
        data = _read(path)
        check(data, path.relative_to(ROOT))
        result[path.stem] = data
    return result


def controllers():
    return _load_folder("controllers", check_controller)


def games():
    return _load_folder("games", check_game)


def mappings():
    """Return {"controller/name": mapping}, with every reference checked."""
    all_controllers, all_games, result = controllers(), games(), {}
    for path in sorted((ROOT / "mappings").glob("*/*.json")):
        data, where = _read(path), path.relative_to(ROOT)
        _need(data.get("controller") in all_controllers, where,
              f"unknown controller '{data.get('controller')}'")
        _need(data.get("game") in all_games, where, f"unknown game '{data.get('game')}'")
        check_mapping(data, all_controllers[data["controller"]], all_games[data["game"]], where)
        result[f"{path.parent.name}/{path.stem}"] = data
    return result


def progress(mapping, game):
    """Return (actions with a control, all actions of the game)."""
    return len({b["action"] for b in mapping["bindings"] if "action" in b}), len(game["actions"])


def save(folder, name, data):
    path = ROOT / folder / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path

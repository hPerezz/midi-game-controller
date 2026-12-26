"""Command line: menu, play, and the wizards that create profiles."""
import argparse
import sys
import time

from . import learn, outputs, ports, profiles
from .engine import Engine
from .profiles import ProfileError

TICK = 0.004  # seconds between mouse updates
KINDS = {"button": "Button or pad", "fader": "Fader, slider or knob", "jog": "Jog wheel or endless knob"}
CAPTURE_HINT = {
    "button": "Press it a few times.",
    "fader": "Move it all the way from one end to the other.",
    "jog": "Turn it slowly to the RIGHT.",
}


def choose(title, options, skip=None):
    """Ask for one of [(value, label)]. Returns None only when skip is given."""
    print(f"\n{title}")
    for number, (_, label) in enumerate(options, 1):
        print(f"  {number}. {label}")
    prompt = f"Number (Enter to {skip}): " if skip else "Number: "
    while True:
        answer = input(prompt).strip()
        if not answer and skip:
            return None
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1][0]
        print(f"Type a number from 1 to {len(options)}.")


def ask(question):
    while True:
        answer = input(question).strip()
        if answer:
            return answer


def confirm(question):
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def pick_port():
    found = ports.names()
    if not found:
        raise ProfileError("no MIDI controller found, check the cable and try again")
    return choose("Which MIDI port?", [(name, name) for name in found])


# --- Playing ----------------------------------------------------------------

def play(mapping_id, dry_run=False, any_port=False):
    mapping = profiles.mappings().get(mapping_id)
    if mapping is None:
        raise ProfileError(f"no mapping called '{mapping_id}', see: python midi_game.py list")
    controller = profiles.controllers()[mapping["controller"]]
    game = profiles.games()[mapping["game"]]

    port_names = [pick_port()] if any_port else ports.matching(controller)
    if not port_names:
        raise ProfileError(f"{controller['name']} not found. Connected: {ports.names() or 'nothing'}. "
                           "If it has another name, add --choose-port")

    engine = Engine(controller, game, mapping, outputs.create(game, dry_run))
    with ports.Inputs(port_names) as inputs:
        print(f"\nPlaying {game['name']} with {controller['name']}")
        for binding in mapping["bindings"]:
            print(f"  {controller['controls'][binding['control']].get('label', binding['control'])}"
                  f"{describe(binding)} -> {game['actions'][binding['action']].get('label', binding['action'])}")
        if controller.get("setup"):
            print(f"\nSetup: {controller['setup']}")
        print("\nSwitch to the game. Ctrl+C here to stop.")
        next_check = time.monotonic() + 1
        try:
            while True:
                for msg in inputs.pending():
                    engine.handle(msg)
                engine.tick()
                if time.monotonic() > next_check:
                    if not inputs.connected():
                        print("Controller disconnected.")
                        break
                    next_check = time.monotonic() + 1
                time.sleep(TICK)
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            engine.release_all()


def describe(binding):
    for field in ("above", "below", "turn"):
        if field in binding:
            return f" ({field} {binding[field]})"
    return ""


# --- Creating profiles --------------------------------------------------------

def new_controller():
    """Learn the controls of a connected controller and save them."""
    base = ports.base_name(pick_port())
    existing = next(((slug, data) for slug, data in profiles.controllers().items()
                     if any(text in base for text in data["ports"])), None)
    if existing and confirm(f"{existing[1]['name']} is already saved. Add controls to it?"):
        slug, data = existing
    else:
        while True:
            name = input(f"Controller name (Enter for '{base}'): ").strip() or base
            slug = profiles.slugify(name)
            if slug and (slug not in profiles.controllers() or confirm(f"Replace {slug}?")):
                break
        data = {"name": name, "ports": [base], "controls": {}}

    print("\nNow add the controls you want to use, one at a time.")
    with ports.Inputs(ports.matching(data)) as inputs:
        while True:
            label = input("\nControl name, like 'Left PLAY' (Enter to finish): ").strip()
            if not label:
                break
            kind = choose("What is it?", list(KINDS.items()))
            print(f"{CAPTURE_HINT[kind]} Waiting...")
            fields = learn.detect(kind, inputs.capture())
            if fields is None:
                print("I got no usable signal. Check the type, and that the controller is in MIDI mode.")
                continue
            key = profiles.slugify(label).replace("-", "_") or f"control_{len(data['controls']) + 1}"
            if key in data["controls"] and not confirm(f"Replace {key}?"):
                continue
            data["controls"][key] = {"label": label, "type": kind, **fields}
            print(f"Got it: {fields}")

    if not data["controls"]:
        print("Nothing to save.")
        return None
    profiles.check_controller(data, slug)
    print(f"\nSaved {profiles.save('controllers', slug, data)}")
    return slug


def new_mapping(controller_id=None):
    """Choose which control does each action of a game, and save it."""
    controllers, games = profiles.controllers(), profiles.games()
    controller_id = controller_id or choose(
        "Which controller?", [(slug, data["name"]) for slug, data in controllers.items()])
    game_id = choose("Which game?", [(slug, data["name"]) for slug, data in games.items()])
    controller, game = controllers[controller_id], games[game_id]

    bindings = []
    for action_id, action in game["actions"].items():
        moves = "mouse_move" in action
        options = [(name, control.get("label", name)) for name, control in controller["controls"].items()
                   if not (moves and control["type"] == "button")]
        if not options:
            print(f"\n{action.get('label', action_id)}: needs a jog or fader, skipped.")
            continue
        control_id = choose(f"{action.get('label', action_id)}: which control?", options, skip="skip")
        if control_id is None:
            continue
        binding = {"action": action_id, "control": control_id}
        kind = controller["controls"][control_id]["type"]
        if moves:
            binding["sensitivity"] = ask_sensitivity()
        elif kind == "fader":
            binding.update(choose("When?", [
                ({"above": 19, "hysteresis": 9}, "Whenever it is up from zero"),
                ({"above": 74, "hysteresis": 5}, "In the upper part, above the center"),
                ({"below": 54, "hysteresis": 5}, "In the lower part, below the center")]))
        elif kind == "jog":
            binding["turn"] = choose("When?", [("left", "Turning left"), ("right", "Turning right")])
        bindings.append(binding)

    if not bindings:
        print("Nothing to save.")
        return None
    data = {"controller": controller_id, "game": game_id, "bindings": bindings}
    profiles.check_mapping(data, controller, game, "mapping")
    while True:
        name = profiles.slugify(input(f"\nMapping name (Enter for '{game_id}'): ").strip() or game_id)
        mapping_id = f"{controller_id}/{name}"
        path = profiles.ROOT / "mappings" / controller_id / f"{name}.json"
        if name and (not path.exists() or confirm(f"Replace {mapping_id}?")):
            break
    print(f"Saved {profiles.save('mappings', mapping_id, data)}")
    return mapping_id


def ask_sensitivity():
    while True:
        answer = input("Mouse sensitivity (Enter for 0.25, negative inverts): ").strip()
        try:
            return float(answer) if answer else 0.25
        except ValueError:
            print("Type a number, like 0.5.")


# --- Other commands -------------------------------------------------------------

def show_list():
    controllers, games = profiles.controllers(), profiles.games()
    print("Mappings:")
    for mapping_id, mapping in profiles.mappings().items():
        print(f"  {mapping_id}  ({controllers[mapping['controller']]['name']}, "
              f"{games[mapping['game']]['name']})")
    print("Controllers:", ", ".join(controllers))
    print("Games:", ", ".join(games))
    print("Connected MIDI ports:", ", ".join(ports.names()) or "none")


def monitor():
    """Print everything a controller sends."""
    base = ports.base_name(pick_port())
    with ports.Inputs(ports.matching({"ports": [base]})) as inputs:
        print("Move something. Ctrl+C to stop.")
        try:
            while True:
                for msg in inputs.pending():
                    print(msg)
                time.sleep(TICK)
        except KeyboardInterrupt:
            print("\nStopped.")


def menu(dry_run=False):
    controllers, games = profiles.controllers(), profiles.games()
    connected = {slug for slug, data in controllers.items() if ports.matching(data)}
    # Mappings for the connected controller come first.
    saved = sorted(profiles.mappings().items(), key=lambda item: item[1]["controller"] not in connected)
    options = []
    for mapping_id, mapping in saved:
        state = " [connected]" if mapping["controller"] in connected else ""
        options.append((mapping_id, f"{games[mapping['game']]['name']} on "
                                    f"{controllers[mapping['controller']]['name']} ({mapping_id}){state}"))
    options += [(new_mapping, "Create a mapping"), (new_controller, "Add a controller"),
                (monitor, "Show MIDI signals")]
    choice = choose("What do you want to do?", options, skip="quit")
    if choice is new_controller:
        slug = new_controller()
        if slug and confirm("Create a mapping for it now?"):
            new_mapping(slug)
    elif callable(choice):
        choice()
    elif choice:
        play(choice, dry_run)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Play games with a MIDI controller.")
    parser.add_argument("--dry-run", action="store_true", help="print the actions instead of sending them")
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("play", help="play with a saved mapping")
    run.add_argument("mapping", help="for example pioneer-xdj-xz/minecraft")
    run.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                     help="print the actions instead of sending them")
    run.add_argument("--choose-port", action="store_true", help="pick the MIDI port by hand")
    commands.add_parser("list", help="show saved mappings, controllers and games")
    commands.add_parser("new-controller", help="learn a controller")
    commands.add_parser("new-mapping", help="connect controls to game actions")
    commands.add_parser("monitor", help="show MIDI signals")
    args = parser.parse_args(argv)
    try:
        if args.command == "play":
            play(args.mapping, args.dry_run, args.choose_port)
        elif args.command:
            {"list": show_list, "new-controller": new_controller,
             "new-mapping": new_mapping, "monitor": monitor}[args.command]()
        else:
            menu(args.dry_run)
    except ProfileError as error:
        sys.exit(f"Error: {error}")
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")

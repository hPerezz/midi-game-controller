"""Command line: menu, play, and the screens that create profiles."""
import argparse
import sys
import time

from rich.live import Live
from rich.text import Text

from . import keys, learn, outputs, ports, profiles, ui
from .engine import Engine
from .profiles import ProfileError

TICK = 0.004      # seconds between mouse updates
REDRAW = 0.1      # seconds between screen updates while playing
FADER_ZONES = [
    ({"above": 19, "hysteresis": 9}, "Whenever it is up from zero"),
    ({"above": 74, "hysteresis": 5}, "In the upper part, above the center"),
    ({"below": 54, "hysteresis": 5}, "In the lower part, below the center"),
]
# Menu entries that are not a profile name.
BACK, SAVE, REMOVE, TYPE_KEY, OTHER_GAME = (object() for _ in range(5))


def label_of(items, name):
    return items[name].get("label", name)


def pick_port():
    found = ports.names()
    if not found:
        raise ProfileError("no MIDI controller found, check the cable and try again")
    return ui.select("Which MIDI port?", [(name, name) for name in found])


def key_name(binding, game):
    return keys.name(profiles.action_of(binding, game))


def target_name(binding, game):
    """What a binding does: the game action, or just the key."""
    if "action" in binding:
        return label_of(game["actions"], binding["action"])
    return f"Key: {keys.name(binding)}"


def describe(binding):
    if "turn" in binding:
        return f"turning {binding['turn']}"
    for field in ("above", "below"):
        if field in binding:
            return f"{field} {binding[field]}"
    if "sensitivity" in binding:
        return f"sensitivity {binding['sensitivity']}"
    return ""


# --- Playing ----------------------------------------------------------------

def play_table(engine, controller, game):
    """Show each binding, lighting up the ones in use."""
    table = ui.table(None, ("", controller["name"], game["name"], "Key", "Setting"))
    used = engine.in_use()
    for index, binding in enumerate(engine.bindings):
        on = index in used
        table.add_row(Text("●" if on else "○"),
                      Text(label_of(controller["controls"], binding["control"])),
                      Text(target_name(binding, game)),
                      Text(key_name(binding, game)),
                      Text(describe(binding), style="" if on else "dim"),
                      style=f"bold {ui.ACCENT}" if on else None)
    return table


def play(mapping_id, dry_run=False, any_port=False):
    mapping = get_mapping(mapping_id)
    controller = profiles.controllers()[mapping["controller"]]
    game = profiles.games()[mapping["game"]]

    port_names = [pick_port()] if any_port else ports.matching(controller)
    if not port_names:
        raise ProfileError(f"{controller['name']} not found. Connected: "
                           f"{', '.join(ports.names()) or 'nothing'}. "
                           "If it has another name, use: play <mapping> --choose-port")

    engine = Engine(controller, game, mapping, outputs.create(game, mapping, dry_run))
    with ports.Inputs(port_names) as inputs:
        lines = [mapped_line(mapping, game)]
        if controller.get("setup"):
            lines.append(f"Setup: {controller['setup']}")
        lines.append("Test mode: nothing is sent to the game. Ctrl+C to stop." if dry_run
                     else "Switch to the game. Ctrl+C here to stop.")
        ui.header(f"{game['name']} with {controller['name']}", *lines)

        now = time.monotonic()
        next_check, next_draw, drawn = now + 1, now, set()
        try:
            with Live(play_table(engine, controller, game), console=ui.console,
                      auto_refresh=False) as live:
                while True:
                    for msg in inputs.pending():
                        engine.handle(msg)
                    engine.tick()
                    now = time.monotonic()
                    if now > next_draw:
                        next_draw = now + REDRAW
                        if engine.in_use() != drawn:
                            drawn = engine.in_use()
                            live.update(play_table(engine, controller, game), refresh=True)
                    if now > next_check:
                        if not inputs.connected():
                            break
                        next_check = now + 1
                    time.sleep(TICK)
            ui.warn("Controller disconnected.")
        except KeyboardInterrupt:
            ui.success("Stopped.")
        finally:
            engine.release_all()


# --- Mappings -------------------------------------------------------------------

def get_mapping(mapping_id):
    mapping = profiles.mappings().get(mapping_id)
    if mapping is None:
        raise ProfileError(f"no mapping called '{mapping_id}', see: python midi_game.py list")
    return mapping


def pick_controller():
    """Return (id, controller) for the connected controller, saved or new."""
    controllers = profiles.controllers()
    if not ports.names():
        ui.warn("No controller connected, so you can only pick controls already saved.")
        slug = ui.select("Which controller?", [(slug, data["name"]) for slug, data in controllers.items()])
        return slug, controllers[slug]
    base = ports.base_name(pick_port())
    for slug, data in controllers.items():
        if any(text in base for text in data["ports"]):
            return slug, data
    slug = profiles.slugify(base) or "controller"
    while slug in controllers:
        slug += "-2"
    return slug, {"name": base, "ports": [base], "controls": {}}


def pick_game():
    games = profiles.games()
    game_id = ui.select("Which game?", [(slug, data["name"]) for slug, data in games.items()]
                        + [(OTHER_GAME, "Another game")])
    if game_id is not OTHER_GAME:
        return game_id, games[game_id]
    name = ui.text("Game name:", validate=lambda text: bool(profiles.slugify(text)) or "Type a name")
    game_id = profiles.slugify(name)
    return game_id, games.get(game_id, {"name": name, "actions": {}})


def new_mapping():
    """Choose a controller and a game, then the keys."""
    ui.header("Create a mapping", "Choose the keys you want, then the control for each one.")
    controller_id, controller = pick_controller()
    game_id, game = pick_game()
    mapping = {"controller": controller_id, "game": game_id, "bindings": []}
    if not edit_bindings(mapping, controller, game):
        return None
    while True:
        name = profiles.slugify(ui.text("Mapping name:", game_id) or game_id)
        mapping_id = f"{controller_id}/{name}"
        path = profiles.ROOT / "mappings" / controller_id / f"{name}.json"
        if name and (not path.exists() or ui.confirm(f"Replace {mapping_id}?")):
            break
    return save_mapping(mapping_id, mapping, controller, game)


def edit_mapping(mapping_id):
    mapping = get_mapping(mapping_id)
    controller = profiles.controllers()[mapping["controller"]]
    game = profiles.games()[mapping["game"]]
    if edit_bindings(mapping, controller, game):
        return save_mapping(mapping_id, mapping, controller, game)
    return None


def save_mapping(mapping_id, mapping, controller, game):
    profiles.check_controller(controller, mapping["controller"])
    profiles.check_mapping(mapping, controller, game, mapping_id)
    # New controls and games are saved along with the mapping that uses them.
    if profiles.controllers().get(mapping["controller"]) != controller:
        profiles.save("controllers", mapping["controller"], controller)
    if mapping["game"] not in profiles.games():
        profiles.save("games", mapping["game"], game)
    path = profiles.save("mappings", mapping_id, mapping)
    ui.success(f"Saved {path.relative_to(profiles.ROOT)}")
    return mapping_id


def edit_bindings(mapping, controller, game):
    """List every key with its control. Returns True to save."""
    actions, controls = game["actions"], controller["controls"]
    current = None
    while True:
        bindings = mapping["bindings"]
        ui.header(f"{game['name']} with {controller['name']}",
                  mapped_line(mapping, game),
                  "Pick what you want to control, then use the control on your controller.")
        # The game's actions, then the keys typed by hand.
        targets = [{"action": name} for name in actions]
        targets += [keys.sends(b) for b in bindings if "action" not in b]
        width = max([len(target_name(t, game)) for t in targets] + [0]) + 2
        options = [(TYPE_KEY, "+ Type a key to control")]
        for target in targets:
            mine = next((b for b in bindings if same_target(b, target)), None)
            shown = (label_of(controls, mine["control"])
                     + (f" ({describe(mine)})" if describe(mine) else "")) if mine else "not mapped"
            style = "class:on" if mine else "class:off"
            options.append((target, [(style, "● " if mine else "○ "),
                                     ("", f"{target_name(target, game):<{width}}"),
                                     ("bold", f"{key_name(target, game):<13}"), (style, shown)]))
        options.append((None, "Done?"))
        if bindings:
            options.append((SAVE, "Save"))
        options.append((BACK, "Leave without saving"))
        choice = ui.select("What do you want to control?", options, default=current)
        if choice is BACK:
            return False
        if choice is SAVE:
            return True
        current = choice
        if choice is TYPE_KEY:
            typed = ui.text("Which key? (like w, space, shift, left click, mouse x):",
                            validate=lambda text: not text.strip() or keys.parse(text) is not None
                            or "Use one key, like w, space, f5, left click, mouse x or scroll up")
            if not typed:
                continue
            choice = find_target(keys.parse(typed), game)
        map_target(mapping, choice, controller, game)


def same_target(binding, target):
    if "action" in target:
        return binding.get("action") == target["action"]
    return "action" not in binding and keys.sends(binding) == target


def find_target(output, game):
    """Use the game's action for a key when it has one."""
    for name, action in game["actions"].items():
        if keys.sends(action) == output:
            return {"action": name}
    return output


def map_target(mapping, target, controller, game):
    """Ask for the control of one key, replacing what it had."""
    bindings, controls = mapping["bindings"], controller["controls"]
    moves = "mouse_move" in profiles.action_of(target, game)
    old = next((b for b in bindings if same_target(b, target)), {})
    title = f"{target_name(target, game)} [{key_name(target, game)}]" if "action" in target \
        else target_name(target, game)

    choice = hear_control(controller, title)
    if choice is None:
        choice = choose_control(mapping, target, old, controller, game, title)
    if choice is BACK:
        return
    if choice is not REMOVE and moves and controls[choice]["type"] == "button":
        ui.warn("A button cannot move the mouse. Use a jog wheel, fader or knob.")
        ui.pause()
        return

    kept = [b for b in bindings if b is not old]
    if choice is not REMOVE:
        binding = {**target, "control": choice}
        kind = controls[choice]["type"]
        if moves:
            binding["sensitivity"] = float(ui.text(
                "Mouse sensitivity (higher is faster, negative inverts):",
                str(old.get("sensitivity", 0.25)), validate=is_number))
        elif kind == "fader":
            binding.update(ui.select("When should it work?", FADER_ZONES))
        elif kind == "jog":
            binding["turn"] = ui.select("When should it work?",
                                        [("left", "Turning left"), ("right", "Turning right")])
        # Keep the place in the file, so edits stay easy to review.
        kept.insert(bindings.index(old) if old else len(bindings), binding)
    mapping["bindings"] = kept


def hear_control(controller, title):
    """Wait for a control to be used. Returns its name, or None to use the list."""
    controls = controller["controls"]
    port_names = ports.matching(controller)
    if not port_names:
        return None
    with ports.Inputs(port_names) as inputs:
        messages = listen(inputs, f"{title}: use the control now", "Ctrl+C to pick from a list")
        heard = learn.main_signal(messages)
        if heard is None:
            return None
        signal, values = heard
        name = learn.find(controls, signal)
        if name:
            ui.success(f"Got it: {label_of(controls, name)}")
            return name
        kind = learn.guess_type(signal, values)
        if kind != "button":
            kind = ui.select("What did you move?", [("fader", "Fader, slider or knob"),
                                                    ("jog", "Jog wheel or endless knob")], default=kind)
        name, control = learn.make_control(kind, signal)
        if kind == "jog":
            heard = learn.main_signal(listen(inputs, "Now turn it slowly to the RIGHT", ""))
            if heard is None or heard[0] != signal:
                ui.warn("That was a different signal. Try again.")
                ui.pause()
                return BACK
            control.update(learn.jog_direction(heard[1]))
        controls[name] = control
        ui.success(f"Got it: {control['label']}")
        return name


def listen(inputs, message, hint):
    try:
        with ui.waiting(message, hint):
            return inputs.capture(quiet=0.5, limit=4)
    except KeyboardInterrupt:
        return []


def choose_control(mapping, target, old, controller, game, title):
    """Pick from the saved controls, for when nothing was heard."""
    controls = controller["controls"]
    options = []
    for name in controls:
        others = [target_name(b, game) for b in mapping["bindings"]
                  if b["control"] == name and not same_target(b, target)]
        note = f"  used for {', '.join(others)}" if others else ""
        options.append((name, [("", label_of(controls, name)), ("class:off", note)]))
    if not options:
        ui.warn("I heard nothing. Check that the controller is connected and in MIDI mode.")
        ui.pause()
        return BACK
    options.append((None, "Other"))
    if old:
        options.append((REMOVE, "Remove the control"))
    options.append((BACK, "Back"))
    return ui.select(f"{title}: which control?", options, default=old.get("control"))


def mapped_line(mapping, game):
    done, total = profiles.progress(mapping, game)
    if total:
        return ui.progress_line(done, total, "actions mapped")
    return f"{len(mapping['bindings'])} keys mapped"


def is_number(value):
    try:
        return abs(float(value)) <= 1000 or "Use a number up to 1000"
    except ValueError:
        return "Type a number, like 0.5"


# --- Other commands ---------------------------------------------------------------

def show_list():
    controllers, games = profiles.controllers(), profiles.games()
    table = ui.table("Mappings", ("Name", "Mapped", ""))
    for mapping_id, mapping in profiles.mappings().items():
        game, controller = games[mapping["game"]], controllers[mapping["controller"]]
        table.add_row(Text(mapping_id), ui.short_progress(*profiles.progress(mapping, game)),
                      Text("● connected", style=ui.ACCENT) if ports.matching(controller) else "")
    ui.console.print(table)
    for title, names in (("Controllers", controllers), ("Games", games),
                         ("Connected MIDI ports", ports.names())):
        ui.console.print(Text.assemble((f"{title}: ", "bold"), ", ".join(names) or "none"))


def monitor():
    """Print everything a controller sends."""
    base = ports.base_name(pick_port())
    ui.header("MIDI signals", "Move something on the controller. Ctrl+C to stop.")
    with ports.Inputs(ports.matching({"ports": [base]})) as inputs:
        try:
            while True:
                for msg in inputs.pending():
                    ui.console.print(str(msg), markup=False)
                time.sleep(TICK)
        except KeyboardInterrupt:
            ui.success("Stopped.")


# --- Menu ---------------------------------------------------------------------------

def main_menu(dry_run=False):
    default = None
    while True:
        controllers, games, saved = profiles.controllers(), profiles.games(), profiles.mappings()
        connected = {slug for slug, data in controllers.items() if ports.matching(data)}
        names = [controllers[slug]["name"] for slug in connected]
        status = (Text(f"● {', '.join(sorted(names))} connected", style=ui.ACCENT) if names
                  else Text("○ No known controller connected", style="dim"))
        ui.header("Play games with your MIDI controller", status)

        options = [(None, "Mappings")]
        game_width = max((len(games[m["game"]]["name"]) for m in saved.values()), default=0) + 2
        width = max((len(controllers[m["controller"]]["name"]) for m in saved.values()), default=0) + 2
        # The connected controller comes first.
        for mapping_id, mapping in sorted(saved.items(),
                                          key=lambda item: item[1]["controller"] not in connected):
            game = games[mapping["game"]]
            extra = "" if mapping_id.endswith(f"/{mapping['game']}") else f"  {mapping_id}"
            options.append((mapping_id, [
                ("", f"{game['name']:<{game_width}}"),
                ("", f"{controllers[mapping['controller']]['name']:<{width}}"),
                *(ui.bar_pieces(*profiles.progress(mapping, game)) if game["actions"]
                  else [("", f"{len(mapping['bindings'])} keys")]),
                ("class:off", extra),
                ("class:on", "  ● connected" if mapping["controller"] in connected else "")]))
        options += [(None, "More"), (new_mapping, "Create a mapping"), (monitor, "Show MIDI signals"), (BACK, "Quit")]
        choice = ui.select("What do you want to do?", options, default=default)
        if choice is BACK:
            return
        default = choice
        try:
            if isinstance(choice, str):
                mapping_menu(choice, dry_run)
            else:
                choice()
        except ProfileError as error:
            ui.warn(str(error))
            ui.pause()
        except KeyboardInterrupt:
            pass  # Ctrl+C inside a screen goes back to the menu


def mapping_menu(mapping_id, dry_run=False):
    mapping = get_mapping(mapping_id)
    controller = profiles.controllers()[mapping["controller"]]
    game = profiles.games()[mapping["game"]]
    ui.header(f"{game['name']} with {controller['name']}",
              mapped_line(mapping, game))
    choice = ui.select("What now?", [("play", "Play"), ("test", "Test without sending anything"),
                                     ("edit", "Edit the mapping"), (BACK, "Back")])
    if choice == "edit":
        edit_mapping(mapping_id)
    elif choice is not BACK:
        found = ports.matching(controller)
        if not found and ports.names():
            ui.warn(f"{controller['name']} not found.")
            if not ui.confirm("Choose the MIDI port by hand?"):
                return
        play(mapping_id, dry_run or choice == "test", any_port=not found)
        ui.pause()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Play games with a MIDI controller.")
    parser.add_argument("--dry-run", action="store_true", help="show the actions without sending them")
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("play", help="play with a saved mapping")
    run.add_argument("mapping", help="for example pioneer-xdj-xz/minecraft")
    run.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                     help="show the actions without sending them")
    run.add_argument("--choose-port", action="store_true", help="pick the MIDI port by hand")
    commands.add_parser("list", help="show saved mappings, controllers and games")
    commands.add_parser("new-mapping", help="choose keys and the controls for them")
    edit = commands.add_parser("edit", help="change a saved mapping")
    edit.add_argument("mapping", help="for example pioneer-xdj-xz/minecraft")
    commands.add_parser("monitor", help="show MIDI signals")
    args = parser.parse_args(argv)
    try:
        if args.command == "play":
            play(args.mapping, args.dry_run, args.choose_port)
        elif args.command == "edit":
            edit_mapping(args.mapping)
        elif args.command:
            {"list": show_list, "new-mapping": new_mapping, "monitor": monitor}[args.command]()
        else:
            main_menu(args.dry_run)
    except ProfileError as error:
        ui.warn(str(error))
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        ui.console.print("\nCancelled.")

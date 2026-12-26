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
    ({"above": 19, "hysteresis": 9}, "Sempre que sair do zero"),
    ({"above": 74, "hysteresis": 5}, "Na parte de cima, acima do centro"),
    ({"below": 54, "hysteresis": 5}, "Na parte de baixo, abaixo do centro"),
]
# Menu entries that are not a profile name.
BACK, SAVE, REMOVE, TYPE_KEY, OTHER_GAME = (object() for _ in range(5))


def label_of(items, name):
    return items[name].get("label", name)


def pick_port():
    found = ports.names()
    if not found:
        raise ProfileError("nenhuma controladora MIDI encontrada, confira o cabo e tente de novo")
    return ui.select("Qual porta MIDI?", [(name, name) for name in found])


def key_name(binding, game):
    return keys.name(profiles.action_of(binding, game))


def target_name(binding, game):
    """What a binding does: the game action, or just the key."""
    if "action" in binding:
        return label_of(game["actions"], binding["action"])
    return f"Tecla: {keys.name(binding)}"


def describe(binding):
    if "turn" in binding:
        return "girando pra " + ("esquerda" if binding["turn"] == "left" else "direita")
    for field, shown in (("above", "acima de"), ("below", "abaixo de")):
        if field in binding:
            return f"{shown} {binding[field]}"
    if "sensitivity" in binding:
        return f"sensibilidade {binding['sensitivity']}"
    return ""


# --- Playing ----------------------------------------------------------------

def play_table(engine, controller, game):
    """Show each binding, lighting up the ones in use."""
    table = ui.table(None, ("", controller["name"], game["name"], "Tecla", "Ajuste"))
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
        raise ProfileError(f"{controller['name']} não encontrada. Conectado: "
                           f"{', '.join(ports.names()) or 'nada'}. "
                           "Se ela tiver outro nome, use: play <mapping> --choose-port")

    engine = Engine(controller, game, mapping, outputs.create(game, mapping, dry_run))
    with ports.Inputs(port_names) as inputs:
        lines = [mapped_line(mapping, game)]
        if controller.get("setup"):
            lines.append(f"Preparo: {controller['setup']}")
        lines.append("Modo teste: nada é enviado pro jogo. Ctrl+C pra parar." if dry_run
                     else "Vá pro jogo. Ctrl+C aqui pra parar.")
        ui.header(f"{game['name']} com {controller['name']}", *lines)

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
            ui.warn("Controladora desconectada.")
        except KeyboardInterrupt:
            ui.success("Parado.")
        finally:
            engine.release_all()


# --- Mappings -------------------------------------------------------------------

def get_mapping(mapping_id):
    mapping = profiles.mappings().get(mapping_id)
    if mapping is None:
        raise ProfileError(f"não existe o mapping '{mapping_id}', veja: python midi_game.py list")
    return mapping


def pick_controller():
    """Return (id, controller) for the connected controller, saved or new."""
    controllers = profiles.controllers()
    if not ports.names():
        ui.warn("Nenhuma controladora conectada: só dá pra usar controles já salvos.")
        slug = ui.select("Qual controladora?", [(slug, data["name"]) for slug, data in controllers.items()])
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
    game_id = ui.select("Qual jogo?", [(slug, data["name"]) for slug, data in games.items()]
                        + [(OTHER_GAME, "Outro jogo")])
    if game_id is not OTHER_GAME:
        return game_id, games[game_id]
    name = ui.text("Nome do jogo:", validate=lambda text: bool(profiles.slugify(text)) or "Escreva um nome")
    game_id = profiles.slugify(name)
    return game_id, games.get(game_id, {"name": name, "actions": {}})


def new_mapping():
    """Choose a controller and a game, then the keys."""
    ui.header("Criar um mapping", "Escolha as teclas e depois o controle de cada uma.")
    controller_id, controller = pick_controller()
    game_id, game = pick_game()
    mapping = {"controller": controller_id, "game": game_id, "bindings": []}
    if not edit_bindings(mapping, controller, game):
        return None
    while True:
        name = profiles.slugify(ui.text("Nome do mapping:", game_id) or game_id)
        mapping_id = f"{controller_id}/{name}"
        path = profiles.ROOT / "mappings" / controller_id / f"{name}.json"
        if name and (not path.exists() or ui.confirm(f"Substituir {mapping_id}?")):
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
    ui.success(f"Salvo em {path.relative_to(profiles.ROOT)}")
    return mapping_id


def edit_bindings(mapping, controller, game):
    """List every key with its control. Returns True to save."""
    actions, controls = game["actions"], controller["controls"]
    current = None
    while True:
        bindings = mapping["bindings"]
        ui.header(f"{game['name']} com {controller['name']}",
                  mapped_line(mapping, game),
                  "Escolha o que quer controlar e depois mexa no controle da controladora.")
        # The game's actions, then the keys typed by hand.
        targets = [{"action": name} for name in actions]
        targets += [keys.sends(b) for b in bindings if "action" not in b]
        width = max([len(target_name(t, game)) for t in targets] + [0]) + 2
        options = [(TYPE_KEY, "+ Escrever uma tecla")]
        for target in targets:
            mine = next((b for b in bindings if same_target(b, target)), None)
            shown = (label_of(controls, mine["control"])
                     + (f" ({describe(mine)})" if describe(mine) else "")) if mine else "sem controle"
            style = "class:on" if mine else "class:off"
            options.append((target, [(style, "● " if mine else "○ "),
                                     ("", f"{target_name(target, game):<{width}}"),
                                     ("bold", f"{key_name(target, game):<17}"), (style, shown)]))
        options.append((None, "Terminou?"))
        if bindings:
            options.append((SAVE, "Salvar"))
        options.append((BACK, "Sair sem salvar"))
        choice = ui.select("O que você quer controlar?", options, default=current)
        if choice is BACK:
            return False
        if choice is SAVE:
            return True
        current = choice
        if choice is TYPE_KEY:
            typed = ui.text("Qual tecla? (tipo w, espaço, shift, clique esquerdo, mouse x):",
                            validate=lambda text: not text.strip() or keys.parse(text) is not None
                            or "Escreva uma tecla, tipo w, espaço, f5, clique esquerdo ou mouse x")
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
        ui.warn("Um botão não move o mouse. Use um jog, fader ou knob.")
        ui.pause()
        return

    kept = [b for b in bindings if b is not old]
    if choice is not REMOVE:
        binding = {**target, "control": choice}
        kind = controls[choice]["type"]
        if moves:
            binding["sensitivity"] = float(ui.text(
                "Sensibilidade do mouse (maior é mais rápido, negativo inverte):",
                str(old.get("sensitivity", 0.25)), validate=is_number))
        elif kind == "fader":
            binding.update(ui.select("Quando deve funcionar?", FADER_ZONES))
        elif kind == "jog":
            binding["turn"] = ui.select("Quando deve funcionar?",
                                        [("left", "Girando pra esquerda"), ("right", "Girando pra direita")])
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
        messages = listen(inputs, f"{title}: mexa no controle agora", "Ctrl+C pra escolher numa lista")
        heard = learn.main_signal(messages)
        if heard is None:
            return None
        signal, values = heard
        name = learn.find(controls, signal)
        if name:
            ui.success(f"Peguei: {label_of(controls, name)}")
            return name
        kind = learn.guess_type(signal, values)
        if kind != "button":
            kind = ui.select("O que você mexeu?", [("fader", "Fader, slider ou knob"),
                                                    ("jog", "Jog ou knob infinito")], default=kind)
        name, control = learn.make_control(kind, signal)
        if kind == "jog":
            heard = learn.main_signal(listen(inputs, "Agora gire devagar pra DIREITA", ""))
            if heard is None or heard[0] != signal:
                ui.warn("Veio um sinal diferente. Tente de novo.")
                ui.pause()
                return BACK
            control.update(learn.jog_direction(heard[1]))
        controls[name] = control
        ui.success(f"Peguei: {control['label']}")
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
        note = f"  já usado em {', '.join(others)}" if others else ""
        options.append((name, [("", label_of(controls, name)), ("class:off", note)]))
    if not options:
        ui.warn("Não chegou nenhum sinal. Veja se a controladora está conectada e em modo MIDI.")
        ui.pause()
        return BACK
    options.append((None, "Outras opções"))
    if old:
        options.append((REMOVE, "Remover o controle"))
    options.append((BACK, "Voltar"))
    return ui.select(f"{title}: qual controle?", options, default=old.get("control"))


def mapped_line(mapping, game):
    done, total = profiles.progress(mapping, game)
    if total:
        return ui.progress_line(done, total, "ações mapeadas")
    return f"{len(mapping['bindings'])} teclas mapeadas"


def is_number(value):
    try:
        return abs(float(value)) <= 1000 or "Use um número até 1000"
    except ValueError:
        return "Escreva um número, tipo 0.5"


# --- Other commands ---------------------------------------------------------------

def show_list():
    controllers, games = profiles.controllers(), profiles.games()
    table = ui.table("Mappings", ("Nome", "Mapeado", ""))
    for mapping_id, mapping in profiles.mappings().items():
        game, controller = games[mapping["game"]], controllers[mapping["controller"]]
        table.add_row(Text(mapping_id), ui.short_progress(*profiles.progress(mapping, game)),
                      Text("● conectada", style=ui.ACCENT) if ports.matching(controller) else "")
    ui.console.print(table)
    for title, names in (("Controladoras", controllers), ("Jogos", games),
                         ("Portas MIDI conectadas", ports.names())):
        ui.console.print(Text.assemble((f"{title}: ", "bold"), ", ".join(names) or "nada"))


def monitor():
    """Print everything a controller sends."""
    base = ports.base_name(pick_port())
    ui.header("Sinais MIDI", "Mexa em algo na controladora. Ctrl+C pra parar.")
    with ports.Inputs(ports.matching({"ports": [base]})) as inputs:
        try:
            while True:
                for msg in inputs.pending():
                    ui.console.print(str(msg), markup=False)
                time.sleep(TICK)
        except KeyboardInterrupt:
            ui.success("Parado.")


# --- Menu ---------------------------------------------------------------------------

def main_menu(dry_run=False):
    default = None
    while True:
        controllers, games, saved = profiles.controllers(), profiles.games(), profiles.mappings()
        connected = {slug for slug, data in controllers.items() if ports.matching(data)}
        names = [controllers[slug]["name"] for slug in connected]
        status = (Text(f"● {', '.join(sorted(names))} conectada", style=ui.ACCENT) if names
                  else Text("○ Nenhuma controladora conhecida conectada", style="dim"))
        ui.header("Jogue com a sua controladora MIDI", status)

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
                  else [("", f"{len(mapping['bindings'])} teclas")]),
                ("class:off", extra),
                ("class:on", "  ● conectada" if mapping["controller"] in connected else "")]))
        options += [(None, "Mais"), (new_mapping, "Criar um mapping"), (monitor, "Ver sinais MIDI"), (BACK, "Sair")]
        choice = ui.select("O que você quer fazer?", options, default=default)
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
    ui.header(f"{game['name']} com {controller['name']}",
              mapped_line(mapping, game))
    choice = ui.select("E agora?", [("play", "Jogar"), ("test", "Testar sem enviar nada"),
                                     ("edit", "Editar o mapping"), (BACK, "Voltar")])
    if choice == "edit":
        edit_mapping(mapping_id)
    elif choice is not BACK:
        found = ports.matching(controller)
        if not found and ports.names():
            ui.warn(f"{controller['name']} não encontrada.")
            if not ui.confirm("Escolher a porta MIDI na mão?"):
                return
        play(mapping_id, dry_run or choice == "test", any_port=not found)
        ui.pause()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Jogue com uma controladora MIDI.")
    parser.add_argument("--dry-run", action="store_true", help="mostra as ações sem enviar nada")
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("play", help="joga com um mapping salvo")
    run.add_argument("mapping", help="por exemplo pioneer-xdj-xz/minecraft")
    run.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                     help="mostra as ações sem enviar nada")
    run.add_argument("--choose-port", action="store_true", help="escolhe a porta MIDI na mão")
    commands.add_parser("list", help="mostra mappings, controladoras e jogos salvos")
    commands.add_parser("new-mapping", help="escolhe as teclas e o controle de cada uma")
    edit = commands.add_parser("edit", help="muda um mapping salvo")
    edit.add_argument("mapping", help="por exemplo pioneer-xdj-xz/minecraft")
    commands.add_parser("monitor", help="mostra os sinais MIDI")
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
        ui.console.print("\nCancelado.")

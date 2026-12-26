import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mido import Message
from rich.console import Console

from midigame import cli, keys, learn, ports, profiles, ui
from midigame.engine import Engine


def cc(channel, number, value):
    return Message("control_change", channel=channel - 1, control=number, value=value)


def note(channel, number, velocity):
    return Message("note_on", channel=channel - 1, note=number, velocity=velocity)


class Recorder:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *args: self.log.append((name, *args))


def engine(mapping_id, clock=lambda: 0):
    mapping = profiles.mappings()[mapping_id]
    return Engine(profiles.controllers()[mapping["controller"]],
                  profiles.games()[mapping["game"]], mapping, Recorder(), clock)


class EngineTest(unittest.TestCase):
    def test_xz_minecraft(self):
        e = engine("pioneer-xdj-xz/minecraft")
        for value in (0, 19, 20, 127, 11, 10, 0):
            e.handle(cc(5, 18, value))
        for value in (127, 0):
            e.handle(note(2, 1, value))
            e.handle(note(2, 0, value))
            e.handle(cc(5, 71, value))
        self.assertEqual(e.output.log, [
            ("key", "w", True), ("key", "w", False),
            ("button", "left", True), ("button", "right", True), ("key", "space", True),
            ("button", "left", False), ("button", "right", False), ("key", "space", False)])

    def test_xz_camera_joins_messages_and_ignores_free_spin(self):
        e = engine("pioneer-xdj-xz/minecraft")
        for _ in range(8):
            e.handle(cc(2, 34, 65))
            e.handle(cc(2, 33, 80))
        e.tick()
        for _ in range(4):
            e.handle(cc(2, 34, 60))
        e.tick()
        self.assertEqual(e.output.log, [("move", 2, 0), ("move", -4, 0)])

    def test_rx_keeps_its_original_minecraft_behaviour(self):
        e = engine("pioneer-xdj-rx/minecraft")
        for value in (62, 59, 60, 64, 65, 62):
            e.handle(cc(1, 29, value))
        e.handle(cc(1, 16, 90))
        e.tick()
        self.assertEqual(e.output.log, [("key", "w", True), ("key", "w", False),
                                        ("key", "s", True), ("key", "s", False), ("move", 10, 0)])

    def test_jog_key_swaps_direction_and_releases_when_idle(self):
        now = [0.0]
        e = engine("pioneer-xdj-xz/doom", lambda: now[0])
        e.handle(cc(2, 34, 70))
        e.handle(cc(2, 34, 50))
        now[0] = 0.5
        e.tick()
        self.assertEqual(e.output.log, [("key", "right", True), ("key", "left", True),
                                        ("key", "right", False), ("key", "left", False)])

    def test_release_all(self):
        e = engine("pioneer-xdj-xz/minecraft")
        e.handle(cc(5, 18, 127))
        e.release_all()
        self.assertEqual(e.output.log[-1], ("key", "w", False))

    def test_shared_action_and_scroll(self):
        controls = {n: {"type": "button", "midi": "note", "channel": None, "number": i}
                    for i, n in enumerate("abc")}
        game = {"actions": {"jump": {"key": "space"}, "next": {"scroll": -1}}}
        bindings = [{"control": "a", "action": "jump"}, {"control": "b", "action": "jump"},
                    {"control": "c", "action": "next"}]
        e = Engine({"controls": controls}, game, {"bindings": bindings}, Recorder())
        for number, value in ((0, 9), (1, 9), (0, 0), (1, 0), (2, 9), (2, 0)):
            e.handle(note(1, number, value))
        self.assertEqual(e.output.log, [("key", "space", True), ("key", "space", False), ("scroll", -1)])


class LearnTest(unittest.TestCase):
    def heard(self, messages):
        signal, values = learn.main_signal(messages)
        return signal, learn.guess_type(signal, values)

    def test_buttons(self):
        self.assertEqual(self.heard([note(2, 1, 127), note(2, 1, 0)]), (("note", 2, 1), "button"))
        self.assertEqual(self.heard([cc(5, 71, 127), cc(5, 71, 0)]), (("cc", 5, 71), "button"))

    def test_fader_skips_the_fine_cc(self):
        messages = [m for v in range(0, 128, 8) for m in (cc(1, 39, v * 37 % 128), cc(1, 7, v))]
        self.assertEqual(self.heard(messages), (("cc", 1, 7), "fader"))

    def test_pitch_fader(self):
        messages = [Message("pitchwheel", channel=2, pitch=p) for p in range(-8192, 8191, 900)]
        self.assertEqual(self.heard(messages), (("pitch", 3, None), "fader"))

    def test_jog_is_not_mistaken_for_its_touch_note(self):
        messages = [note(2, 32, 127)] + [cc(2, 34, 66)] * 9 + [note(2, 32, 0)] + [cc(2, 33, 70)] * 90
        self.assertEqual(self.heard(messages), (("cc", 2, 34), "jog"))

    def test_jog_direction(self):
        for value, encoding, inverted in ((66, "center64", False), (62, "center64", True),
                                          (2, "twos_complement", False), (126, "twos_complement", True)):
            found = learn.jog_direction([value] * 5)
            self.assertEqual((found["encoding"], found.get("inverted", False)), (encoding, inverted))

    def test_no_signal(self):
        self.assertIsNone(learn.main_signal([]))

    def test_port_names(self):
        for name, base in (("XDJ-XZ (2)", "XDJ-XZ"), ("DDJ-400", "DDJ-400"), ("DDJ-400 1", "DDJ-400"),
                           ("DDJ-400:DDJ-400 MIDI 1 24:0", "DDJ-400:DDJ-400 MIDI")):
            self.assertEqual(ports.base_name(name), base)


class ScreensTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        shutil.copytree(profiles.ROOT / "games", root / "games")
        self.inputs = mock.MagicMock()
        self.inputs.__enter__.return_value = self.inputs
        for patch in (mock.patch.object(profiles, "ROOT", root),
                      mock.patch.object(ports, "names", return_value=["DDJ-400"]),
                      mock.patch.object(ports, "Inputs", return_value=self.inputs),
                      mock.patch.object(ui, "console", Console(file=io.StringIO())),
                      mock.patch.object(ui, "pause")):
            patch.start()
            self.addCleanup(patch.stop)

    def answers(self, select=(), text=()):
        for name, values in (("select", select), ("text", text)):
            patch = mock.patch.object(ui, name, side_effect=list(values))
            patch.start()
            self.addCleanup(patch.stop)

    def test_type_keys_then_use_the_controller(self):
        press, turn = [note(1, 11, 127), note(1, 11, 0)], [cc(1, 33, 65)] * 9
        self.inputs.capture.side_effect = [press, turn, turn, press, turn]
        self.answers(
            select=["DDJ-400", "minecraft",
                    cli.TYPE_KEY,                       # w, a key the game knows
                    {"action": "look_x"}, "jog",
                    cli.TYPE_KEY,                       # f5, a key it does not
                    cli.TYPE_KEY, "left",               # a, on the jog already learned
                    cli.SAVE],
            text=["W", "0.5", "f5", "a", "minecraft"])
        mapping_id = cli.new_mapping()
        jog = "cc_1_33"
        expected = [{"action": "forward", "control": "note_1_11"},
                    {"action": "look_x", "control": jog, "sensitivity": 0.5},
                    {"key": "f5", "control": "note_1_11"},
                    {"action": "left", "control": jog, "turn": "left"}]
        self.assertEqual(profiles.mappings()[mapping_id]["bindings"], expected)
        self.assertEqual(list(profiles.controllers()["ddj-400"]["controls"]), ["note_1_11", jog])

        # Nothing heard: pick from the list. Leaving without saving changes nothing.
        self.inputs.capture.side_effect = [[], [], []]
        self.answers(select=[{"action": "forward"}, cli.REMOVE, {"key": "f5"}, cli.BACK, cli.SAVE,
                             {"key": "f5"}, cli.REMOVE, cli.BACK])
        cli.edit_mapping(mapping_id)
        self.assertEqual(profiles.mappings()[mapping_id]["bindings"], expected[1:])
        self.assertIsNone(cli.edit_mapping(mapping_id))
        self.assertEqual(profiles.mappings()[mapping_id]["bindings"], expected[1:])

    def test_game_that_is_not_listed(self):
        self.inputs.capture.side_effect = [[note(1, 11, 127)]]
        self.answers(select=["DDJ-400", cli.OTHER_GAME, cli.TYPE_KEY, cli.SAVE],
                     text=["My Game", "space", ""])
        self.assertEqual(cli.new_mapping(), "ddj-400/my-game")
        mapping = profiles.mappings()["ddj-400/my-game"]
        self.assertEqual(mapping["bindings"], [{"key": "space", "control": "note_1_11"}])
        e = Engine(profiles.controllers()["ddj-400"], profiles.games()["my-game"], mapping, Recorder())
        e.handle(note(1, 11, 127))
        self.assertEqual(e.output.log, [("key", "space", True)])

    def test_typed_keys(self):
        for text, output in (("W", {"key": "w"}), (" Space ", {"key": "space"}), ("escape", {"key": "esc"}),
                             ("Left  click", {"mouse": "left"}), ("Espaço", {"key": "space"}),
                             ("seta pra cima", {"key": "up"}), ("clique direito", {"mouse": "right"}), ("mouse x", {"mouse_move": "x"}),
                             ("PLAY", None), ("", None)):
            self.assertEqual(keys.parse(text), output)
        # What the screen shows can always be typed back.
        for output in [{"key": key} for key in keys.SPECIAL] + list(keys.MOUSE.values()):
            self.assertEqual(keys.parse(keys.name(output)), output)

    def test_percent(self):
        game = profiles.games()["minecraft"]
        mapping = {"bindings": [{"action": "jump"}, {"action": "jump"}, {"action": "attack"}]}
        self.assertEqual(profiles.progress(mapping, game), (2, 15))
        self.assertEqual([ui.percent(*x) for x in ((0, 15), (5, 15), (15, 15), (0, 0))], [0, 33, 100, 0])
        self.assertEqual(ui.bar(1, 2, 4), ("██", "░░"))


class ProfileTest(unittest.TestCase):
    def test_mistakes_are_reported(self):
        controller = profiles.controllers()["pioneer-xdj-xz"]
        game = profiles.games()["minecraft"]
        for binding in ({"control": "nope", "action": "jump"},
                        {"control": "deck2_cue", "action": "look_x"},
                        {"control": "volume_fader", "action": "jump"},
                        {"control": "deck2_jog", "action": "jump"}):
            with self.assertRaises(profiles.ProfileError):
                profiles.check_mapping({"bindings": [binding]}, controller, game, "test")


if __name__ == "__main__":
    unittest.main()

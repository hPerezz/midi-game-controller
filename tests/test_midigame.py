import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mido import Message

from midigame import cli, learn, ports, profiles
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
    def test_buttons(self):
        self.assertEqual(learn.detect("button", [note(2, 1, 127), note(2, 1, 0)]),
                         {"midi": "note", "channel": 2, "number": 1})
        self.assertEqual(learn.detect("button", [cc(5, 71, 127), cc(5, 71, 0)]),
                         {"midi": "cc", "channel": 5, "number": 71})

    def test_fader_skips_the_fine_cc(self):
        messages = [m for v in range(0, 128, 8) for m in (cc(1, 7, v), cc(1, 39, v * 37 % 128))]
        self.assertEqual(learn.detect("fader", messages)["number"], 7)

    def test_pitch_fader(self):
        messages = [Message("pitchwheel", channel=2, pitch=p) for p in (-8192, 0, 8191)]
        self.assertEqual(learn.detect("fader", messages), {"midi": "pitch", "channel": 3})

    def test_jog_encodings(self):
        for value, encoding, inverted in ((66, "center64", False), (62, "center64", True),
                                          (2, "twos_complement", False), (126, "twos_complement", True)):
            found = learn.detect("jog", [note(1, 32, 127)] + [cc(1, 33, value)] * 5)
            self.assertEqual((found["encoding"], found.get("inverted", False)), (encoding, inverted))

    def test_no_signal(self):
        for kind in profiles.CONTROL_TYPES:
            self.assertIsNone(learn.detect(kind, []))

    def test_port_names(self):
        for name, base in (("XDJ-XZ (2)", "XDJ-XZ"), ("DDJ-400", "DDJ-400"), ("DDJ-400 1", "DDJ-400"),
                           ("DDJ-400:DDJ-400 MIDI 1 24:0", "DDJ-400:DDJ-400 MIDI")):
            self.assertEqual(ports.base_name(name), base)


class WizardTest(unittest.TestCase):
    def test_add_controller_then_mapping(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "games").symlink_to(profiles.ROOT / "games")
            inputs = mock.MagicMock()
            inputs.__enter__.return_value.capture.side_effect = [
                [note(1, 11, 127), note(1, 11, 0)], [cc(1, 33, 65)] * 5, []]
            games = list(profiles.games())
            actions = list(profiles.games()["minecraft"]["actions"])
            picks = {"look_x": ["2", "0.5"], "attack": ["1"], "left": ["2", "1"]}
            answers = ["1", "", "Play", "1", "Jog", "3", "Broken", "1", "",
                       "1", str(games.index("minecraft") + 1)]
            for action in actions:
                answers += picks.get(action, [""])
            answers.append("")
            # A jog is the only control offered for camera movement.
            answers[answers.index("0.5") - 1] = "1"
            with mock.patch.object(profiles, "ROOT", root), \
                    mock.patch.object(ports, "names", return_value=["DDJ-400"]), \
                    mock.patch.object(ports, "Inputs", return_value=inputs), \
                    mock.patch("builtins.input", side_effect=answers), mock.patch("builtins.print"):
                self.assertEqual(cli.new_controller(), "ddj-400")
                mapping_id = cli.new_mapping()
                saved = profiles.mappings()[mapping_id]
                controls = profiles.controllers()["ddj-400"]["controls"]
        self.assertEqual(list(controls), ["play", "jog"])
        self.assertEqual(saved["bindings"], [
            {"action": "left", "control": "jog", "turn": "left"},
            {"action": "look_x", "control": "jog", "sensitivity": 0.5},
            {"action": "attack", "control": "play"}])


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

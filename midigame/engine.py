"""Turn MIDI messages into game actions, following a mapping."""
import time

from . import keys, profiles

# A jog has no "released" message: a held action ends this long after it stops.
JOG_IDLE = 0.1


def message_key(msg):
    """Return (kind, channel 1-16, number, value 0-127), or None if not usable."""
    if msg.type in ("note_on", "note_off"):
        value = msg.velocity if msg.type == "note_on" else 0
        return "note", msg.channel + 1, msg.note, value
    if msg.type == "control_change":
        return "cc", msg.channel + 1, msg.control, msg.value
    if msg.type == "pitchwheel":
        return "pitch", msg.channel + 1, None, (msg.pitch + 8192) >> 7
    return None


def jog_ticks(control, value):
    """Return the signed movement in a jog message; positive is right."""
    if control.get("encoding", "center64") == "center64":
        ticks = value - 64
    else:
        ticks = value if value < 64 else value - 128
    if control.get("inverted"):
        ticks = -ticks
    if control.get("fixed_step"):
        ticks = (ticks > 0) - (ticks < 0)
    return ticks


class Engine:
    def __init__(self, controller, game, mapping, output, clock=time.monotonic):
        self.controls = controller["controls"]
        self.bindings = mapping["bindings"]
        self.sends = [keys.sends(profiles.action_of(b, game)) for b in self.bindings]
        self.output = output
        self.clock = clock
        self.active = set()                   # indexes of bindings held down
        self.moves = {"x": 0.0, "y": 0.0}     # mouse movement not sent yet
        self.fader_values = {}
        self.jog_seen = {}                    # binding index -> last movement time
        self.moved = {}                       # same, for mouse movement

    def handle(self, msg):
        key = message_key(msg)
        if key is None:
            return
        kind, channel, number, value = key
        for name, control in self.controls.items():
            if (control["midi"] == kind
                    and control.get("channel") in (None, channel)
                    and (kind == "pitch" or control["number"] == number)):
                self._control(name, control, value)

    def _control(self, name, control, value):
        previous = self.fader_values.get(name, value)
        self.fader_values[name] = value
        for index, binding in enumerate(self.bindings):
            if binding["control"] != name:
                continue
            axis = self.sends[index].get("mouse_move")
            if axis:
                self.moved[index] = self.clock()
            if control["type"] == "jog":
                ticks = jog_ticks(control, value)
                if axis:
                    self.moves[axis] += ticks * binding.get("sensitivity", 1)
                elif ticks:
                    turning = (ticks > 0) == (binding["turn"] == "right")
                    self._set(index, turning)
                    if turning:
                        self.jog_seen[index] = self.clock()
            elif axis:
                self.moves[axis] += (value - previous) * binding.get("sensitivity", 1)
            elif control["type"] == "fader":
                self._set(index, self._in_zone(index, binding, value))
            else:
                self._set(index, value > 0)

    def _in_zone(self, index, binding, value):
        # Hysteresis stops the action flickering when the fader sits on the edge.
        slack = binding.get("hysteresis", 0) if index in self.active else 0
        if "above" in binding:
            return value > binding["above"] - slack
        return value < binding["below"] + slack

    def _set(self, index, down):
        if down == (index in self.active):
            return
        action = self.sends[index]
        # Two controls may hold the same key: only the first press and the
        # last release reach the game.
        others = any(self.sends[i] == action for i in self.active if i != index)
        (self.active.add if down else self.active.discard)(index)
        if "scroll" in action:
            if down:
                self.output.scroll(action["scroll"])
        elif not others:
            if "key" in action:
                self.output.key(action["key"], down)
            else:
                self.output.button(action["mouse"], down)

    def tick(self):
        """Send mouse movement as one step and end jog actions that went idle."""
        now = self.clock()
        for index in list(self.jog_seen):
            if now - self.jog_seen[index] > JOG_IDLE:
                del self.jog_seen[index]
                self._set(index, False)
        dx, dy = int(self.moves["x"]), int(self.moves["y"])
        if dx or dy:
            self.moves["x"] -= dx
            self.moves["y"] -= dy
            self.output.move(dx, dy)

    def in_use(self):
        """Indexes of the bindings being used right now, for the screen."""
        now = self.clock()
        return self.active | {i for i, seen in self.moved.items() if now - seen < 0.2}

    def release_all(self):
        for index in list(self.active):
            self._set(index, False)

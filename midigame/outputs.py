"""Send keyboard and mouse input to the computer."""
import sys

from .profiles import ProfileError


class PrintOutput:
    """Used by --dry-run: shows the actions without sending them."""

    def key(self, name, down):
        print(f"key {name} {'down' if down else 'up'}")

    def button(self, name, down):
        print(f"mouse {name} {'down' if down else 'up'}")

    def move(self, dx, dy):
        print(f"mouse move x={dx} y={dy}")

    def scroll(self, amount):
        print(f"scroll {amount}")


class PynputOutput:
    def __init__(self):
        from pynput import keyboard, mouse
        self._keys = keyboard.Key
        self._buttons = mouse.Button
        self.keyboard = keyboard.Controller()
        self.mouse = mouse.Controller()

    def resolve_key(self, name):
        if len(name) == 1:
            return name
        try:
            return self._keys[name]
        except KeyError:
            raise ProfileError(f"unknown key '{name}'") from None

    def key(self, name, down):
        (self.keyboard.press if down else self.keyboard.release)(self.resolve_key(name))

    def button(self, name, down):
        (self.mouse.press if down else self.mouse.release)(self._buttons[name])

    def move(self, dx, dy):
        self.mouse.move(dx, dy)

    def scroll(self, amount):
        self.mouse.scroll(0, amount)


class WindowsOutput(PynputOutput):
    def move(self, dx, dy):
        # Games read relative movement, which moving the cursor does not produce.
        import ctypes
        ctypes.windll.user32.mouse_event(0x0001, dx, dy, 0, 0)


class MacOutput(PynputOutput):
    def __init__(self):
        super().__init__()
        import Quartz
        self.q = Quartz
        self.held = []
        if not Quartz.CGPreflightPostEventAccess():
            raise ProfileError("allow your terminal in System Settings > Privacy & Security > "
                               "Accessibility, then run this again")
        self._mouse = {
            "left": (Quartz.kCGMouseButtonLeft, Quartz.kCGEventLeftMouseDown,
                     Quartz.kCGEventLeftMouseUp, Quartz.kCGEventLeftMouseDragged),
            "right": (Quartz.kCGMouseButtonRight, Quartz.kCGEventRightMouseDown,
                      Quartz.kCGEventRightMouseUp, Quartz.kCGEventRightMouseDragged),
            "middle": (Quartz.kCGMouseButtonCenter, Quartz.kCGEventOtherMouseDown,
                       Quartz.kCGEventOtherMouseUp, Quartz.kCGEventOtherMouseDragged),
        }

    def _event(self, kind, button):
        q = self.q
        location = q.CGEventGetLocation(q.CGEventCreate(None))
        return q.CGEventCreateMouseEvent(None, kind, location, button)

    def button(self, name, down):
        q = self.q
        number, press, release, _ = self._mouse[name]
        event = self._event(press if down else release, number)
        q.CGEventSetIntegerValueField(event, q.kCGMouseEventClickState, 1)
        q.CGEventPost(q.kCGHIDEventTap, event)
        if down:
            self.held.append(name)
        elif name in self.held:
            self.held.remove(name)

    def move(self, dx, dy):
        # Games read the relative delta. The cursor itself stays put, so clicks
        # never land outside the game window.
        q = self.q
        kind, number = q.kCGEventMouseMoved, q.kCGMouseButtonLeft
        if self.held:
            number, _, _, kind = self._mouse[self.held[-1]]
        event = self._event(kind, number)
        q.CGEventSetIntegerValueField(event, q.kCGMouseEventDeltaX, dx)
        q.CGEventSetIntegerValueField(event, q.kCGMouseEventDeltaY, dy)
        q.CGEventPost(q.kCGHIDEventTap, event)


def create(game, dry_run=False):
    if dry_run:
        return PrintOutput()
    classes = {"darwin": MacOutput, "win32": WindowsOutput}
    output = classes.get(sys.platform, PynputOutput)()
    for action in game["actions"].values():
        if "key" in action:
            output.resolve_key(action["key"])  # fail now, not in the middle of a game
    return output

"""Work out which MIDI control was used from the messages it sent."""
from collections import OrderedDict
from statistics import median

from .engine import message_key


def main_signal(messages):
    """Return (signal, values) of the control that was used, or None.

    A signal is (midi kind, channel, number).
    """
    seen = OrderedDict()
    for msg in messages:
        key = message_key(msg)
        if key:
            seen.setdefault(key[:3], []).append(key[3])

    # A jog also sends a note when touched, so a moving control comes first.
    # The first one wins: a jog may switch to another cc once it is let go.
    for signal, values in seen.items():
        if signal[0] != "note" and len(values) > 3 and not set(values) <= {0, 127}:
            # High-resolution faders add a second, fine cc numbered 32 higher.
            midi, channel, number = signal
            coarse = (midi, channel, number - 32) if midi == "cc" else None
            return (coarse, seen[coarse]) if coarse in seen else (signal, values)
    for wanted in ("note", "cc"):
        for signal, values in seen.items():
            if signal[0] == wanted and (wanted == "note" or set(values) <= {0, 127}):
                return signal, values
    return None


def guess_type(signal, values):
    if signal[0] == "note" or set(values) <= {0, 127}:
        return "button"
    # A fader only reports changes, while a jog repeats the same small steps.
    repeats = sum(a == b for a, b in zip(values, values[1:]))
    return "jog" if signal[0] == "cc" and repeats > 0.1 * len(values) else "fader"


def find(controls, signal):
    """Return the name of the saved control that sends this signal."""
    midi, channel, number = signal
    return next((name for name, control in controls.items()
                 if control["midi"] == midi and control.get("channel") in (None, channel)
                 and control.get("number") == number), None)


def make_control(kind, signal):
    """Return (name, control) for a control that is not saved yet."""
    midi, channel, number = signal
    where = f"{midi} {number}" if number is not None else midi
    shown = {"button": "Botão", "fader": "Fader", "jog": "Jog"}[kind]
    control = {"label": f"{shown} ({where}, canal {channel})",
               "type": kind, "midi": midi, "channel": channel}
    if number is not None:
        control["number"] = number
    return f"{midi}_{channel}" + ("" if number is None else f"_{number}"), control


def jog_direction(values):
    """Return the settings of a jog from a slow turn to the right."""
    middle = median(values)
    # Around 64: the center is 64. Near 0 or 127: signed numbers from zero.
    center = 32 < middle < 96
    fields = {"encoding": "center64" if center else "twos_complement"}
    if (middle < 64) if center else (middle >= 96):
        fields["inverted"] = True
    return fields

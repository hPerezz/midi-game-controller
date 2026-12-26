"""Work out which MIDI control was used from the messages it sent."""
from collections import OrderedDict
from statistics import median

from .engine import message_key


def detect(kind, messages):
    """Return the MIDI fields for a control of this kind, or None if unclear.

    For a jog, the messages must come from a slow turn to the right.
    """
    seen = OrderedDict()
    for msg in messages:
        key = message_key(msg)
        if key:
            seen.setdefault(key[:3], []).append(key[3])

    if kind == "button":
        # Prefer notes; some mixer buttons send only 0 and 127 as cc.
        options = [k for k in seen if k[0] == "note"] or [
            k for k, values in seen.items() if k[0] == "cc" and set(values) <= {0, 127}]
        return _fields(options[0]) if options else None

    if kind == "fader":
        options = {k: v for k, v in seen.items() if k[0] != "note" and len(set(v)) > 2}
        # High-resolution faders send a second, fine cc numbered 32 higher.
        for midi, channel, number in list(options):
            if midi == "cc" and (midi, channel, number + 32) in options:
                del options[midi, channel, number + 32]
        if not options:
            return None
        return _fields(max(options, key=lambda k: max(options[k]) - min(options[k])))

    options = {k: v for k, v in seen.items() if k[0] == "cc" and len(v) > 2}
    if not options:
        return None
    best = max(options, key=lambda k: len(options[k]))
    middle = median(options[best])
    fields = _fields(best)
    # Around 64: the center is 64. Near 0 or 127: signed numbers from zero.
    center = 32 < middle < 96
    fields["encoding"] = "center64" if center else "twos_complement"
    if (middle < 64) if center else (middle >= 96):
        fields["inverted"] = True
    return fields


def _fields(key):
    midi, channel, number = key
    fields = {"midi": midi, "channel": channel}
    if number is not None:
        fields["number"] = number
    return fields

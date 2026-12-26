"""Find and read MIDI input ports."""
import re
import time

import mido


def names():
    return list(dict.fromkeys(mido.get_input_names()))


def matching(controller):
    return [name for name in names() if any(text in name for text in controller["ports"])]


def base_name(port):
    """Drop the numbering systems add: 'XDJ-XZ (2)' and 'DDJ-400 1' lose the end."""
    port = re.sub(r"\s+\d+:\d+$", "", port)
    return re.sub(r"[\s(]+\d+\)?$", "", port) or port


class Inputs:
    """Several MIDI ports read as one, for controllers that show up as many."""

    def __init__(self, port_names):
        self.names = port_names
        self.ports = []
        try:
            for name in port_names:
                self.ports.append(mido.open_input(name))
        except Exception:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        for port in self.ports:
            port.close()

    def pending(self):
        for port in self.ports:
            yield from port.iter_pending()

    def connected(self):
        return set(self.names) <= set(names())

    def capture(self, wait=20, quiet=1.0, limit=10):
        """Collect one gesture: from the first message until things go quiet."""
        time.sleep(0.2)
        list(self.pending())  # drop anything sent before the prompt
        messages, start, last = [], time.monotonic(), None
        while True:
            for msg in self.pending():
                last = time.monotonic()
                if not messages:
                    start = last
                messages.append(msg)
            now = time.monotonic()
            if last is None and now - start > wait:
                return messages
            if last is not None and (now - last > quiet or now - start > limit):
                return messages
            time.sleep(0.003)

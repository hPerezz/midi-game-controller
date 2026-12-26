# MIDI Game Controller

Play Minecraft, Doom and other games with a DJ controller, or any other MIDI controller. The program reads the MIDI signals and turns them into keyboard and mouse input.

You pick a saved mapping from a menu. If your controller is not there yet, the program learns it: you press each button once and choose what it does in the game. No code needed.

| | Minecraft | Doom |
|---|---|---|
| **Pioneer XDJ-XZ** | ✅ | ✅ |
| **Pioneer XDJ-RX** | ✅ | ✅ |
| **Your controller** | [Add it](#add-your-controller) | [Add it](#add-your-controller) |

## Install

You need Python 3.8 or newer.

```bash
git clone https://github.com/hPerezz/midi-game-controller
cd midi-game-controller
pip install -r requirements.txt
```

**macOS:** allow your terminal in System Settings → Privacy & Security → Accessibility. Without it, the program cannot press keys or move the mouse.

## Play

1. Connect the controller and close DJ software such as rekordbox.
2. Start the program and choose a mapping by its number:

   ```bash
   python midi_game.py
   ```

   Mappings for the controller you have connected come first, marked `[connected]`.
3. Switch to the game. Press `Ctrl+C` in the terminal to stop.

To skip the menu, name the mapping:

```bash
python midi_game.py play pioneer-xdj-xz/minecraft
```

Add `--dry-run` to print the actions without pressing anything. It is a good way to test a mapping.

### Minecraft on the XDJ-XZ

Press **LINK**, then **LOAD 2**, to put deck 2 in control mode. Loading a track on the deck cancels it.

| XDJ-XZ | Minecraft |
|---|---|
| Volume fader up / at zero | Walk forward / stop |
| Deck 2 jog, hand on top | Look left / right |
| Deck 2 CUE | Attack / mine |
| Deck 2 PLAY | Use / place |
| Mixer headphone CUE | Jump |

### Minecraft on the XDJ-RX

| XDJ-RX | Minecraft |
|---|---|
| Pitch slider | Walk forward / back |
| Jog wheel | Look left / right |
| CUE | Attack / mine |
| PLAY | Jump |

## Add your controller

### 1. Teach it the controls

Connect the controller and run:

```bash
python midi_game.py new-controller
```

Choose its MIDI port and give it a name. Then, for each control you want to use:

1. Type a name, like `Left PLAY`.
2. Say what it is: a button, a fader or knob, or a jog wheel.
3. Use it when asked. Press buttons a few times, move faders from end to end, and turn jogs slowly to the **right**.

Press Enter on an empty name to finish. The controller is saved in `controllers/`. Run the command again to add more controls to it.

### 2. Choose what each control does

```bash
python midi_game.py new-mapping
```

Choose the controller and the game. The program goes through the game's actions, and you choose a control for each one or press Enter to skip it. The mapping is saved in `mappings/` and shows up in the menu.

You can save several mappings for the same game by giving them different names.

### 3. Share it

Open a pull request with your new files in `controllers/` and `mappings/`, and everyone with the same controller can use them.

## How it is organized

```
controllers/                 what each controller sends
  pioneer-xdj-xz.json
games/                       the actions of each game and their keys
  minecraft.json
mappings/                    which control does which action, and its settings
  pioneer-xdj-xz/
    minecraft.json
midigame/                    the program
midi_game.py                 start here
```

All of these are text files that you can edit.

### Change the settings

Settings are in the mapping, for example `mappings/pioneer-xdj-xz/minecraft.json`:

```json
{"action": "look_x", "control": "deck2_jog", "sensitivity": 0.25}
```

| Setting | Used with | Meaning |
|---|---|---|
| `sensitivity` | Mouse movement | Higher is faster, negative inverts the direction |
| `above` / `below` | Fader | The action is on while the fader (0 to 127) is above or below this value |
| `hysteresis` | Fader | How far the fader must come back before the action turns off. Avoids flickering |
| `turn` | Jog holding a key | `left` or `right` |

### Add a game

Create a file in `games/`, for example `games/tetris.json`:

```json
{
  "name": "Tetris",
  "actions": {
    "left": {"label": "Move left", "key": "left"},
    "rotate": {"label": "Rotate", "key": "up"}
  }
}
```

Then run `python midi_game.py new-mapping`. An action does one of these:

| Field | Values |
|---|---|
| `key` | A character such as `"w"`, or a [pynput key name](https://pynput.readthedocs.io/en/latest/keyboard.html#pynput.keyboard.Key) such as `"space"`, `"shift"` or `"up"` |
| `mouse` | `"left"`, `"right"` or `"middle"` |
| `mouse_move` | `"x"` or `"y"` (needs a jog, fader or knob) |
| `scroll` | `1` for up, `-1` for down |

### Controller files

The wizard writes these for you. To edit one by hand:

| Field | Meaning |
|---|---|
| `ports` | Text to look for in the MIDI port name |
| `setup` | Optional reminder shown when you start playing |
| `type` | `button`, `fader` or `jog` |
| `midi` | `note`, `cc` or `pitch` |
| `channel` | 1 to 16, or `null` for any |
| `number` | Note or CC number |
| `encoding` | Jog only: `center64` (default) or `twos_complement` |
| `inverted` | Jog only: `true` swaps left and right |
| `fixed_step` | Jog only: `true` ignores speed, so every message counts as one step |

## Commands

| Command | What it does |
|---|---|
| `python midi_game.py` | Menu |
| `python midi_game.py play <mapping>` | Play with a saved mapping |
| `python midi_game.py list` | Show mappings, controllers, games and connected ports |
| `python midi_game.py new-controller` | Learn a controller |
| `python midi_game.py new-mapping` | Connect controls to a game's actions |
| `python midi_game.py monitor` | Show everything the controller sends |

## Problems

- **Controller not found:** run `python midi_game.py list` to see the connected ports. If yours has a different name, use `play <mapping> --choose-port`.
- **Connected, but nothing happens:** run `python midi_game.py monitor` and move something. If nothing shows, put the controller in MIDI or control mode and close other DJ software.
- **Signals show, but the game does not react:** click on the game window, and check the Accessibility permission on macOS.
- **The camera is too fast or slow:** change `sensitivity` in the mapping.

The program has been used on macOS. Windows and Linux are supported in the code but not tested yet.

## Development

```bash
python -m unittest
```

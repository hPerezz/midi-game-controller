# MIDI Game Controller

Play Minecraft, Doom and other games with a DJ controller, or any other MIDI controller. The program reads the MIDI signals and turns them into keyboard and mouse input.

You pick a saved mapping from a menu. If your controller is not there yet, the program learns it: you choose a key, then press the button you want for it. No code needed.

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
2. Start the program, choose a mapping with the arrow keys and press Enter:

   ```bash
   python midi_game.py
   ```

   ```
    ❯ Minecraft  Pioneer XDJ-XZ  █████░░░░░░░░░░░  33%  ● connected
      Doom       Pioneer XDJ-RX  ████████████████ 100%
   ```

   The bar shows how many of the game's actions have a control. Mappings for the connected controller come first.
3. Choose **Play** and switch to the game. The controls light up on the screen as you use them. Press `Ctrl+C` in the terminal to stop.

To skip the menu, name the mapping:

```bash
python midi_game.py play pioneer-xdj-xz/minecraft
```

To check a mapping without pressing any keys, choose **Test without sending anything** in the menu, or add `--dry-run`.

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

Connect it, start `python midi_game.py` and choose **Create a mapping**. Pick the MIDI port and the game. Then, for each thing you want to control:

1. Pick an action from the list, such as `Walk forward  w`. Or choose **Type a key to control** and write the key itself: `w`, `space`, `shift`, `f5`, `left click`, `mouse x`, `scroll up`.
2. Use the control you want for it: press the button, move the fader or turn the jog. The program recognizes it, and you do not need to name anything.

The first time you use a jog, you are also asked to turn it slowly to the **right**, so the program learns its direction.

The percentage goes up as you map. You do not need to reach 100%. Choose **Save** when you are done, and the mapping shows up in the menu.

- **Change it later:** select it in the menu and choose **Edit the mapping**.
- **Remove a control, or pick one from a list:** choose the action and press `Ctrl+C` when it asks you to use the control.
- **Your game is not listed:** choose **Another game**, type its name, and add the keys you need.

### Share it

Open a pull request with your new files in `controllers/`, `mappings/` and `games/`, and everyone with the same controller can use them.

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

A binding can also name a key directly, without a game action: `{"key": "f5", "control": "deck2_cue"}`.

| Setting | Used with | Meaning |
|---|---|---|
| `sensitivity` | Mouse movement | Higher is faster, negative inverts the direction |
| `above` / `below` | Fader | The action is on while the fader (0 to 127) is above or below this value |
| `hysteresis` | Fader | How far the fader must come back before the action turns off. Avoids flickering |
| `turn` | Jog holding a key | `left` or `right` |

### Add a game

**Another game** in the menu is enough to play. To give a game a list of named actions, and a percentage, create a file in `games/`, for example `games/tetris.json`:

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

The program writes these for you. To edit one by hand:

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
| `python midi_game.py edit <mapping>` | Change a saved mapping |
| `python midi_game.py list` | Show mappings and how complete they are, controllers, games and connected ports |
| `python midi_game.py new-mapping` | Choose keys and the controls for them |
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

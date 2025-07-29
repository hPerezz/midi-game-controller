import mido
from pynput.keyboard import Key, Controller as KeyboardController
from pynput.mouse import Button, Controller as MouseController

import pyautogui
import time

# Initialize controllers
keyboard = KeyboardController()
mouse = MouseController()

def list_ports():
    print("Available MIDI input ports:")
    for port in mido.get_input_names():
        print(f"  - {port}")

def handle_midi_message(msg):
    if msg.type == 'note_on':
        # CUE button (note=1) - Left click (shooting)
        if msg.note == 1:
            if msg.velocity > 0:
                mouse.press(Button.left)
            else:
                mouse.release(Button.left)
        
        # PLAY button (note=0) - Space bar (use/open)
        elif msg.note == 0:
            if msg.velocity > 0:
                keyboard.press(Key.space)
            else:
                keyboard.release(Key.space)
    
    elif msg.type == 'control_change':
        # Pitch control (control=29) - W/S keys for forward/backward movement
        if msg.control == 29:
            if msg.value < 60:
                keyboard.press(Key.up)
                keyboard.release(Key.down)
            elif msg.value > 64:
                keyboard.press(Key.down)
                keyboard.release(Key.up)
            else:
                keyboard.release(Key.up)
                keyboard.release(Key.down)
        
        # Jog control (control=16) - A/D keys for strafing
        elif msg.control == 16:
            if msg.value > 64:
                keyboard.press(Key.left)
                keyboard.release(Key.right)
            elif msg.value < 64:
                keyboard.press(Key.right)
                keyboard.release(Key.left)
            else:
                keyboard.release(Key.left)
                keyboard.release(Key.right)
        
        # Add shift key for running (control=17)
        elif msg.control == 17:
            if msg.value > 64:
                keyboard.press(Key.shift)
            else:
                keyboard.release(Key.shift)

def receive_midi(port_name=None):
    if port_name is None:
        port_name = mido.get_input_names()[0]  # use the first available port
    
    print(f"Listening for MIDI messages on: {port_name}")
    with mido.open_input(port_name) as inport:
        for msg in inport:
            print(f"Received: {msg}")
            handle_midi_message(msg)

if __name__ == "__main__":
    list_ports()
    try:
        receive_midi()  # Pass specific port name here if needed
    except KeyboardInterrupt:
        print("\nMIDI listener stopped.")
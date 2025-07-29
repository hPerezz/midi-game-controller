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
        # CUE button (note=1) - Mouse left click
        if msg.note == 1:
            if msg.velocity > 0:
                mouse.press(Button.left)
            else:
                mouse.release(Button.left)
        
        # PLAY button (note=0) - Space bar (jump)
        elif msg.note == 0:
            if msg.velocity > 0:
                keyboard.press(Key.space)
            else:
                keyboard.release(Key.space)
    
    elif msg.type == 'control_change':
        # Pitch control (control=29) - W/S keys
        if msg.control == 29:
            if msg.value < 60:
                keyboard.press('w')
                keyboard.release('s')
            elif msg.value > 64:
                keyboard.press('s')
                keyboard.release('w')
            else:
                keyboard.release('w')
                keyboard.release('s')
        
        
        # Jog control (control=38) - Mouse movement
        elif msg.control == 16:
            if msg.value > 64:
                # go to left using arrow keys
                pyautogui.move(10, 0)
            elif msg.value < 64:
                # Move mouse left (relative movement)  
                pyautogui.move(-10, 0)
            else:
                # dont 
                print("dont do nothing")
                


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
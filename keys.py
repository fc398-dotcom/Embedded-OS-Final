from evdev import InputDevice, list_devices, ecodes

# Find keyboard automatically
keyboard = None

for path in list_devices():
    device = InputDevice(path)
    if ecodes.EV_KEY in device.capabilities():
        if ecodes.KEY_W in device.capabilities()[ecodes.EV_KEY]:
            keyboard = device
            break

if keyboard is None:
    print("Keyboard not found!")
    exit()

print("Keyboard connected! Press WASD.")

for event in keyboard.read_loop():
    if event.type == ecodes.EV_KEY and event.value == 1:
        if event.code == ecodes.KEY_W:
            print("W")
        elif event.code == ecodes.KEY_A:
            print("A")
        elif event.code == ecodes.KEY_S:
            print("S")
        elif event.code == ecodes.KEY_D:
            print("D")

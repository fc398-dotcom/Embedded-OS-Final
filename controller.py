
import time
import threading
import paho.mqtt.client as mqtt
from pynput import keyboard

# MQTT SETTINGS
BROKER = "10.49.241.138"  # Replace with your Pi's IP
PORT = 1883
TOPIC = "pi/data"

# Track pressed keys
pressed_keys = set()
lock = threading.Lock()

# MQTT connection
client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id="mac_controller"
)

client.connect(BROKER, PORT, 60)
client.loop_start()

print("Connected to MQTT!")
print("Use WASD to control the car. Press ESC to quit.")


# Keyboard press
def on_press(key):
    try:
        with lock:
            pressed_keys.add(key.char.lower())
    except AttributeError:
        if key == keyboard.Key.esc:
            return False


# Keyboard release
def on_release(key):
    try:
        with lock:
            pressed_keys.discard(key.char.lower())
    except AttributeError:
        pass


# Start keyboard listener
listener = keyboard.Listener(
    on_press=on_press,
    on_release=on_release
)

listener.start()


# Send MQTT command
def send(command):
    client.publish(TOPIC, command)
    print("Sent:", command)


# Track throttle and steering separately
# Holding W and A sends both FORWARD and LEFT
last_throttle = None
last_steering = None
last_brake_sent = 0

try:
    while listener.is_alive():

        with lock:
            keys = pressed_keys.copy()

        # Throttle control
        if ('w' in keys and 's' in keys) or ('w' in keys and 'z' in keys) or ('z' in keys and 's' in keys):
            throttle = "NO_THROTTLE"
        elif 'w' in keys:
            throttle = "FORWARD"
        elif 's' in keys:
            throttle = "BRAKES"
        elif 'z' in keys:
            throttle = "REVERSE"	
        else:
            throttle = "ROLL_FORWARD"

        # Steering control
        if 'a' in keys and 'd' in keys:
            steering = "STRAIGHT"
        elif 'a' in keys:
            steering = "LEFT"
        elif 'd' in keys:
            steering = "RIGHT"
        else:
            steering = "STRAIGHT"

        # Send throttle when it changes
        # BRAKES repeats every 0.2 seconds
        if throttle != last_throttle or (
            throttle == "BRAKES"
            and time.monotonic() - last_brake_sent >= 0.2
        ):
            send(throttle)
            last_throttle = throttle

            if throttle == "BRAKES":
                last_brake_sent = time.monotonic()

        # Send steering when it changes
        if steering != last_steering:
            send(steering)
            last_steering = steering

        time.sleep(0.01)  # Don't max out the CPU

except KeyboardInterrupt:
    pass

finally:
    client.publish(TOPIC, "STOP")
    time.sleep(0.1)

    listener.stop()
    client.loop_stop()
    client.disconnect()

    print("Controller disconnected. STOP sent.")


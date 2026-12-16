import time
import board 
import busio
import adafruit_pca9685
import paho.mqtt.publish as publish
import paho.mqtt.client as client

from evdev import InputDevice, list_devices, ecodes
keyboard = None

for path in list_devices():
    device = InputDevice(path)
    if ecodes.EV_KEY in device.capabilities()[ecodes.EV_KEY]:
        keyboard = device
        break


TOPIC = "pi/data"
BROKER = "localhost"

i2c = busio.I2C(board.SCL, board.SDA)
pca = adafruit_pca9685.PCA9685(i2c, address=0x40)
pca.frequency = 1000

m1a = pca.channels[11]
m1b = pca.channels[10]

def set_pwm(channel, percent):
    channel.duty_cycle = int(65535 * percent / 100)

def forward(speed):
    set_pwm(m1a, speed)
    
def backwards(speed):
    set_pwm(m1b, speed)

def stop():
    set_pwm(m1a, 0)
    set_pwm(m1b, 0)

pressed = set()

try:
    for event in keyboard.read_loop():
        if event.type == ecodes.EV_KEY:

            if event.value ==1:
                pressed.add(event.code)

            elif event.value == 0:
                pressed.discard(event.code)

            if ecodes.KEY_W in pressed and ecodes.KEY_S not in pressed:
                forward(30)

            elif ecodes.KEY_S in pressed and ecodes.KEY_W not in pressed:
                backwards(30)

            else:
                stop()
except KeyboardInterrupt:
    stop()

finally:
    pca.deinit()
    keyboard.close()
    print('done')

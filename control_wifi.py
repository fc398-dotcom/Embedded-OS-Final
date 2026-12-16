import time
import board 
import busio
import adafruit_pca9685
import paho.mqtt.publish as publish
import paho.mqtt.client as mqtt

TOPIC = "pi/data"
BROKER = "localhost"

i2c = busio.I2C(board.SCL, board.SDA)
pca = adafruit_pca9685.PCA9685(i2c, address=0x40)
pca.frequency = 1000

m1a = pca.channels[13]
m1b = pca.channels[12]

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


def on_connect(client, userdata, flags, reason_code, properties):
    print("Connected to MQTT!")
    client.subscribe(TOPIC)

def on_message(client, userdata, msg):
    command = msg.payload.decode()
    print("Received:", command)

    if command == "FORWARD":
        forward(30)

    elif command == "BACKWARD":
        backwards(30)

    elif command == "LEFT":
        print('left')

    elif command == "RIGHT":
        print('right')

    elif command == "STOP":
        stop()

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_message = on_message

client.connect("localhost", 1883, 60)

try:
    client.loop_forever()

except KeyboardInterrupt:
    print("Shutting down...")

finally:
    stop()
    client.disconnect()
    pca.deinit()
    print("Motors stopped. Disconnected.")


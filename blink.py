import time
import board
import busio
import adafruit_pca9685
import paho.mqtt.publish as publish

TOPIC = "pi/data"
BROKER = "localhost"

i2c = busio.I2C(board.SCL, board.SDA)
pca = adafruit_pca9685.PCA9685(i2c)
pca.frequency = 1000

led = pca.channels[7]

print('pca on and mqtt on')

try: 
    while True:
        led.duty_cycle = 65535
        data = 'LED on'

        publish.single(
                TOPIC,
                str(data),
                hostname=BROKER
        )

        print(f"Sent to Mac: {data}")
        time.sleep(1)

        led.duty_cycle = 0
        data = 'LED off'

        publish.single(
                TOPIC,
                str(data),
                hostname=BROKER
        )

        print(f"Sent to MAc: {data}")
        time.sleep(1)

except KeyboardInterrupt:
    print("\nStopping...")

finally:
    led.duty_cycle = 0
    pca.deinit()


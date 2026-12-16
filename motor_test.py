import time
import board
import busio
import adafruit_pca9685
import paho.mqtt.publish as publish

TOPIC = "pi/data"
BROKER = "localhost"

# Initialize I2C and PCA9685
i2c = busio.I2C(board.SCL, board.SDA)
pca = adafruit_pca9685.PCA9685(i2c)
pca.frequency = 1000

# Assign PWM channels
motor_1A = pca.channels[13]
motor_1B = pca.channels[12]

# Convert percentage to PWM duty cycle
def set_pwm(channel, percentage):
    channel.duty_cycle = int(65535 * percentage / 100)

def stop_motor():
    motor_1A.duty_cycle = 0
    motor_1B.duty_cycle = 0

def motor_action(ch1, ch2, message, duration=3):

    stop_motor()

    # Set motor speed
    set_pwm(motor_1A, ch1)
    set_pwm(motor_1B, ch2)

    print(message)

    publish.single(
        TOPIC,
        message,
        hostname=BROKER
    )

    time.sleep(duration)

    stop_motor()
    time.sleep(1)


print("PCA9685 and MQTT running")

try:
    while True:

        # 1. Clockwise - slow
        motor_action(30, 0, "Motor clockwise - slow")

        # 2. Clockwise - fast
        motor_action(70, 0, "Motor clockwise - fast")

        # 3. Counterclockwise - slow
        motor_action(0, 30, "Motor counterclockwise - slow")

        # 4. Counterclockwise - fast
        motor_action(0, 70, "Motor counterclockwise - fast")

except KeyboardInterrupt:
    print("\nStopping motor...")

finally:
    stop_motor()
    pca.deinit()
    print("Motor stopped. PCA9685 deinitialized.")



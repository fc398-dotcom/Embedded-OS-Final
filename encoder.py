import RPi.GPIO as GPIO
import time
import math

# GPIO configuration (BCM numbering)
ENCODER_A = 5
ENCODER_B = 6

GPIO.setmode(GPIO.BCM)

GPIO.setup(ENCODER_A, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENCODER_B, GPIO.IN, pull_up_down=GPIO.PUD_UP)

encoder_count = 0

def read_encoder():
    global encoder_count
    return encoder_count

def encoder_callback(channel):
    global encoder_count

    if GPIO.input(ENCODER_A) != GPIO.input(ENCODER_B):
        encoder_count += 1
    else:
        encoder_count -= 1

GPIO.add_event_detect(
    ENCODER_A,
    GPIO.BOTH,
    callback=encoder_callback
)

N = 4*11*20
WHEEL_RADIUS = 0.11684

previous_count = read_encoder()
previous_time = time.monotonic()
previous_velocity = 0.0
acceleration = 0.0

try:
    while True:
        print(
            "A:", GPIO.input(ENCODER_A),
            "B:", GPIO.input(ENCODER_B),
            "Count:", encoder_count
        )
        time.sleep(0.1)
        # Read encoder
        current_count = read_encoder()
        current_time = time.monotonic()

        delta_count = current_count - previous_count
        delta_t = current_time - previous_time

        if delta_t > 0:

            # Angular velocity (rad/s)
            angular_velocity = (
                2 * math.pi * delta_count / (N * delta_t)
            )

            # Linear velocity (m/s)
            linear_velocity = angular_velocity * WHEEL_RADIUS

            # Calculate linear acceleration (m/s^2)
            acceleration = (
                linear_velocity - previous_velocity
            ) / delta_t

            # Update previous velocity
            previous_velocity = linear_velocity

            print(f"Angular velocity: {angular_velocity:.3f} rad/s")
            print(f"Linear velocity: {linear_velocity:.3f} m/s")
            print(f"Acceleration: {acceleration:.3f} m/s^2")

        previous_count = current_count
        previous_time = current_time

        time.sleep(0.01)

except KeyboardInterrupt:
    GPIO.cleanup()

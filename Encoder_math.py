
import RPi.GPIO as GPIO
import time
import math
import threading

# ==========================================
# 1. GPIO CONFIGURATION
# ==========================================

ENCODER_A_FL = 17
ENCODER_B_FL = 27
ENCODER_A_FR = 19
ENCODER_B_FR = 26
ENCODER_A_RR = 13
ENCODER_B_RR = 6
ENCODER_A_RL = 22
ENCODER_B_RL = 5

GPIO.setmode(GPIO.BCM)

GPIO.setup(ENCODER_A, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENCODER_B, GPIO.IN, pull_up_down=GPIO.PUD_UP)



# ==========================================
# 2. QUADRATURE COUNTER
# ==========================================

encoder_count = 0
encoder_lock = threading.Lock()

# Encoder state: A is the most significant bit
previous_state = (
        (GPIO.input(ENCODER_A) << 1):
    | GPIO.input(ENCODER_B)
)

# Valid quadrature transitions
# Positive sequence: 00 -> 01 -> 11 -> 10 -> 00

transition_table = [
     0,  1, -1,  0,
    -1,  0,  0,  1,
     1,  0,  0, -1,
     0, -1,  1,  0
]


def encoder_callback(channel):

    global encoder_count, previous_state

    # Read both encoder channels
    A = GPIO.input(ENCODER_A)
    B = GPIO.input(ENCODER_B)

    current_state = (A << 1) | B

    # Determine transition
    index = (previous_state << 2) | current_state

    with encoder_lock:

        encoder_count += transition_table[index]

        previous_state = current_state


def read_encoder():

    with encoder_lock:
        return encoder_count


# Enable interrupts on both channels
GPIO.add_event_detect(
    ENCODER_A,
    GPIO.BOTH,
    callback=encoder_callback
)

GPIO.add_event_detect(
    ENCODER_B,
    GPIO.BOTH,
    callback=encoder_callback
)


# ==========================================
# 3. MOTOR PARAMETERS
# ==========================================

PPR = 11
QUADRATURE_FACTOR = 4

GEAR_RATIO = 20

# Counts per wheel revolution
N = PPR * QUADRATURE_FACTOR * GEAR_RATIO

# Wheel radius (meters)
WHEEL_RADIUS = 0.11684

# Measurement frequency (Hz)
SAMPLING_FREQUENCY = 100
SAMPLING_TIME = 1 / SAMPLING_FREQUENCY


# ==========================================
# 4. INITIALIZE MEASUREMENTS
# ==========================================

previous_count = read_encoder()
previous_time = time.monotonic()


# ==========================================
# 5. MAIN LOOP
# ==========================================

try:

    print("Starting wheel speed measurement...")

    while True:

        # Read encoder and time
        current_count = read_encoder()
        current_time = time.monotonic()

        # Calculate changes
        delta_count = current_count - previous_count
        delta_t = current_time - previous_time

        if delta_t > 0:

            # Angular velocity (rad/s)
            angular_velocity = (
                2 * math.pi * delta_count
                / (N * delta_t)
            )

            # Rotational speed (RPM)
            rpm = angular_velocity * 60 / (2 * math.pi)

            # Linear velocity (m/s)
            linear_velocity = angular_velocity * WHEEL_RADIUS

            # Linear velocity (km/h)
            speed_kmh = linear_velocity * 3.6

            # Direction
            if delta_count > 0:
                direction = "FORWARD"

            elif delta_count < 0:
                direction = "REVERSE"

            else:
                direction = "STOP"

            # Display measurements
            print("--------------------------------")
            print(f"Encoder count: {current_count}")
            print(f"Angular velocity: {angular_velocity:.3f} rad/s")
            print(f"Rotational speed: {rpm:.2f} RPM")
            print(f"Linear velocity: {linear_velocity:.3f} m/s")
            print(f"Speed: {speed_kmh:.2f} km/h")
            print(f"Direction: {direction}")

        # Update previous measurements
        previous_count = current_count
        previous_time = current_time

        time.sleep(SAMPLING_TIME)


except KeyboardInterrupt:

    print("\nStopping encoder measurement...")


finally:

    GPIO.cleanup()
    print("GPIO cleaned up.")


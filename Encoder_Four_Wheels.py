import RPi.GPIO as GPIO
import time
import math
import threading

# GPIO configuration

# wheel: (pin A, pin B, invert)
# Set invert=True for any wheel that reads REVERSE while the car drives
# forward (motors on opposite sides are usually mounted mirrored).
ENCODER_CONFIG = {
    "RR": (17, 27, False),
    "RL": (19, 26, False),
    "FR": (22, 5,  False),
    "FL": (13, 6,  False),
}

WHEEL_ORDER = ["FL", "FR", "RL", "RR"]


# Motor parameters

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

# Print every Nth sample (100 Hz / 20 = 5 prints per second)
PRINT_EVERY = 20


# Quadrature encoder

# Index = (previous_state << 2) | current_state, A is the MSB
# Positive sequence: 00 -> 01 -> 11 -> 10 -> 00
TRANSITION_TABLE = [
     0,  1, -1,  0,
    -1,  0,  0,  1,
     1,  0,  0, -1,
     0, -1,  1,  0
]


class QuadratureEncoder:

    def __init__(self, name, pin_a, pin_b, invert=False):

        self.name = name
        self.pin_a = pin_a
        self.pin_b = pin_b
        self.sign = -1 if invert else 1

        self._count = 0
        self._missed = 0
        self._lock = threading.Lock()

        GPIO.setup(pin_a, GPIO.IN, pull_up_down=GPIO.PUD_UP)
        GPIO.setup(pin_b, GPIO.IN, pull_up_down=GPIO.PUD_UP)

        self._state = self._read_state()

        # Each encoder gets its own callback bound to its own state
        GPIO.add_event_detect(pin_a, GPIO.BOTH, callback=self._callback)
        GPIO.add_event_detect(pin_b, GPIO.BOTH, callback=self._callback)

    def _read_state(self):
        return (GPIO.input(self.pin_a) << 1) | GPIO.input(self.pin_b)

    def _callback(self, channel):

        current_state = self._read_state()

        with self._lock:

            index = (self._state << 2) | current_state
            self._count += TRANSITION_TABLE[index]

            # Both bits changed at once -> an edge was missed
            if (self._state ^ current_state) == 0b11:
                self._missed += 1

            self._state = current_state

    @property
    def count(self):
        with self._lock:
            return self.sign * self._count

    @property
    def missed(self):
        with self._lock:
            return self._missed


# Speed calculation

def compute_speed(delta_count, delta_t):

    # Angular velocity (rad/s)
    angular_velocity = 2 * math.pi * delta_count / (N * delta_t)

    # Rotational speed (RPM)
    rpm = angular_velocity * 60 / (2 * math.pi)

    # Linear velocity (m/s) and (km/h)
    linear_velocity = angular_velocity * WHEEL_RADIUS
    speed_kmh = linear_velocity * 3.6

    if delta_count > 0:
        direction = "FWD"
    elif delta_count < 0:
        direction = "REV"
    else:
        direction = "STOP"

    return {
        "angular_velocity": angular_velocity,
        "rpm": rpm,
        "linear_velocity": linear_velocity,
        "speed_kmh": speed_kmh,
        "direction": direction,
    }


def average_speed(speeds):

    n = len(WHEEL_ORDER)
    avg = {
        key: sum(speeds[name][key] for name in WHEEL_ORDER) / n
        for key in ("angular_velocity", "rpm", "linear_velocity", "speed_kmh")
    }

    if avg["linear_velocity"] > 0:
        avg["direction"] = "FWD"
    elif avg["linear_velocity"] < 0:
        avg["direction"] = "REV"
    else:
        avg["direction"] = "STOP"

    return avg


def print_speeds(encoders, speeds):

    print("-" * 66)
    print(f"{'Wheel':<6}{'Count':>9}{'rad/s':>9}{'RPM':>9}"
          f"{'m/s':>8}{'km/h':>8}{'Dir':>6}{'Missed':>8}")

    for name in WHEEL_ORDER:
        s = speeds[name]
        e = encoders[name]
        print(f"{name:<6}{e.count:>9}{s['angular_velocity']:>9.3f}"
              f"{s['rpm']:>9.2f}{s['linear_velocity']:>8.3f}"
              f"{s['speed_kmh']:>8.2f}{s['direction']:>6}{e.missed:>8}")

    # Average across the four wheels
    avg = average_speed(speeds)
    print("-" * 66)
    print(f"{'AVG':<6}{'':>9}{avg['angular_velocity']:>9.3f}"
          f"{avg['rpm']:>9.2f}{avg['linear_velocity']:>8.3f}"
          f"{avg['speed_kmh']:>8.2f}{avg['direction']:>6}")


# Main loop

GPIO.setmode(GPIO.BCM)

try:

    encoders = {
        name: QuadratureEncoder(name, pin_a, pin_b, invert)
        for name, (pin_a, pin_b, invert) in ENCODER_CONFIG.items()
    }

    previous_counts = {name: enc.count for name, enc in encoders.items()}
    previous_time = time.monotonic()
    next_sample = previous_time + SAMPLING_TIME
    sample_number = 0

    # Latest speeds, available for a controller to use
    wheel_speeds = {}

    print("Starting wheel speed measurement (4 encoders)...")

    while True:

        # Fixed-rate timing so print time doesn't stretch the period
        sleep_time = next_sample - time.monotonic()
        if sleep_time > 0:
            time.sleep(sleep_time)
        next_sample += SAMPLING_TIME

        current_time = time.monotonic()
        delta_t = current_time - previous_time

        if delta_t <= 0:
            continue

        for name, enc in encoders.items():
            current_count = enc.count
            delta_count = current_count - previous_counts[name]
            wheel_speeds[name] = compute_speed(delta_count, delta_t)
            previous_counts[name] = current_count

        previous_time = current_time
        sample_number += 1

        if sample_number % PRINT_EVERY == 0:
            print_speeds(encoders, wheel_speeds)


except KeyboardInterrupt:

    print("\nStopping encoder measurement...")


finally:

    GPIO.cleanup()
    print("GPIO cleaned up.")

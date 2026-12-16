import time
from gpiozero import DigitalOutputDevice, DigitalInputDevice

SENSORS = {            # name: (trig GPIO, echo GPIO)  -- change if these pins are taken
    "sensor1": (23, 24),
    "sensor2": (9, 8),
}
SPEED_OF_SOUND = 343.0   # m/s at ~20 C
TIMEOUT_S = 0.03         # ~5 m round trip; longer means no echo
GAP_S = 0.06             # quiet time between pings so old echoes die out


class Sonar:
    def __init__(self, trig, echo):
        self.trig = DigitalOutputDevice(trig, initial_value=False)
        self.echo = DigitalInputDevice(echo)

    def measure_cm(self):
        # 10 us trigger pulse (Python sleeps a bit longer, which is fine)
        self.trig.on()
        time.sleep(10e-6)
        self.trig.off()

        # wait for the echo pulse to start
        t0 = time.perf_counter()
        while not self.echo.value:
            if time.perf_counter() - t0 > TIMEOUT_S:
                return None
        start = time.perf_counter()

        # time how long the echo pulse stays high
        while self.echo.value:
            if time.perf_counter() - start > TIMEOUT_S:
                return None
        width = time.perf_counter() - start

        return width * SPEED_OF_SOUND * 100 / 2   # there and back -> one way, in cm


def main():
    sonars = {name: Sonar(t, e) for name, (t, e) in SENSORS.items()}
    print("Reading (Ctrl+C to stop)...\n")
    try:
        while True:
            parts = []
            for name, s in sonars.items():       # one at a time
                cm = s.measure_cm()
                parts.append(f"{name}: " + (f"{cm:6.1f} cm" if cm is not None else "   ---   "))
                time.sleep(GAP_S)
            print("   ".join(parts))
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()

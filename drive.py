import time
import board
import busio
import adafruit_pca9685
import paho.mqtt.publish as publish
import paho.mqtt.client as mqtt
import threading
from gpiozero import DigitalOutputDevice, DigitalInputDevice

SENSORS = {            # name: (trig GPIO, echo GPIO)  -- change if these pins are taken
    "sensor1": (23, 24),
    "sensor2": (9, 8),
}


SPEED_OF_SOUND = 343.0   # m/s at ~20 C
TIMEOUT_S = 0.03         # ~5 m round trip; longer means no echo
GAP_S = 0.06             # quiet time between pings so old echoes die out
MIN_VALID_CM = 2         # anything shorter is a glitch, not a real object
OBSTACLE_HITS = 3        # bad readings IN A ROW needed before emergency stop


class Sonar:
    def __init__(self, trig, echo):
        self.trig = DigitalOutputDevice(trig, initial_value=False)
        self.echo = DigitalInputDevice(echo)

    def measure_cm(self):
        # Wait for any old echo to finish first, otherwise we time a
        # half-finished pulse and get a fake short distance
        t0 = time.perf_counter()
        while self.echo.value:
            if time.perf_counter() - t0 > TIMEOUT_S:
                return None

        self.trig.on()
        time.sleep(10e-6)
        self.trig.off()

        t0 = time.perf_counter()

        while not self.echo.value:
            if time.perf_counter() - t0 > TIMEOUT_S:
                return None

        start = time.perf_counter()

        while self.echo.value:
            if time.perf_counter() - start > TIMEOUT_S:
                return None

        width = time.perf_counter() - start

        cm = width * SPEED_OF_SOUND * 100 / 2

        if cm < MIN_VALID_CM:
            return None     # glitch, ignore

        return cm


sonars = {
    name: Sonar(t, e)
    for name, (t, e) in SENSORS.items()
}



TOPIC = "pi/data"
BROKER = "localhost"

i2c = busio.I2C(board.SCL, board.SDA)
pca = adafruit_pca9685.PCA9685(i2c, address=0x40)
pca.frequency = 1000

FR1 = pca.channels[8]
FL1 = pca.channels[11]
BR1 = pca.channels[5]
BL1 = pca.channels[6]

FR2 = pca.channels[9]
FL2 = pca.channels[10]
BR2 = pca.channels[4]
BL2 = pca.channels[7]


current_speed = 0
target_speed =0
accel_step = 5
turn = 0
last_turn_time = 0.0
MAX = 100
step = 0.1
w_held = False
STOP_DISTANCE = 50
obstacle_detected = False
emergency_stop = True
path_clear = False

# Turning
TURN_INNER = 0.3     # inside wheel runs at 30% of speed (lower = sharper turn)
TURN_BOOST = 25      # outside wheel gets +25% speed while turning

motor_lock = threading.Lock()

def set_pwm(a, b, c, d, percent_1, percent_2 ):
    a.duty_cycle = int(65535 * percent_1 / 100)
    b.duty_cycle = int(65535 * percent_1 / 100)
    c.duty_cycle = int(65535 * percent_2 / 100)
    d.duty_cycle = int(65535 * percent_2 / 100)

def forward():
    global w_held, turn
    global emergency_stop, target_speed, current_speed

    with motor_lock:

        # If emergency stopped, only unlock if path is clear
        if emergency_stop:
            if not path_clear:
                print("Cannot move: obstacle detected!")
                return

            emergency_stop = False
            target_speed = 0
            current_speed = 0

            print("Emergency stop cleared. Driving enabled.")

        w_held = True
        # NOTE: no longer resets turn, so W + A / W + D can turn while driving


def reverse():
    global target_speed, w_held, turn

    with motor_lock:
        w_held = False
        turn = 0
        target_speed = 10

        set_pwm(FL2, BL2, FR2, BR2, 10, 10)

def auto_slow():
    global target_speed, w_held, turn

    with motor_lock:
        w_held = False
        # turn is NOT reset here anymore; the controller sends STRAIGHT for that
        #target_speed = 0

def left():
    global turn, last_turn_time

    with motor_lock:
        turn = -1
        last_turn_time = time.monotonic()

def right():
    global turn, last_turn_time

    with motor_lock:
        turn = 1
        last_turn_time = time.monotonic()

def straight():
    global turn

    with motor_lock:
        turn = 0


def nope():
    print('Invaild')

def brakes():
    global target_speed

    with motor_lock:
        target_speed = max(current_speed - 30, 0)

def accel_loop():
    global target_speed

    while True:
        with motor_lock:
            if w_held and not emergency_stop:
                target_speed = min(target_speed + accel_step, MAX)
        time.sleep(0.5)

def stop():
    global target_speed, current_speed, w_held, turn

    with motor_lock:
        w_held = False
        target_speed = 0
        current_speed = 0
        turn = 0

    set_pwm(FL1, BL1, FR1, BR1,  0, 0)


def ultrasonic_loop():
    global obstacle_detected, emergency_stop, path_clear
    global w_held, target_speed, current_speed, turn

    bad_count = 0   # how many cycles in a row saw something too close

    while True:
        readings = []

        for name, sensor in sonars.items():
            distance = sensor.measure_cm()
            readings.append(distance)

            time.sleep(GAP_S)

        # None = no echo = nothing in range = clear
        clear = all(
            distance is None or distance >= STOP_DISTANCE
            for distance in readings
        )

        if clear:
            bad_count = 0
        else:
            bad_count += 1

        with motor_lock:
            # Only count it as an obstacle after several bad readings in a row,
            # so one random bad reading doesn't stop the car
            obstacle_detected = bad_count >= OBSTACLE_HITS
            path_clear = not obstacle_detected

            if obstacle_detected and not emergency_stop:
                print("OBSTACLE! readings (cm):", readings)

            if obstacle_detected:
                emergency_stop = True

                # Immediately cancel all movement requests
                w_held = False
                target_speed = 0
                current_speed = 0
                turn = 0

        time.sleep(0.05)


def motor_loop():
    global current_speed

    while True:
        with motor_lock:

            if emergency_stop:
                current_speed = 0
                target = 0
                direction = 0

            else:
                if w_held:
                    if current_speed < target_speed:
                        current_speed = min(current_speed + 10, target_speed)

                    elif current_speed > target_speed:
                        current_speed = max(current_speed - 2, target_speed)

                else:
                    current_speed = max(current_speed - 2, 0)

                target = current_speed

                # Turn stays on until STRAIGHT (A/D released) or ROLL_FORWARD
                direction = turn

            speed = target

        if emergency_stop:
            set_pwm(FL1, BL1, FR1, BR1, 0, 0)

        else:
            if speed > 0 and direction == -1:      # left: slow left side, boost right
                L_speed = speed * TURN_INNER
                R_speed = min(speed + TURN_BOOST, MAX)

            elif speed > 0 and direction == 1:     # right: boost left side, slow right
                L_speed = min(speed + TURN_BOOST, MAX)
                R_speed = speed * TURN_INNER

            else:
                L_speed = speed
                R_speed = speed

            set_pwm(FL1, BL1, FR1, BR1, L_speed, R_speed)

        time.sleep(step)


def on_connect(client, userdata, flags, reason_code, properties):
    print("Connected to MQTT!")
    client.subscribe(TOPIC)

def on_message(client, userdata, msg):
    command = msg.payload.decode().strip().upper()
    print("Received:", command)

    if command == "FORWARD":
        forward()

    elif command == "ROLL_FORWARD":
        auto_slow()

    elif command == "BRAKES":
        brakes()

    elif command == "LEFT":
        left()

    elif command == "RIGHT":
        right()

    elif command == "STRAIGHT":
        straight()


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_message = on_message

client.connect("localhost", 1883, 60)

motor_thread = threading.Thread(target=motor_loop, daemon=True)
accel_thread = threading.Thread(target=accel_loop, daemon=True)
ultrasonic_thread = threading.Thread(target=ultrasonic_loop, daemon=True)

motor_thread.start()
accel_thread.start()
ultrasonic_thread.start()

try:
    client.loop_forever()

except KeyboardInterrupt:
    print("Shutting down...")

finally:
    with motor_lock:
        target_speed = 0
        current_speed = 0
    stop()
    client.disconnect()
    pca.deinit()
    print("Motors stopped. Disconnected.")

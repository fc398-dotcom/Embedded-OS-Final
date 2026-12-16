import time
import board 
import busio
import adafruit_pca9685
import paho.mqtt.publish as publish
import paho.mqtt.client as mqtt
import threading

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
MAX = 50
step = 0.1
w_held = False

motor_lock = threading.Lock()

def set_pwm(a, b, c, d, percent_1, percent_2 ):
    a.duty_cycle = int(65535 * percent_1 / 100)
    b.duty_cycle = int(65535 * percent_1 / 100)
    c.duty_cycle = int(65535 * percent_2 / 100)
    d.duty_cycle = int(65535 * percent_2 / 100)

def forward():
    global w_held, turn
    
    with motor_lock:
        w_held = True
        turn = 0

def auto_slow():
    global target_speed, w_held, turn

    with motor_lock:
        w_held = False
        turn = 0
        #target_speed = 0

def left():
    global w_held, turn

    with motor_lock:
        turn = -1

    #set_pwm(M1a, m2b, M2a, m1b, 10, 5)

def right():
    global w_held, turn

    with motor_lock:
        turn = 1

    #set_pwm(M1a, m2b, M2a, m1b, 5, 10)


def nope():
    print('Invaild')

def brakes():
    global target_speed
    
    with motor_lock:
        target_speed = max(target_speed - 20, 0)

def accel_loop():
    global target_speed

    while True:
        with motor_lock:
            if w_held:
                target_speed = min(target_speed + accel_step, MAX)
        time.sleep(0.5)

def stop():
    global target_speed, current_speed, w_held

    with motor_lock:
        w_held = False
        target_speed = 0
        current_speed = 0
        turn = 0

    set_pwm(FL1, BL1, FR1, BR1,  0, 0)

def motor_loop():
    global current_speed
    
    while True:
        with motor_lock:
            if w_held:
                if current_speed < target_speed:
                    current_speed = min(current_speed + 10, target_speed)

                elif current_speed > target_speed:
                    current_speed = max(current_speed - 2, target_speed)
            else:
                current_speed = max(current_speed -2, 0)
            
            speed = current_speed
            direction = turn

        if direction == -1:
            L_speed  = max(speed -20, 0)
            R_speed = speed

        elif direction == 1:
            L_speed = speed
            R_speed = max(speed -20, 0)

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

    elif command == "STOP":
        stop()

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

client.on_connect = on_connect
client.on_message = on_message

client.connect("localhost", 1883, 60)

motor_thread = threading.Thread(target=motor_loop, daemon=True)
accel_thread = threading.Thread(target=accel_loop, daemon=True)

motor_thread.start()
accel_thread.start()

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


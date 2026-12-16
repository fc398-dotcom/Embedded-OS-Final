import asyncio
from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from av import VideoFrame
from picamera2 import Picamera2
import board
import adafruit_mpu6050
import asyncio
import paho.mqtt.client as mqtt
import time
from gpiozero import DigitalOutputDevice, DigitalInputDevice
import adafruit_ads1x15.ads1115 as ADS
from adafruit_ads1x15.analog_in import AnalogIn
import RPi.GPIO as GPIO
import math
import threading


# Initialize MPU6050
i2c = board.I2C()
mpu = adafruit_mpu6050.MPU6050(i2c)

# =====================================
# ADS1115 BATTERY MONITOR
# =====================================

ads = ADS.ADS1115(i2c)
ads.gain = 1

battery_channel = AnalogIn(ads, 0)

R1 = 33000.0
R2 = 10000.0

DIVIDER_RATIO = (R1 + R2) / R2

battery_data = {
    "voltage": None
}

# Store latest accelerometer readings
imu_data = {
    "x": 0.0,
    "y": 0.0
}


# =====================================
# ULTRASONIC SENSOR INITIALIZATION
# =====================================

SENSORS = {
    "sensor1": (23, 24),
    "sensor2": (9, 8),
}

SPEED_OF_SOUND = 343.0
TIMEOUT_S = 0.03
GAP_S = 0.06

ultrasonic_data = {
    "sensor1": None,
    "sensor2": None
}


class Sonar:

    def __init__(self, trig, echo):
        self.trig = DigitalOutputDevice(
            trig,
            initial_value=False
        )

        self.echo = DigitalInputDevice(echo)

    def measure_cm(self):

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

        return width * SPEED_OF_SOUND * 100 / 2



sonars = {
    name: Sonar(trig, echo)
    for name, (trig, echo) in SENSORS.items()
}


# =====================================
# ENCODER INITIALIZATION
# =====================================

ENCODERS = {
    "FL": (17, 27),
    "FR": (19, 26),
    "RR": (13, 6),
    "RL": (22, 5)
}

PPR = 11
QUADRATURE_FACTOR = 4
GEAR_RATIO = 20

N = PPR * QUADRATURE_FACTOR * GEAR_RATIO

WHEEL_RADIUS = 0.11684

SAMPLING_FREQUENCY = 100
SAMPLING_TIME = 1 / SAMPLING_FREQUENCY

GPIO.setmode(GPIO.BCM)

encoder_counts = {
    name: 0 for name in ENCODERS
}

previous_states = {}

encoder_lock = threading.Lock()

transition_table = [
     0,  1, -1,  0,
    -1,  0,  0,  1,
     1,  0,  0, -1,
     0, -1,  1,  0
]


# Configure all encoder pins
for name, (pin_a, pin_b) in ENCODERS.items():

    GPIO.setup(pin_a, GPIO.IN, pull_up_down=GPIO.PUD_UP)
    GPIO.setup(pin_b, GPIO.IN, pull_up_down=GPIO.PUD_UP)

    previous_states[name] = (
        (GPIO.input(pin_a) << 1) |
        GPIO.input(pin_b)
    )


# Encoder callback
def encoder_callback(channel):

    with encoder_lock:

        for name, (pin_a, pin_b) in ENCODERS.items():

            if channel != pin_a and channel != pin_b:
                continue

            A = GPIO.input(pin_a)
            B = GPIO.input(pin_b)

            current_state = (A << 1) | B

            index = (
                (previous_states[name] << 2) |
                current_state
            )

            encoder_counts[name] += transition_table[index]

            previous_states[name] = current_state


# Enable encoder interrupts
for name, (pin_a, pin_b) in ENCODERS.items():

    GPIO.add_event_detect(
        pin_a,
        GPIO.BOTH,
        callback=encoder_callback
    )

    GPIO.add_event_detect(
        pin_b,
        GPIO.BOTH,
        callback=encoder_callback
    )


# =====================================
# AVERAGE ENCODER SPEED
# =====================================

speed_data = {
    "speed": 0.0
}


async def read_encoder_speed(app):

    previous_counts = {
        name: 0 for name in ENCODERS
    }

    previous_time = time.monotonic()

    while True:

        try:

            current_time = time.monotonic()

            with encoder_lock:
                current_counts = encoder_counts.copy()

            delta_t = current_time - previous_time

            if delta_t > 0:

                wheel_speeds = []

                for name in ENCODERS:

                    delta_count = (
                        current_counts[name] -
                        previous_counts[name]
                    )

                    angular_velocity = (
                        2 * math.pi * delta_count
                        / (N * delta_t)
                    )

                    linear_velocity = (
                        angular_velocity * WHEEL_RADIUS
                    )

                    speed_ms = linear_velocity

                    wheel_speeds.append(speed_ms)

                # Average absolute speed of all four wheels
                average_speed = sum(
                    abs(speed) for speed in wheel_speeds
                ) / len(wheel_speeds)

                speed_data["speed"] = round(
                    average_speed, 2
                )

            previous_counts = current_counts
            previous_time = current_time

        except Exception as e:

            print("Encoder Error:", e)

        await asyncio.sleep(SAMPLING_TIME)

# =====================================
# MQTT MOTOR COMMAND LISTENER
# =====================================

TOPIC = "pi/data"
BROKER = "localhost"

motor_command = {
    "command": "STOP"
}

def on_mqtt_connect(client, userdata, flags, reason_code, properties):
    print("Dashboard MQTT connected!")
    client.subscribe(TOPIC)


def on_mqtt_message(client, userdata, msg):
    command = msg.payload.decode().strip().upper()

    print("Dashboard received:", command)

    valid_commands = [
        "FORWARD",
        "ROLL_FORWARD",
        "LEFT",
        "BRAKES",
        "RIGHT",
        "STOP"
    ]

    if command in valid_commands:
        motor_command["command"] = command


mqtt_client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2
)

mqtt_client.on_connect = on_mqtt_connect
mqtt_client.on_message = on_mqtt_message


# Initialize Raspberry Pi camera
cam = Picamera2()

cam.configure(
    cam.create_video_configuration(
        main={
            "size": (640, 480),
            "format": "RGB888"
        }
    )
)

cam.start()

pcs = set()



# Continuously read IMU data
async def read_imu(app):
    while True:
        try:
            ax, ay, az = mpu.acceleration

            imu_data["x"] = round(ax, 2)
            imu_data["y"] = round(ay, 2)

        except Exception as e:
            print("IMU Error:", e)

        await asyncio.sleep(0.1)


# =====================================
# CONTINUOUS BATTERY VOLTAGE READING
# =====================================

async def read_battery(app):

    while True:
        try:
            adc_voltage = battery_channel.voltage

            battery_voltage = adc_voltage * DIVIDER_RATIO

            battery_data["voltage"] = round(
                battery_voltage, 2
            )

        except Exception as e:
            print("Battery Error:", e)
            battery_data["voltage"] = None

        # Read battery every 2 seconds
        await asyncio.sleep(2)



# =====================================
# CONTINUOUS ULTRASONIC SENSOR READING
# =====================================

def read_ultrasonic_blocking():

    for name, sensor in sonars.items():

        cm = sensor.measure_cm()

        ultrasonic_data[name] = (
            round(cm, 1) if cm is not None else None
        )

        time.sleep(GAP_S)


async def read_ultrasonic(app):

    while True:

        try:
            await asyncio.to_thread(
                read_ultrasonic_blocking
            )

        except Exception as e:
            print("Ultrasonic Error:", e)

        await asyncio.sleep(0.05)


# Camera video stream
class CameraStreamTrack(VideoStreamTrack):

    async def recv(self):
        pts, time_base = await self.next_timestamp()

        frame = await asyncio.to_thread(cam.capture_array)

        video_frame = VideoFrame.from_ndarray(
            frame,
            format="bgr24"
        )

        video_frame.pts = pts
        video_frame.time_base = time_base

        return video_frame


# Serve webpage
async def index(request):
    return web.Response(
        text=HTML,
        content_type="text/html"
    )


# Handle WebRTC connection
async def offer(request):

    params = await request.json()

    browser_offer = RTCSessionDescription(
        sdp=params["sdp"],
        type=params["type"]
    )

    pc = RTCPeerConnection()
    pcs.add(pc)

    @pc.on("connectionstatechange")
    async def on_connectionstatechange():
        print("WebRTC connection:", pc.connectionState)

        if pc.connectionState == "failed":
            await pc.close()

        if pc.connectionState == "closed":
            pcs.discard(pc)

    print("New browser connected!")

    await pc.setRemoteDescription(browser_offer)

    pc.addTrack(CameraStreamTrack())

    answer = await pc.createAnswer()

    await pc.setLocalDescription(answer)

    print("WebRTC answer created!")

    return web.json_response({
        "sdp": pc.localDescription.sdp,
        "type": pc.localDescription.type
    })

# Send encoder speed to dashboard
async def get_speed(request):
    return web.json_response(speed_data)

# Send IMU readings to dashboard
async def get_imu(request):
    return web.json_response(imu_data)

# Send battery voltage to dashboard
async def get_battery(request):
    return web.json_response(battery_data)

# Send ultrasonic readings to dashboard
async def get_ultrasonic(request):
    return web.json_response(ultrasonic_data)

# Send motor command to dashboard
async def get_motor(request):
    return web.json_response(motor_command)

# Clean up when server shuts down
async def on_shutdown(app):
    await asyncio.gather(
        *[pc.close() for pc in pcs],
        return_exceptions=True
    )

    pcs.clear()
    cam.stop()
    GPIO.cleanup()

# HTML webpage
HTML = """
<!DOCTYPE html>
<html>

<head>
    <title>Raspberry Pi Camera</title>

    <style>
        body {
            background: #171717;
            color: white;
            font-family: Arial;
            text-align: center;
            padding: 10px;
            margin: 0;
        }

        h1 {
            font-size: 24px;
            margin: 5px 0 15px 0;
        }
        
        video {
            width: 60%;
            max-width: 700px;
            height: 500px;
            object-fit: contain;
            border-radius: 12px;
            background: black;
        }
        .dashboard {
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 10px;
        }

        .speed-box {
            background: #292929;
            border: 1px solid #444;
            border-radius: 12px;
            padding: 15px 40px;
            width: 300px;
            text-align: center;
        }

        .speed-box h2 {
            font-size: 18px;
            color: #cccccc;
        }

        .speed-value {
            font-size: 45px;
            font-weight: bold;
            color: #4ade80;
        }

        .unit {
            font-size: 18px;
        }

        .speed-box p {
            color: #999;
            font-size: 12px;
        }


        
        /* WASD keyboard display */
        #wasd-display {
            position: fixed;
            bottom: 20px;
            left: 55px;
            background: #292929;
            padding: 12px;
            border-radius: 12px;
            z-index: 1000;
            text-align: center;
        }

        .wasd-row {
            display: flex;
            justify-content: center;
            gap: 8px;
            margin-bottom: 8px;
        }

        .wasd-key {
            width: 54px;
            height: 54px;
            background: #414954;
            color: white;
            border: 2px solid #697482;
            border-radius: 7px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
            font-weight: bold;
        }

        .wasd-key.active {
            background: #16a34a;
            border-color: #4ade80;
            color: white;
            box-shadow: 0 0 15px #16a34a;
            transition: background 0.1s;
        }

        .wasd-label {
            color: #aaa;
            font-size: 10px;
            margin-top: 8px;
            letter-spacing: 1px;
        }

        /* IMU Dashboard */
        #imu-display {
            position: fixed;
            top: 20px;
            left: 20px;
            background: #292929;
            color: white;
            padding: 15px;
            border-radius: 12px;
            z-index: 1000;
            min-width: 250px;
            font-family: Arial, sans-serif;
        }

        #imu-display h3 {
            font-size: 18px;
            color: #aaa;
            margin-top: 0;
            letter-spacing: 1px;
        }

        .imu-reading {
            font-size: 30px;
            margin: 8px 0;
            font-weight: bold;
            color: #4ade80;
        }


        /* Battery Dashboard */

        #battery-display {
            position: fixed;
            bottom: 20px;
            right: 20px;
            background: #292929;
            color: white;
            padding: 15px;
            border-radius: 12px;
            z-index: 1000;
            min-width: 250px;
            font-family: Arial, sans-serif;
            text-align: center;
        }

        #battery-display h3 {
            font-size: 18px;
            color: #aaa;
            margin-top: 0;
            letter-spacing: 1px;
        }

        .battery-reading {
            font-size: 36px;
            margin: 8px 0;
            font-weight: bold;
            color: #4ade80;
        }

        .battery-unit {
            font-size: 18px;
            color: #4ade80;
        }


        /* Ultrasonic Sensor Dashboard */

        #ultrasonic-display {
            position: fixed;
            top: 20px;
            right: 20px;
            background: #292929;
            color: white;
            padding: 15px;
            border-radius: 12px;
            z-index: 1000;
            min-width: 250px;
            font-family: Arial, sans-serif;
            text-align: center;
        }

        #ultrasonic-display h3 {
            font-size: 18px;
            color: #aaa;
            margin-top: 0;
            letter-spacing: 1px;
        }

        .ultrasonic-reading {
            font-size: 30px;
            margin: 8px 0;
            font-weight: bold;
            color: #4ade80;
        }

        .ultrasonic-unit {
            font-size: 16px;
            color: #4ade80;
        }

    </style>
</head>

<body>

    <h1>Raspberry Pi Live Camera</h1>

    <p id="status">Connecting...</p>

    <div class="dashboard">

        <div class="speed-box">
            <h2>Current Speed</h2>

            <div class="speed-value">
                <span id="speed">0.0</span>
                <span class="unit">m/s</span>
            </div>

            <p>Live Measurement</p>
        </div>

        <video id="video" autoplay playsinline controls></video>

    </div>

    <script>

        async function startCamera() {

            const video = document.getElementById("video");
            const status = document.getElementById("status");

            const pc = new RTCPeerConnection();

            pc.oniceconnectionstatechange = () => {
                console.log("ICE:", pc.iceConnectionState);
            };

            pc.onconnectionstatechange = () => {
                console.log("Connection:", pc.connectionState);
                status.innerText = "Connection: " + pc.connectionState;
            };

            pc.onicegatheringstatechange = () => {
                console.log("ICE gathering:", pc.iceGatheringState);
            };

            pc.addTransceiver("video", {
                direction: "recvonly"
            });

            pc.ontrack = (event) => {
                video.srcObject = event.streams[0];
                status.innerText = "Camera connected!";
            };

            const offer = await pc.createOffer();

            await pc.setLocalDescription(offer);

            // Wait for ICE gathering to finish
            await new Promise((resolve) => {

                if (pc.iceGatheringState === "complete") {
                    resolve();
                    return;
                }

                pc.addEventListener(
                    "icegatheringstatechange",
                    () => {
                        if (pc.iceGatheringState === "complete") {
                            resolve();
                        }
                    }
                );

            });

            // Send offer to Raspberry Pi
            const response = await fetch("/offer", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(pc.localDescription)
            });

            if (!response.ok) {
                throw new Error("Server error: " + response.status);
            }

            const answer = await response.json();

            await pc.setRemoteDescription(answer);

        }

        startCamera().catch(error => {

            document.getElementById("status").innerText =
                "Error: " + error.message;

            console.error(error);

        });

        // =====================================
        // ENCODER SPEED DASHBOARD UPDATE
        // =====================================

        async function updateSpeed() {

            try {

                const response = await fetch("/speed");

                if (!response.ok) {
                    throw new Error("Speed server error");
                }

                const data = await response.json();

                document.getElementById("speed").innerText =
                    data.speed.toFixed(1);

            } catch (error) {

                console.error("Speed update error:", error);

            }
        }

        // Update every 100 milliseconds
        setInterval(updateSpeed, 100);
        updateSpeed();



        // Update IMU readings from Raspberry Pi
        async function updateIMU() {
            try {
                const response = await fetch("/imu");

                if (!response.ok) {
                    throw new Error("IMU server error");
                }

                const data = await response.json();

                document.getElementById("imu-x").innerText =
                    data.x.toFixed(2);

                document.getElementById("imu-y").innerText =
                    data.y.toFixed(2);

            } catch (error) {
                console.error("IMU update error:", error);
            }
        }

        // Update every 100 milliseconds
        setInterval(updateIMU, 100);
        updateIMU();


        // =====================================
        // BATTERY VOLTAGE DASHBOARD UPDATE
        // =====================================

        async function updateBattery() {

            try {

                const response = await fetch("/battery");

                if (!response.ok) {
                    throw new Error("Battery server error");
                }

                const data = await response.json();

                document.getElementById("battery-voltage").innerText =
                    data.voltage !== null
                        ? data.voltage.toFixed(2)
                        : "---";

            } catch (error) {

                console.error("Battery update error:", error);

            }
        }

        // Update every 2 seconds
        setInterval(updateBattery, 2000);
        updateBattery();


        // =====================================
        // ULTRASONIC SENSOR DASHBOARD UPDATE
        // =====================================

        async function updateUltrasonic() {

            try {

                const response = await fetch("/ultrasonic");

                if (!response.ok) {
                    throw new Error("Ultrasonic server error");
                }

                const data = await response.json();

                document.getElementById("ultrasonic-1").innerText =
                    data.sensor1 !== null
                        ? data.sensor1.toFixed(1)
                        : "---";

                document.getElementById("ultrasonic-2").innerText =
                    data.sensor2 !== null
                        ? data.sensor2.toFixed(1)
                        : "---";

            } catch (error) {

                console.error("Ultrasonic update error:", error);

            }
        }

        setInterval(updateUltrasonic, 150);
        updateUltrasonic();


        // =====================================
        // MQTT WASD DISPLAY
        // =====================================

        async function updateMotorDisplay() {

            try {
                const response = await fetch("/motor");

                if (!response.ok) {
                    throw new Error("Motor endpoint error");
                }

                const data = await response.json();

                const command = data.command;

                // Turn all keys gray
                ["w", "a", "s", "d"].forEach(key => {
                    document.getElementById("key-" + key)
                        .classList.remove("active");
                });

                // Match MQTT commands to keyboard keys
                const keyMap = {
                    "FORWARD": "w",
                    "LEFT": "a",
                    "BRAKES": "s",
                    "RIGHT": "d"
                };

                // Light up the appropriate key
                if (keyMap[command]) {

                    document.getElementById(
                        "key-" + keyMap[command]
                    ).classList.add("active");

                }

            } catch (error) {
                console.error("Motor display error:", error);
            }
        }

        setInterval(updateMotorDisplay, 100);
        updateMotorDisplay();



    </script>


    <!-- WASD Controls Display -->
    <div id="wasd-display">

        <div class="wasd-row">
            <div class="wasd-key" id="key-w">W</div>
        </div>

        <div class="wasd-row">
            <div class="wasd-key" id="key-a">A</div>
            <div class="wasd-key" id="key-s">S</div>
            <div class="wasd-key" id="key-d">D</div>
        </div>

        <div class="wasd-label">MOVEMENT CONTROLS</div>

    </div>


    
    <!-- IMU Display -->
    <div id="imu-display">
        <h3>IMU Acceleration</h3>

        <div class="imu-reading">
            X: <span id="imu-x">0.00</span>
            <span class="unit">m/s²</span>
        </div>

        <div class="imu-reading">
            Y: <span id="imu-y">0.00</span> 
            <span class="unit">m/s²</span>
        </div>

        <p style="color: #999; font-size: 12px;">
            Live Acceleration Measurements
        </p>

    </div>


    <!-- Battery Voltage Display -->

    <div id="battery-display">

        <h3>Battery Voltage</h3>

        <div class="battery-reading">
            <span id="battery-voltage">---</span>
            <span class="battery-unit">V</span>
        </div>

        <p style="color: #999; font-size: 12px;">
            Live Battery Measurement
        </p>

    </div>


    <!-- Ultrasonic Sensor Display -->

    <div id="ultrasonic-display">

        <h3>Ultrasonic Distance</h3>

        <div class="ultrasonic-reading">
            Sensor 1:
            <span id="ultrasonic-1">---</span>
            <span class="ultrasonic-unit">cm</span>
        </div>

        <div class="ultrasonic-reading">
            Sensor 2:
            <span id="ultrasonic-2">---</span>
            <span class="ultrasonic-unit">cm</span>
        </div>

        <p style="color: #999; font-size: 12px;">
            Live Sensor Measurements
        </p>

    </div>

</body>
</html>
"""


# Start web server
app = web.Application()

app.router.add_get("/", index)
app.router.add_post("/offer", offer)
app.router.add_get("/motor", get_motor)
app.router.add_get("/speed", get_speed)

# IMU endpoint
app.router.add_get("/imu", get_imu)

# Battery Voltage
app.router.add_get("/battery", get_battery)

# Ultrasonic endpoint
app.router.add_get("/ultrasonic", get_ultrasonic)

# Start background IMU reader
async def start_imu(app):
    app["imu_task"] = asyncio.create_task(read_imu(app))

async def stop_imu(app):
    app["imu_task"].cancel()
    try:
        await app["imu_task"]
    except asyncio.CancelledError:
        pass

# Start battery reader
async def start_battery(app):
    app["battery_task"] = asyncio.create_task(
        read_battery(app)
    )


async def stop_battery(app):
    app["battery_task"].cancel()

    try:
        await app["battery_task"]
    except asyncio.CancelledError:
        pass


# Start MQTT listener
async def start_mqtt(app):
    mqtt_client.connect(BROKER, 1883, 60)
    mqtt_client.loop_start()


# Stop MQTT listener
async def stop_mqtt(app):
    mqtt_client.disconnect()
    mqtt_client.loop_stop()


# Start encoder speed reader
async def start_encoder(app):

    app["encoder_task"] = asyncio.create_task(
        read_encoder_speed(app)
    )


# Stop encoder speed reader
async def stop_encoder(app):

    app["encoder_task"].cancel()

    try:
        await app["encoder_task"]

    except asyncio.CancelledError:
        pass


# Start ultrasonic background reader
async def start_ultrasonic(app):
    app["ultrasonic_task"] = asyncio.create_task(
        read_ultrasonic(app)
    )


async def stop_ultrasonic(app):
    app["ultrasonic_task"].cancel()

    try:
        await app["ultrasonic_task"]

    except asyncio.CancelledError:
        pass


app.on_startup.append(start_imu)
app.on_cleanup.append(stop_imu)

app.on_startup.append(start_battery)
app.on_cleanup.append(stop_battery)

app.on_startup.append(start_ultrasonic)
app.on_cleanup.append(stop_ultrasonic)

app.on_startup.append(start_encoder)
app.on_cleanup.append(stop_encoder)

app.on_startup.append(start_mqtt)
app.on_cleanup.append(stop_mqtt)

app.on_shutdown.append(on_shutdown)

web.run_app(app, host="0.0.0.0", port=8080)


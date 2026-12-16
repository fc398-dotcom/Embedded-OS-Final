import time
from picamzero import Camera
import paho.mqtt.client as mqtt
import cv2


TOPIC = "pi/data"
BROKER = "localhost"

cam = Camera()

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect(BROKER, 1883, 60)
client.loop_start()

try: 
    while True:
        frame = cam.capture_array()
        frame  = cv2.resize(frame, (640,480))
        
        frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)


        success, encoded = cv2.imencode(
                ".jpg", 
                frame, 
                [cv2.IMWRITE_JPEG_QUALITY, 50]
        )

        if success:
            client.publish(
                    TOPIC,
                    payload=encoded.tobytes(),
                    qos=0
            )

        time.sleep(0.05)

except KeyboardInterrupt:
    print("\nStopping...")

finally:
    client.loop_stop()
    client.disconnect()

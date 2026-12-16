import time
import paho.mqtt.publish as publish

TOPIC = "pi/data"

while True:
    #print("Did this work?")

    data = "Yes it worked!"

    publish.single(TOPIC, str(data), hostname="localhost")
    print(f"Sent: {data}") 

    time.sleep(2)

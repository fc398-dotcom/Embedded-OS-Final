import RPi.GPIO as GPIO
import time

GPIO.setmode(GPIO.BCM)

GPIO.setup(17, GPIO.IN)
GPIO.setup(27, GPIO.IN)

last_A = GPIO.input(17)
last_B = GPIO.input(27)

while True:
    A = GPIO.input(17)
    B = GPIO.input(27)

    if A != last_A or B != last_B:
        print("A:", A, "B:", B)

    last_A = A
    last_B = B

    time.sleep(0.001)

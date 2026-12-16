import RPi.GPIO as GPIO
import time

ENCODER_A = 5
ENCODER_B = 6

GPIO.setmode(GPIO.BCM)

GPIO.setup(ENCODER_A, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENCODER_B, GPIO.IN, pull_up_down=GPIO.PUD_UP)

while True:
    A = GPIO.input(ENCODER_A)
    B = GPIO.input(ENCODER_B)

    print("A:", A, "B:", B)

    time.sleep(0.1)

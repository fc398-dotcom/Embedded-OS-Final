
from picamzero import Camera
import time

cam = Camera()
cam.start_preview()
time.sleep(20)
cam.stop_preview()

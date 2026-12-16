import time
import board
import adafruit_mpu6050

# Connect to the MPU6050 at address 0x68
i2c = board.I2C()
mpu = adafruit_mpu6050.MPU6050(i2c)
print("MPU6050 found!\n")

# Calibrate gyro: keep the board still
print("Calibrating gyro... keep it still")
N = 500
gx = gy = gz = 0.0
for _ in range(N):
    x, y, z = mpu.gyro
    gx += x; gy += y; gz += z
    time.sleep(0.004)
off = (gx / N, gy / N, gz / N)
print(f"Gyro offsets: x={off[0]:+.4f}  y={off[1]:+.4f}  z={off[2]:+.4f}\n")

try:
    while True:
        ax, ay, az = mpu.acceleration
        rx, ry, rz = mpu.gyro
        rx -= off[0]; ry -= off[1]; rz -= off[2]
        temp = mpu.temperature

        print(f"Accel (m/s^2)  x:{ax:+6.2f}  y:{ay:+6.2f}  z:{az:+6.2f}")
        print(f"G-force        x:{ax/9.81:+6.2f}  y:{ay/9.81:+6.2f}  z:{az/9.81:+6.2f}")
        print(f"Gyro (rad/s)   x:{rx:+6.3f}  y:{ry:+6.3f}  z:{rz:+6.3f}")
        print(f"Temp: {temp:.1f} C")
        print("-" * 50)
        time.sleep(0.5)
except KeyboardInterrupt:
    print("\nStopped.")

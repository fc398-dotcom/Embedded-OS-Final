import time
from smbus2 import SMBus, i2c_msg

for busnum in (1, 4):
    bus = SMBus(busnum)
    print(f"--- bus {busnum} ---")
    for _ in range(5):
        try:
            bus.write_byte(0x57, 0x01)
            time.sleep(0.3)
            m = i2c_msg.read(0x57, 3)
            bus.i2c_rdwr(m)
            b = list(m)
            raw = (b[0] << 16) | (b[1] << 8) | b[2]
            print(" ".join(f"{x:02X}" for x in b), "->", raw, "raw ->", raw / 1000, "mm")
        except OSError as e:
            print("I2C error:", e)
    bus.close()

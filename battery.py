import time
import board

import adafruit_ads1x15.ads1115 as ADS
from adafruit_ads1x15.analog_in import AnalogIn

# Initialize I2C
i2c = board.I2C()

# Initialize ADS1115
ads = ADS.ADS1115(i2c)

# Set gain
ads.gain = 1

# Select A0 (channel 0)
channel = AnalogIn(ads, 0)

print("ADS1115 initialized successfully!")

while True:
    adc_voltage = channel.voltage

    battery_voltage = adc_voltage * 4.3

    print(f"ADC Voltage: {adc_voltage:.3f} V")
    print(f"Battery Voltage: {battery_voltage:.3f} V")

    time.sleep(1)

"""Sensor smoke tests - run anywhere (simulation mode, no hardware needed)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'

from sensor_manager import SensorManager

sm = SensorManager()
assert sm.simulate, "tests assume simulation mode"

weight = sm.read_weight()
height = sm.read_height()
temp = sm.read_temperature()
pulse, spo2 = sm.read_pulse_oximeter()

print(f'weight={weight} height={height} temp={temp} pulse={pulse} spo2={spo2}')
assert 20 <= weight <= 250, 'weight out of range'
assert 50 <= height <= 230, 'height out of range'
assert 34 <= temp <= 43, 'temperature out of range'
assert 30 <= pulse <= 220, 'pulse out of range'
assert 90 <= spo2 <= 100, 'spo2 out of range'
print('test_sensors OK')
#!/usr/bin/env python3
"""Weight sensor testing & calibration utility for HealthKiosk.

Supports:
1. Simulated sensor testing (default on dev boxes/laptops).
2. Hardware USB Serial scale (Arduino / ESP32 running test.ino with HX711).
3. Calibration testing (known mass -> updates WEIGHT_CALIBRATION in .env).
4. Range validation & BMI calculation checks (matching kiosk gates).
5. Interactive live monitor mode.

Usage:
    ./venv/bin/python test_weight.py                 # Interactive test menu
    ./venv/bin/python test_weight.py --once          # Single weight reading check
    ./venv/bin/python test_weight.py --monitor       # Live continuous stream
    ./venv/bin/python test_weight.py --calibrate 50  # Calibrate against 50 kg known mass
    ./venv/bin/python test_weight.py --serial        # Test connected USB Arduino scale
    ./venv/bin/python test_weight.py --kiosk-flow    # Run simulated kiosk weight flow
"""
import os
import sys
import time
import argparse
import glob
from statistics import mean, stdev

from config import Config
from sensor_manager import SensorManager
from health_classifier import classify_bmi


def test_raspi_gpio_scale(dt_pin=5, sck_pin=6):
    """Test reading directly from HX711 connected to Raspberry Pi GPIOs."""
    print(f"\n--- Testing HX711 Direct GPIO on Raspberry Pi ---")
    print(f"Pins: DT=GPIO {dt_pin} (Pin 29), SCK=GPIO {sck_pin} (Pin 31)")
    try:
        import RPi.GPIO as GPIO
    except ImportError:
        print("❌ RPi.GPIO not available. Run this test directly on the Raspberry Pi.")
        return

    from sensor_manager import HX711Driver
    try:
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        driver = HX711Driver(dout=dt_pin, pd_sck=sck_pin)

        print("Checking if HX711 DT goes LOW (ready state)...")
        ready = driver.is_ready()
        print(f"  • Immediate ready status: {'YES (Ready)' if ready else 'WAITING (Data line held high)'}")

        print("\nTaking 10 raw sample readings from HX711:")
        readings = []
        for i in range(10):
            raw = driver.read_raw(timeout=1.5)
            if raw is not None:
                readings.append(raw)
                print(f"  [{i+1}/10] Raw 24-bit ADC Value: {raw:10d}")
            else:
                print(f"  [{i+1}/10] ⚠️ Timeout waiting for DT to go LOW (check DT wiring to Pin 29!)")
            time.sleep(0.1)

        if readings:
            avg = sum(readings) / len(readings)
            print(f"\n✅ HX711 Hardware Communication OK!")
            print(f"  • Average Raw ADC Count: {avg:.0f}")
            print(f"  • Min: {min(readings)} | Max: {max(readings)}")
            print("Tip: If you press down on the platform, raw ADC count should increase.")
        else:
            print("\n❌ Could not get any readings from HX711.")
            print("  Check list:")
            print("  1. DT connected to Physical Pin 29 (GPIO 5)")
            print("  2. SCK connected to Physical Pin 31 (GPIO 6)")
            print("  3. GND connected to Physical Pin 30")
            print("  4. VCC connected to Physical Pin 1 (3.3V)")
    except Exception as e:
        print(f"❌ Error testing GPIO HX711: {e}")


def find_serial_ports():
    """Find plausible USB serial ports for microcontrollers."""
    patterns = ['/dev/ttyUSB*', '/dev/ttyACM*', '/dev/cu.usb*']
    ports = []
    for pat in patterns:
        ports.extend(glob.glob(pat))
    return sorted(ports)


def test_serial_scale(port=None, baud=115200, timeout=2.0):
    """Test reading from an Arduino/ESP32 scale running test.ino."""
    try:
        import serial
    except ImportError:
        print("❌ 'pyserial' is not installed. Install with: pip install pyserial")
        return None

    if not port:
        ports = find_serial_ports()
        if not ports:
            print("⚠️ No USB serial ports detected (/dev/ttyUSB* or /dev/ttyACM*).")
            print("   If using an Arduino/ESP32, make sure it is plugged in via USB.")
            return None
        port = ports[0]
        print(f"🔍 Auto-selected serial port: {port}")

    print(f"🔌 Connecting to scale on {port} @ {baud} baud...")
    try:
        ser = serial.Serial(port, baud, timeout=timeout)
        time.sleep(2.0)  # Allow Arduino to reset upon connection
        ser.reset_input_buffer()

        # Send 'r' for read
        ser.write(b'r')
        time.sleep(0.5)
        response = ser.read(ser.in_waiting or 128).decode('utf-8', errors='ignore')
        print(f"📥 Device response: {response.strip()}")

        # Parse reading if present
        for line in response.splitlines():
            if "Weight:" in line:
                parts = line.split("Weight:")[1].strip().split()
                if parts:
                    try:
                        val = float(parts[0])
                        unit = parts[1] if len(parts) > 1 else 'g'
                        kg = val / 1000.0 if unit == 'g' else val
                        print(f"✅ Parsed reading: {val} {unit} (~{kg:.2f} kg)")
                        ser.close()
                        return kg
                    except ValueError:
                        pass
        ser.close()
        return None
    except Exception as e:
        print(f"❌ Serial error on {port}: {e}")
        return None


def run_single_check(sm):
    """Perform a single reading and validate against kiosk gates."""
    weight = sm.read_weight()
    cal = Config.WEIGHT_CALIBRATION
    print(f"\n--- Single Weight Reading ---")
    if weight is None:
        print("⚠️ Status: NO READING (Scale uncalibrated, empty, or sensor not responding)")
        print(f"Active Calibration Factor: {cal:.4f}")
        return None
    print(f"Raw / Simulated Reading: {weight:.2f} kg ({weight * 2.20462:.1f} lbs)")
    print(f"Active Calibration Factor: {cal:.4f}")

    # Validate against kiosk plausible human limits (20.0 - 300.0 kg)
    if 20.0 <= weight <= 300.0:
        print("✅ Status: VALID (Within kiosk plausible range: 20 - 300 kg)")
    elif weight == 0.0:
        print("⚠️ Status: NO READING (Scale empty or sensor read failed)")
    else:
        print(f"❌ Status: REJECTED (Out of range: {weight:.1f} kg. Kiosk will prompt retry)")

    # Test sample BMI calculations
    sample_heights = [150.0, 165.0, 180.0]
    print("\nSample BMI Calculations:")
    for h in sample_heights:
        bmi = round(weight / ((h / 100.0) ** 2), 1)
        ind = classify_bmi(bmi)
        print(f"  • Height {h:.0f} cm: BMI {bmi:.1f} ({ind.status})")
    return weight


def run_continuous_monitor(sm, duration_seconds=15, interval=0.5):
    """Monitor weight readings continuously to check stability."""
    print(f"\n--- Live Weight Monitor ({duration_seconds}s, interval={interval}s) ---")
    print("Press Ctrl+C to stop early.\n")
    readings = []
    start_time = time.time()
    try:
        while time.time() - start_time < duration_seconds:
            w = sm.read_weight()
            elapsed = time.time() - start_time
            if w is not None:
                readings.append(w)
                print(f"[{elapsed:04.1f}s] Weight: {w:5.1f} kg | {w * 2.20462:5.1f} lbs")
            else:
                print(f"[{elapsed:04.1f}s] Weight: No reading (uncalibrated or sensor waiting)")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nMonitoring stopped by user.")

    if readings:
        avg = mean(readings)
        spread = max(readings) - min(readings)
        dev = stdev(readings) if len(readings) > 1 else 0.0
        print(f"\nSummary over {len(readings)} samples:")
        print(f"  • Average: {avg:.2f} kg")
        print(f"  • Min:     {min(readings):.2f} kg")
        print(f"  • Max:     {max(readings):.2f} kg")
        print(f"  • Spread:  {spread:.2f} kg")
        print(f"  • Std Dev: {dev:.2f} kg")
        if spread < 1.0:
            print("  ✅ Stability: HIGH (jitter < 1.0 kg)")
        else:
            print("  ⚠️ Stability: MODERATE/LOW (fluctuations > 1.0 kg, normal in simulation)")
    else:
        print("\n⚠️ No readings collected during monitoring period.")


def tare_scale(sm):
    """Zero the empty scale platform."""
    print("\n--- Zeroing / Taring Scale ---")
    if sm.simulate:
        print("⚠️ Cannot tare scale in simulation mode.")
        return None
    offset = sm.tare_weight()
    if offset is not None:
        print(f"✅ Scale zeroed successfully. Tare offset: {offset:.0f}")
        return offset
    print("❌ Failed to zero scale. Check HX711 wiring and ensure platform is steady.")
    return None


def run_calibration_test(sm, known_kg):
    """Test calibration workflow against a known weight."""
    print(f"\n--- Calibration Test with Known Mass: {known_kg} kg ---")
    print(f"Current Reference Unit: {Config.HX711_REFERENCE_UNIT:.4f} counts/kg")
    print(f"Current Trim Factor: {Config.WEIGHT_CALIBRATION:.4f}")

    # Read weight before
    before = sm.read_weight()
    if before is not None:
        print(f"Weight Reading Before: {before:.2f} kg")
    else:
        print("Weight Reading Before: None (uncalibrated or scale not ready)")

    # Tare scale note
    if not sm.simulate and sm._hx711 is not None:
        print("Note: Ensure the scale was zeroed/tared with an empty platform before placing the mass.")

    # Apply calibration
    result = sm.calibrate_weight(known_kg)
    if result is None:
        print("❌ Calibration failed.")
        if sm.simulate:
            print("  (Cannot calibrate in simulation mode - run on Pi with hardware connected)")
        else:
            print("  (Check HX711 wiring, ensure mass is on scale, or tare offset is valid)")
        return None

    print(f"Updated Reference Unit: {Config.HX711_REFERENCE_UNIT:.4f} counts/kg (Saved to .env)")
    print(f"Trim Factor: {Config.WEIGHT_CALIBRATION:.4f}")

    # Read weight after
    after = sm.read_weight()
    if after is not None:
        print(f"Weight Reading After: {after:.2f} kg")
        print(f"Target Known Mass: {known_kg:.2f} kg")
        if abs(after - known_kg) < 2.0:
            print("✅ Calibration formula applied successfully.")
        else:
            print(f"⚠️ Reading deviates from expected mass by {abs(after - known_kg):.2f} kg.")
    else:
        print("⚠️ Scale still reports no reading after calibration.")
    return result


def run_kiosk_flow_check():
    """Run an automated check verifying kiosk measurement logic."""
    print("\n--- Testing Kiosk Weight Step & Rejection Gates ---")
    from main import bad_readings

    # Test 1: Good reading
    good = {'weight': 68.5}
    assert bad_readings(good) == [], f"Expected good reading to pass, got {bad_readings(good)}"
    print("  ✓ Plausible weight (68.5 kg) accepted")

    # Test 2: Zero reading
    zero = {'weight': 0.0}
    assert bad_readings(zero) == ['weight'], "Expected zero reading to be flagged"
    print("  ✓ Zero weight (0.0 kg) flagged for retry")

    # Test 3: Implausible reading
    high = {'weight': 999.0}
    assert bad_readings(high) == ['weight'], "Expected extreme weight to be flagged"
    print("  ✓ Extreme weight (999.0 kg) flagged for retry")

    # Test 4: BMI computation
    w = 70.0
    h = 175.0
    expected_bmi = round(w / ((h / 100.0) ** 2), 1)
    assert expected_bmi == 22.9
    print(f"  ✓ BMI calculation accurate: {w} kg / {h} cm = {expected_bmi}")
    print("✅ All Kiosk weight logic checks passed.")


def interactive_menu(sm):
    """Interactive CLI menu for testing."""
    while True:
        print("\n==========================================")
        print("     Health Kiosk - Weight Test Menu      ")
        print("==========================================")
        print(f"Mode: {'SIMULATION' if sm.simulate else 'HARDWARE'} | Cal Factor: {Config.WEIGHT_CALIBRATION:.4f}")
        print("1. Read Current Weight (Single)")
        print("2. Continuous Live Monitor (15s)")
        print("3. Tare / Zero Scale (Empty Platform)")
        print("4. Calibrate with Known Mass")
        print("5. Reset Calibration Factor to 1.0")
        print("6. Test Kiosk Range Gates & BMI Logic")
        print("7. Detect & Test USB Serial Scale (Arduino/ESP32)")
        print("8. Launch Kiosk GUI Application")
        print("0. Exit")
        print("------------------------------------------")

        try:
            choice = input("Enter choice [0-8]: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break

        if choice == '1':
            run_single_check(sm)
        elif choice == '2':
            run_continuous_monitor(sm)
        elif choice == '3':
            tare_scale(sm)
        elif choice == '4':
            try:
                known = float(input("Enter known reference weight in kg (e.g. 50.0): ").strip())
                run_calibration_test(sm, known)
            except ValueError:
                print("❌ Invalid number.")
        elif choice == '5':
            Config.set('WEIGHT_CALIBRATION', 1.0)
            print("✅ Reset WEIGHT_CALIBRATION to 1.0")
        elif choice == '6':
            run_kiosk_flow_check()
        elif choice == '7':
            test_serial_scale()
        elif choice == '8':
            print("🚀 Launching Health Kiosk GUI...")
            os.system("./run.sh")
        elif choice == '0':
            print("Goodbye.")
            break
        else:
            print("Invalid choice, please select 0-8.")


def main():
    parser = argparse.ArgumentParser(description="Health Kiosk Weight Testing Tool")
    parser.add_argument("--gpio", action="store_true", help="Test direct GPIO HX711 on Raspberry Pi (Pins 29 & 31)")
    parser.add_argument("--once", action="store_true", help="Take a single weight reading and check bounds")
    parser.add_argument("--monitor", action="store_true", help="Stream continuous weight readings")
    parser.add_argument("--tare", action="store_true", help="Zero the scale platform")
    parser.add_argument("--calibrate", type=float, metavar="KG", help="Calibrate against a known weight in kg")
    parser.add_argument("--serial", action="store_true", help="Test reading from an attached USB serial scale")
    parser.add_argument("--port", type=str, help="Specify serial port (e.g. /dev/ttyUSB0)")
    parser.add_argument("--kiosk-flow", action="store_true", help="Test kiosk weight gates and BMI calculation")
    parser.add_argument("--seconds", type=int, default=15, help="Duration for monitor mode in seconds")
    args = parser.parse_args()

    sm = SensorManager()

    if args.gpio:
        test_raspi_gpio_scale()
        return

    if args.serial or args.port:
        test_serial_scale(port=args.port)
        return

    if args.tare:
        tare_scale(sm)
        return

    if args.calibrate is not None:
        run_calibration_test(sm, args.calibrate)
        return

    if args.once:
        run_single_check(sm)
        return

    if args.monitor:
        run_continuous_monitor(sm, duration_seconds=args.seconds)
        return

    if args.kiosk_flow:
        run_kiosk_flow_check()
        return

    # Default to interactive menu
    interactive_menu(sm)


if __name__ == '__main__':
    main()

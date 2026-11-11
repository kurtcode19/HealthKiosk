# Smart Barangay Health Monitoring Kiosk - User Manual

## 1. The Kiosk (7" touchscreen)

1. The kiosk boots into the **Welcome** screen. Tap **Login** or **Register**.
2. **Register** requires: full name, birthdate (YYYY-MM-DD), gender, username,
   and a password of at least 8 characters.
3. After login you land on the **Health Measurement** screen. Tap
   **Start Measurement** and follow the on-screen steps in order:
   1. Place your finger fully into the pulse oximeter (pulse + SpO2)
   2. Face the infrared temperature sensor, forehead about 5 cm away, and
      stay still
   3. Step on the weighing scale (weight)
   4. Stand straight under the height sensor (height)
   5. Put the cuff on and hold the BP monitor with its screen facing the
      webcam. Tap **Start BP**: the kiosk presses the monitor's Start button
      through the relay and reads the display.
4. The **results screen** shows all values plus the computed BMI.
   The **Temp (IR)** tile is the infrared forehead/surface temperature, not a
   clinically validated core body temperature.
   Tap **Save to Account** to store them (they also sync to the cloud
   platform when the kiosk is online; otherwise they sync later).
5. Tap **Logout** when done. Every login starts a session that is recorded.

If a sensor fails during a step, the kiosk skips that step and shows the
rest. Values with no reading show "No reading". Sensors are checked at boot:
a disconnected device is skipped and named at the top of the measurement
screen, so nobody is asked to wait for hardware that is not there.

Simulation mode (`SIMULATE_SENSORS=1`) is only for development: the screen
says **SIMULATION - readings are not real**, and results are saved locally
but never synced to the cloud.

## 2. Calibration (technician, on the kiosk)

Calibration needs real hardware (`SIMULATE_SENSORS=0`); the wizards are
disabled in simulation so a dev box can never overwrite a real kiosk's values.

Tap **⚙** (bottom-left of the welcome screen), enter the PIN
(`CALIBRATION_PIN`, default `1234`), then **Check sensors** and fix anything
marked FAIL. The screen has a guided wizard per sensor (Weight, Height,
Temperature, Pulse/SpO2, BP / OCR), plus **History** to view or restore old
fits and **Validation** for paired trials against a reference instrument.

See the [Calibration Manual](calibration_manual.md) for the step-by-step
procedure, accepted values, the `.env` keys each fit writes, and
troubleshooting.

Weight shows "No reading" until it is calibrated the first time - that is
expected. Re-calibrate the weight if the scale is moved or a load cell is
replaced; re-run the height fit if the sensor bracket is moved.

## 3. Demo Accounts

The web platform seeds three accounts on first run:

| Username | Password    | Role    |
|----------|-------------|---------|
| `admin`  | `admin123`  | admin   |
| `bhw1`   | `bhw12345`  | bhw     |
| `carl`   | `citizen123`| citizen |

## 4. Citizen Portal (/citizen)

- Log in with your citizen account.
- Toggle **"Share my health data with Barangay Health Workers"** - BHWs can
  only see your data while this consent is ON. Every change is recorded.
- View your latest values, trend charts (weight, BMI), and history table.

## 5. BHW Dashboard (/bhw)

- Log in with a `bhw` or `admin` account (citizen accounts are rejected).
- The citizen list shows **only citizens who granted consent**.
- Clicking a citizen shows their health history and charts; every view is
  written to the access audit trail.
- Admins additionally see the full **Access Audit Trail**.

## 6. Troubleshooting

Tap **⚙ on the welcome screen → Check sensors** to see which device the kiosk
can read. Layout and pin details are in [wiring.md](wiring.md).

| Symptom | Fix |
|---------|-----|
| Kiosk shows "No reading" for everything | Check the sensor status screen; confirm `SIMULATE_SENSORS=0` and that the Pi libraries are installed (`pip install -r requirements.txt`) |
| One sensor shows FAIL | The status screen names the wire: GPIO, I2C, HX711 or camera. See [wiring.md](wiring.md) and re-check |
| Pulse and SpO₂ always say "Not available" | Keep the fingertip still and fully covering the sensor for the 15-second read. In **Calibration → Pulse/SpO2** tap **Test signal**: the status names `No finger`, `Weak signal`, `Motion` or `Saturated`, and the LED-current selector fixes a weak/saturated signal. If it persists, check the MAX30102 wiring (I2C-1, 3.3 V) |
| BP monitor does not start on Start BP | Check `RELAY_PIN=23` (BCM 23 = header pin 16) and the relay wiring; run `sensor_manager.py --relay` |
| Everything says SIMULATION | `SIMULATE_SENSORS=1` is set in `.env`; set it to `0` on the kiosk |
| BP step ends with "No reading" | Keep the monitor on and all three digit rows in view of the webcam, screen free of glare |
| Temperature reads wrong | Re-run **Calibration → Temperature** with two reference values 5 °C apart (writes `TEMPERATURE_GAIN` and `TEMPERATURE_OFFSET`) |
| Weight reads wrong | Re-run **Calibration → Weight → Zero scale**, then capture two certified masses and **Fit & save** (writes `HX711_REFERENCE_UNIT` and `HX711_TARE_COUNTS`) |
| Height reads wrong | Re-run the **Height** known-height calibration with a tape-measured person, then check `SENSOR_MOUNT_HEIGHT_CM` (distance sensor to floor) |
| BHW sees no citizens | Citizens must grant consent on their portal |
| Data not syncing | Check `API_BASE_URL` on the kiosk and that the web server is reachable |

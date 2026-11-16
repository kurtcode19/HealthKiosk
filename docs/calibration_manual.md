# Calibration Manual - Smart Barangay Health Monitoring Kiosk

Technician procedure for calibrating the kiosk sensors on the physical unit.
For daily use, see the [User Manual](user_manual.md). For pins and wiring,
see [wiring.md](wiring.md).

> **Calibration needs real hardware.** Set `SIMULATE_SENSORS=0`. In simulation
> the wizards are disabled so a development box can never overwrite a real
> kiosk's calibration.

## 1. Before you start

Have these reference instruments ready:

| Sensor | Reference you need |
|---|---|
| Weight | Two certified masses, at least 5 kg apart (e.g. 20 kg and 60 kg) |
| Height | Tape measure and a rigid, flat target (e.g. a board) |
| Temperature | Reference thermometer covering 20-45 °C |
| Pulse / SpO2 | Reference pulse oximeter |
| BP / OCR | The BP monitor and its cuff |

Safety: unplug the Pi before changing any wiring. The relay only presses the
BP monitor's low-voltage Start button - never switch mains with it. The
HX711, MLX90614 and MAX30102 are 3.3 V boards; 5 V can destroy them.

1. Confirm `SIMULATE_SENSORS=0` in `.env`.
2. Open **Calibration -> Check sensors** and fix anything marked **FAIL**
   before calibrating. A sensor that cannot read cannot be calibrated.

## 2. Opening the calibration screen

Tap **⚙** (bottom-left of the welcome screen) and enter the PIN
(`CALIBRATION_PIN`, default `1234`). This is a soft gate for a kiosk in a
public place, not strong security.

The screen has one guided wizard per sensor, plus:

- **History** - previous fits, newest first, with **Restore**.
- **Validation** - paired trials against a reference instrument.
- **Check sensors** - probe every device and name the fault.
- **Done** - return to the welcome screen.

Every fit is written to `.env` immediately (so it survives a reboot) and an
audit row is saved in `kiosk_data.db` (`calibration_history`).

## 3. What each wizard writes

| Wizard | `.env` keys | Meaning |
|---|---|---|
| Weight | `HX711_REFERENCE_UNIT`, `HX711_TARE_COUNTS`, `WEIGHT_CALIBRATION` | counts per kg, zero offset, fine trim reset to 1.0 |
| Height | `HEIGHT_OFFSET` | person-height trim: `height = SENSOR_MOUNT_HEIGHT_CM - distance + HEIGHT_OFFSET` |
| Temperature | `TEMPERATURE_GAIN`, `TEMPERATURE_OFFSET` | `true = gain x raw + offset` |
| Pulse | `MAX30102_LED_CURRENT` | LED drive in 0.2 mA steps |
| SpO2 | `SPO2_CAL_A`, `SPO2_CAL_B`, `SPO2_CAL_C` | `SpO2 = A x R^2 + B x R + C` |

The SpO2 curve and the IR temperature are **not** clinically validated:
SpO2 is a spot-check curve, and temperature is surface temperature, not core
body temperature.

## 4. Weight

1. Empty the scale and tap **Zero scale**. Wait for the confirmation.
2. Put the first certified mass on the platform. Type its value in kg and tap
   **Capture point**. Keep the mass still.
3. Repeat with the second mass. Use masses at least 5 kg apart.
4. Tap **Fit & save**.

Accepted values and gates:

- Known mass 1-300 kg.
- At least two points, spread at least 5 kg.
- One capture needs two stable reads; they must agree within
  `max(1000 counts, 0.05%)`, otherwise the mass moved and the capture fails.
- The fit is refused if the worst point is off by more than 0.15 kg or the
  slope is outside 50-1,000,000 counts/kg.

Weight shows **No reading** until it has been calibrated once - that is
expected. If a capture fails, keep the mass still and retry.

## 5. Height

1. Check `SENSOR_MOUNT_HEIGHT_CM` in `.env` is the real sensor-face-to-floor
   distance (default 225 cm). The wizard does not correct this.
2. Stand a person of known height under the sensor, upright and still.
3. Type their true height and tap **Capture & save**.

A capture only succeeds when the HC-SR04 gives agreeing reads:

- Nine pings per read, at least seven valid (10-400 cm), spread at most
  1.0 cm; three height reads, spread at most 1.0 cm.
- Otherwise the status says **Calibration failed - stand still under the
  sensor and retry**, and nothing is saved.

The wizard writes `HEIGHT_OFFSET`, the trim added to
`height = SENSOR_MOUNT_HEIGHT_CM - distance + HEIGHT_OFFSET`. It corrects a
constant offset only. The two-point distance fit
(`HEIGHT_DISTANCE_SCALE` / `HEIGHT_DISTANCE_OFFSET`, gain + offset) is still
in the code but no longer in the wizard; use it from a script if the sensor
reads tall/short proportionally.

Known blocker: on some builds **Check sensors -> Height** reports
**No echo - check TRIG GPIO14, ECHO GPIO15 and the 1k/2k divider**. Fix the
echo path before attempting the height calibration; no software calibration
can create an echo that is not there.

## 6. Temperature

The Temperature calibration wizard supports two modes: **1-Point** (recommended for field calibration with a single certified clinical thermometer) and **2-Point** (gain + offset fit).

### 1-Point Mode (Field Offset)
1. Select **1-Point** on the mode selector.
2. Aim the sensor at a stable reference (e.g., forehead or water bath at 36.5–37.0 °C).
3. Enter the reference thermometer value in **Reference temperature (°C)** and tap **Capture temperature**.
4. The kiosk monitors readings until stable (spread ≤ 0.2 °C). Once locked, tap **Fit & save**.
5. The calculated offset is stored in `TEMPERATURE_OFFSET` (gain defaults or remains at 1.0).

### 2-Point Mode (Gain + Offset Fit)
1. Select **2-Point** on the mode selector.
2. Aim at the first stable reference within 20-45 °C, enter the reference reading, and tap **Capture temperature**.
3. Repeat at a second reference at least 5 °C away (e.g. ambient ~25 °C and warm ~38 °C).
4. Tap **Fit & save**.

- A capture monitors raw object-temperature samples and locks when samples agree within 0.2 °C; **Sensor did not settle** means the aim or distance moved.
- The 2-point fit needs at least two points 5 °C apart, all values 20-45 °C, gain 0.5-2.0, and a worst error of at most 0.15 °C.

## 7. Pulse / SpO2

### Signal check

1. Put a fingertip fully into the clip, covering the sensor window.
2. Tap **Test signal** (15 s) and keep the finger still.

The status shows pulse, SpO2 and the raw ratio `R`, or the reason it failed:

| Status | Meaning | Fix |
|---|---|---|
| `No finger` | Sensor is uncovered or the finger is not over the LED | Push the fingertip fully in |
| `Weak signal` | Finger present, but the pulse is too small or messy to trust | Warmer hand, lighter pressure, full cover; raise LED current |
| `Motion - hold still` | Beat intervals are irregular or the rate is outside 30-250 bpm | Keep still and retry |
| `Saturated - lower LED current` | ADC is clipping (LED too bright) | Lower the LED current |
| `Not connected` | MAX30102 is not answering | Check I2C-1, 3.3 V and address 0x57 |

### LED current

The selector offers 4.8 / 7.2 / 12.6 / 25.4 mA. Raise it for **Weak signal**,
lower it for **Saturated**. The choice is saved to `.env` immediately.

### SpO2 spot-check curve

1. Take a reference oximeter reading at a stable saturation.
2. Enter it, tap **Capture paired point** (15 s), and keep the finger still.
3. Repeat at three or more different saturation levels.
4. Tap **Fit SpO2 curve**.

Gates: at least three points, `R` between 0.2 and 2.5, reference 70-100%, and
the worst point within 3.5 percentage points. A flat or inverted curve is
rejected.

This is a spot-check calibration, **not** FDA A_arms validation. Do not claim
A_arms accuracy from these points.

## 8. BP / OCR check

No fit is saved for this sensor.

1. Point the camera at the BP monitor.
2. Tap **Adjust** until all three rows (SYS, DIA, PUL) are inside the frame.
3. Tap **Read**. The panel shows frame size, sharpness, brightness, contrast
   and one line per row: value, OCR confidence and why it was accepted
   (`ok`) or rejected (`no row`, `low confidence`, `value rejected`).
4. Tap **Repeat x5** to check repeatability on the same scene.

What to fix first:

- `sharp < 80` - steady the camera and clean the lens.
- `light < 60` - add light; `light > 200` - remove glare.
- `no row` - reframe so all three digit rows are inside.
- `low confidence` - brighter, sharper, larger digits, less glare.

`Rows 3/3` and `Verdict: ready` mean the read is usable.

## 9. History and restore

**Calibration -> History** lists the last 50 fits, newest first, with the
timestamp, sensor, kind and point count. **Restore** puts a previous fit back
into `.env`; use it after a bad recalibration. Restoring records a new
`*_restore` row so the change is auditable.

Restore is disabled in simulation.

## 10. Validation

Use this to prove what the kiosk actually does. Take a reference reading,
then let the kiosk read the same thing.

1. Open **Calibration -> Validation**.
2. Choose the metric (Weight, Height, Temperature, Pulse, SpO2).
3. Type the reference instrument's reading and tap **Add trial**.
4. Repeat across the range you care about.

The screen shows n, bias, SD, MAE, RMSE, worst error and the pass rate
against `thresholds.md`:

| Metric | Target |
|---|---|
| Weight | +/- 0.2 kg |
| Height | +/- 0.2 cm |
| Temperature | +/- 0.2 °C |
| Pulse rate | +/- 3 bpm |
| SpO2 | <= 3.5 percentage points |

**Export CSV** writes `validation_YYYYMMDD_HHMMSS.csv` to the project folder.
**Clear** deletes the stored trials for the selected metric. Never fill
trials with estimates.

## 11. Troubleshooting

| Symptom | Check |
|---|---|
| Wizard says **Not connected** | Run **Check sensors**; confirm the Pi libraries are installed and the device answers |
| **Check sensors -> Height: No echo** | TRIG GPIO14, ECHO GPIO15 and the 1k/2k divider; see [wiring.md](wiring.md) |
| Height capture fails with **No agreeing echo** | Rigid flat target, perpendicular, clear path; retry |
| Height save rejected as **less than 5 cm apart** | The entered true distances are too close, or the points did not actually move; use 60 cm and 120 cm |
| Weight shows **No reading** | The scale has never been calibrated, or it was not zeroed; run **Zero scale** then the fit |
| Weight fit rejected | Masses less than 5 kg apart, a mass moved, or the worst point is over 0.15 kg |
| Temperature says **did not settle** | Hold the aim steady at the reference; retry |
| Pulse says **Weak signal** | Full fingertip cover, warm hand, still; raise LED current |
| Pulse says **Saturated** | Lower LED current |
| SpO2 curve rejected | Fewer than three points, points too close in saturation, or worst error over 3.5 points |
| Everything says SIMULATION | `SIMULATE_SENSORS=1`; set it to `0` on the kiosk |

## 12. When to recalibrate

- Weight: after moving the scale, replacing a load cell, or a large
  temperature change.
- Height: after moving the sensor bracket, or if `SENSOR_MOUNT_HEIGHT_CM`
  changed.
- Temperature: after replacing the MLX90614 or changing its aim.
- SpO2: after replacing the MAX30102, or when the reference comparison
  drifts.
- Re-run **Validation** after any recalibration.

## 13. Calibration record

Keep a copy with the kiosk.

| Date / time | Sensor | Reference used | Values captured | Residual | Technician | Notes |
|---|---|---|---|---|---|---|
|  |  |  |  |  |  |  |
|  |  |  |  |  |  |  |
|  |  |  |  |  |  |  |

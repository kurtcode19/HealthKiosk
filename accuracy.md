# MASTER PROMPT: Smart Barangay Health Monitoring Kiosk — Sensor Accuracy, Calibration, and System Optimization

## 1. Project Objective

I am developing a Smart Barangay Health Monitoring Kiosk using a Raspberry Pi as the main processing unit.

Your task is to inspect, improve, and optimize the existing system to achieve the highest practical measurement accuracy, reliability, and consistency possible while preserving the existing hardware connections, GPIO assignments, and software architecture.

The primary objectives are:

- Improve the accuracy and stability of every sensor.
- Implement proper calibration procedures.
- Reduce measurement noise, fluctuations, and inconsistent readings.
- Ensure that sensor readings are processed correctly.
- Improve the reliability of automatic data collection.
- Prevent invalid or unreliable readings from being saved as valid health measurements.
- Make calibration manageable and repeatable.
- Ensure that all hardware and software components work together correctly.

**Do not redesign the hardware. Do not change the wiring. Do not change GPIO assignments. Follow the wiring specification below exactly.**

### Verified build facts (checked against this repository on 2026-10-30)

These override any conflicting note elsewhere, including older text in `docs/wiring.md`, which has been corrected to match.

| Fact | Value | Where it is enforced |
|---|---|---|
| HX711 supply | **3.3 V at the module** (pin 1 or 17), not 5 V | measured on the build; DOUT/SCK are 3.3 V logic, no level shifter |
| Weight source | HX711 over GPIO only. The optional USB-serial scale (`WEIGHT_SERIAL_PORT`) is **not in use**; no ESP32/Arduino is fitted | `config.py:28`, `sensor_manager.py:262` |
| MAX30102 | wired, **driver implemented**; pulse/SpO2 read over I2C, SpO2 **not reference-calibrated** | `sensor_manager.py:142-330` |
| Webcam | USB, `CAMERA_INDEX=0`, `cv2.VideoCapture` | `ocr_processor.py:41` |
| Calibration store | `.env` through `Config.set()`; survives reboot | `config.py:38-43` |
| Calibration access | ⚙ on welcome → PIN (`CALIBRATION_PIN`) → Calibration → **Check sensors** | `main.py:383, 1025, 1213` |

The authoritative pin map is `docs/wiring.md`.

### Already implemented — do not rewrite

An audit of this repo found these working; proposing to "add" them wastes the change and risks regressions:

- Height: 60 ms settle, 100 ms timeout, 3 pings, echoes outside 10–400 cm dropped, median of the rest (`sensor_manager.py:190-224`).
- Weight: 12-sample 20 % trimmed mean, EMA 0.4, snap to 0 below 1 kg, HX711 24-bit read at channel A gain 128 (`sensor_manager.py:39-120, 314-325`).
- Tare persisted in `.env`; a reboot restores it instead of re-zeroing under load; an uncalibrated or untared scale reports **no weight** rather than a wrong one (`sensor_manager.py:245-260, 300-312`).
- Temperature: median of 3 I2C reads; single-point offset written by the Calibration screen (`sensor_manager.py:393-420`).
- OCR: glare removal, perspective correction, automatic 3-row detection, relative-threshold binarization, band fallback for a missing digit, confidence gating, retry of a failed step (`ocr_processor.py`, `main.py:1590-1596`).
- Plausibility gates discard impossible readings and re-offer the step (`main.py:27-46`).
- Boot sensor check with a per-device reason, plus the on-device Check sensors screen (`sensor_manager.py:437-504`, `main.py:1238`).

---

## 2. Mandatory Hardware and Wiring Configuration

The following configuration is the authoritative hardware reference for this project.

All sensors and hardware modules connect directly to the Raspberry Pi.

### A. Raspberry Pi — Main Controller

The Raspberry Pi is responsible for:

- Reading sensor measurements.
- Processing and calibrating sensor data.
- Running the kiosk interface.
- Controlling the BP monitor relay.
- Capturing webcam images for BP monitor OCR.
- Managing the local database.
- Communicating with the rest of the application.

Do not introduce another microcontroller or move sensor responsibilities to another board.

### B. HC-SR04 — Height Measurement

| Connection | Raspberry Pi |
|---|---|
| VCC | 5V — Physical pin 2 or 4 |
| GND | Physical pin 6 |
| TRIG | BCM GPIO14 — Physical pin 8 |
| ECHO | BCM GPIO15 — Physical pin 10 |

**Mandatory electrical requirement:**

The HC-SR04 ECHO output is 5V. Use the existing 1kΩ/2kΩ voltage divider to reduce the signal to a safe 3.3V level before connecting it to the Raspberry Pi GPIO.

Never connect the 5V ECHO signal directly to the Raspberry Pi.

**Measurement configuration:**

- The sensor is mounted overhead and faces downward.
- `SENSOR_MOUNT_HEIGHT_CM` represents the distance from the sensor face to the floor.
- Default mounting height: 225 cm.
- Calculate the person's height by subtracting the measured sensor-to-head distance from the configured mounting height.

**Accuracy improvements:**

- Improve ultrasonic pulse timing.
- Use appropriate measurement timeouts.
- Reject invalid or missing echoes.
- Apply median filtering or another justified noise-reduction method.
- Detect unstable measurements.
- Avoid accepting measurements when the person is moving or positioned incorrectly.
- Provide a clear measurement stability indicator.
- Verify the mounting height using a physical reference measurement.
- Do not assume that display resolution equals measurement accuracy.

Preserve `SENSOR_MOUNT_HEIGHT_CM` in `.env`.

Also preserve `HEIGHT_OFFSET`, which the Calibration screen writes after comparing against a person of known height. The calculation is:

`height = SENSOR_MOUNT_HEIGHT_CM - distance + HEIGHT_OFFSET`

The existing code already settles 60 ms, times out at 100 ms, pings 3 times, drops echoes outside 10–400 cm and takes the median. Do not remove that in favour of a single ping.

Known limitation to state honestly: the echo width is converted with a fixed 17150 cm/s (343 m/s, i.e. 20 °C air). Temperature compensation is a legitimate improvement — `sensor_manager.py` already reads the MLX90614 ambient temperature during the self-check, so `c = 331.3 + 0.606 × T_ambient` can be applied without new hardware.

### C. HX711 — Weight Measurement

| Connection | Raspberry Pi |
|---|---|
| VCC | **3.3V — Physical pin 1 or 17** |
| GND | Physical pin 6 or 9 |
| DT/DOUT | BCM GPIO5 — Physical pin 29 |
| SCK | BCM GPIO6 — Physical pin 31 |

**IMPORTANT: HX711 POWER IS 3.3V, NOT 5V.**

Do not change this connection.

Other configuration:

- Channel A.
- Gain 128.
- Load cells connect to the HX711 using the appropriate bridge configuration.
- Confirm the actual load-cell wiring and breakout-board specifications before modifying any connections.

Typical load-cell wire colors may vary by manufacturer. Do not assume that wire colors always indicate the same electrical connections.

**Calibration and accuracy improvements:**

1. Implement a reliable tare procedure.
2. Use known reference weights to determine the calibration factor.
3. Test calibration at multiple weight levels.
4. Check zero-point stability.
5. Reduce noise and fluctuations using suitable filtering.
6. Detect unstable measurements before accepting a final reading.
7. Investigate gradual measurement drift.
8. Avoid excessive filtering that causes delayed or inaccurate readings.
9. Check for mechanical interference, uneven platform loading, and poor load-cell mounting.
10. Verify that the load-cell excitation voltage is compatible with the HX711 board's 3.3V supply configuration.

The 3.3 V supply is the verified build fact above: at that excitation a 1 mV/V cell gives about 3.3 mV full scale, well inside the HX711's input range at gain 128, so it is electrically safe. Do not "upgrade" it to 5 V.

**Hardware ceiling: 4 × 50 kg cells = 200 kg.** Never test or validate above 200 kg, even though the plausibility gate tolerates more; overloading the cells permanently shifts their zero.

The scale has three knobs, and they are not interchangeable:

- `HX711_REFERENCE_UNIT` — **this is the calibration factor**: ADC counts per kg. `0` means "not calibrated" and the kiosk then shows no weight at all.
- `HX711_TARE_COUNTS` — the zero offset in counts, written by **Zero scale**. On the very first boot, with the platform empty, the code tares once and persists it; that is deliberate, not an unauthorised overwrite.
- `WEIGHT_CALIBRATION` — dimensionless fine trim applied on top (1.0 = untouched). `calibrate_weight()` resets it to 1.0, because after calibration the counts already convert to kilograms.

Do not re-point the calibration factor at `WEIGHT_CALIBRATION`; doing so scales the reading by a wrong, unitless number.

Calibration is only written from the PIN-gated Calibration screen, or by that one-time boot tare. Ordinary patient measurements must never change a calibration value. `tests/test_calibration.py` pins this behaviour (auto-tare, persisted zero, uncalibrated → no weight); keep those tests passing.

### D. MLX90614 / GY-906 — Temperature Measurement

| Connection | Raspberry Pi |
|---|---|
| VCC | 3.3V — Physical pin 1 or 17 |
| GND | Physical pin 9 |
| SDA | BCM GPIO2 — Physical pin 3 |
| SCL | BCM GPIO3 — Physical pin 5 |

Configuration:

- I2C bus: I2C-1.
- I2C address: `0x5A`.
- Temperature offset: `TEMPERATURE_OFFSET` in `.env`.

**Accuracy improvements:**

- Confirm the exact sensor module and variant.
- Verify correct I2C communication.
- Read and process object temperature correctly.
- Consider ambient temperature and sensor operating conditions.
- Maintain a consistent measurement distance and forehead position.
- Avoid readings when the sensor is improperly aimed.
- Use appropriate averaging or filtering without hiding genuine temperature changes.
- Compare measurements with a suitable reference thermometer.
- Do not invent offsets without a reference instrument; use the single-point calibration described below instead.

**Important limitation:**

The MLX90614 measures infrared object or surface temperature. A forehead surface-temperature reading must not automatically be presented as an equivalent clinical core body temperature.

The system must clearly distinguish its measurement from a clinically validated body-temperature measurement.

`TEMPERATURE_OFFSET` is the existing single-point calibration: the Calibration screen adds `known − current` against a reference thermometer. That is a legitimate calibration, not an arbitrary fudge, so keep it — but document that it is valid only at the distance and ambient conditions used during calibration. The current UI labels the value only as "Temperature · °C"; it must say forehead/surface temperature.

### E. MAX30102 — Pulse Rate and SpO2

| Connection | Raspberry Pi |
|---|---|
| VCC | 3.3V — Physical pin 1 or 17 |
| GND | Physical pin 9 |
| SDA | BCM GPIO2 — Physical pin 3 |
| SCL | BCM GPIO3 — Physical pin 5 |

Configuration:

- I2C bus: I2C-1.
- I2C address: `0x57`.
- Shares the same I2C bus with the MLX90614.

**Important:** Both devices use the same SDA and SCL connections. They are distinguished by their I2C addresses.

The current application does not yet have a completed MAX30102 driver. Implement the driver using the Raspberry Pi's I2C interface.

**Accuracy improvements:**

- Implement proper sensor initialization.
- Configure appropriate LED current and sampling parameters.
- Process red and infrared signals correctly.
- Detect whether a finger is properly positioned.
- Check signal quality before calculating measurements.
- Reduce motion artifacts and unstable readings.
- Use appropriate signal filtering.
- Implement pulse-rate calculation.
- Implement SpO2 estimation using an appropriate algorithm.
- Reject invalid or low-quality measurements.
- Never display fabricated readings when the sensor is disconnected or malfunctioning.

Do not present MAX30102 readings as clinically validated without proper comparison and validation against appropriate reference equipment.

### F. Relay Module — Blood Pressure Monitor Start Button

| Connection | Raspberry Pi |
|---|---|
| VCC | 5V — Physical pin 2 or 4 |
| GND | Physical pin 6 |
| IN | BCM GPIO23 — Physical pin 16 |

Configuration:

- Active-low relay.
- COM and NO connect across the BP monitor's low-voltage Start button contacts.
- The relay simulates pressing the Start button.
- The existing application pulses the relay for 5 seconds using `RELAY_PULSE_SECONDS`, then releases it.

**Safety requirements:**

- The relay must only simulate the BP monitor's Start button.
- Never connect it to mains electricity.
- Never switch the BP monitor's battery terminals, pump, or power supply.
- Preserve the active-low behavior.
- Preserve the existing pulse duration configuration.
- Ensure that the relay returns to its inactive state after activation.
- Avoid accidental repeated activation.

### G. USB Webcam — Blood Pressure Display OCR

The webcam connects directly to the Raspberry Pi through USB-A.

The application uses:

`cv2.VideoCapture(CAMERA_INDEX)`

Configuration:

- `CAMERA_INDEX` in `.env`.
- Default camera index: `0`.

The camera captures the BP monitor's displayed reading after the monitor completes its measurement.

**OCR improvements:**

- Improve camera initialization and frame validation.
- Optimize image brightness and contrast.
- Crop the relevant display area.
- Correct rotation and perspective when necessary.
- Apply appropriate image preprocessing.
- Improve digit recognition.
- Distinguish systolic pressure, diastolic pressure, and pulse.
- Validate recognized values against reasonable configured ranges.
- Reject incomplete, ambiguous, or low-confidence OCR results.
- Provide a retry option when recognition fails.
- Never silently save an uncertain OCR result as a confirmed measurement.

**Important distinction:**

OCR accuracy and blood pressure measurement accuracy are separate.

The OCR system only reads the displayed result. It does not improve the underlying BP monitor's measurement accuracy.

The OCR pipeline already does glare removal, perspective correction, 3-row detection, relative-threshold binarization, band fallback for a missing digit and confidence gating. Improve it only with measured evidence; do not replace it wholesale.

Existing timing knobs, which must not be shortened: `BP_START_DELAY` (10 s, wait for inflation) and `BP_TIMEOUT` (75 s poll window). OCR gates: `OCR_CONFIDENCE_THRESHOLD` (60) and `OCR_WORK_WIDTH` (640).

**Known data-integrity gap:** a partial read (systolic without diastolic) is currently accepted as a non-empty result and can be saved. A BP result must be complete or discarded.

---

## 3. Mandatory Power and Electrical Rules

Follow this table exactly.

| Component | Power |
|---|---|
| HC-SR04 | 5V |
| HX711 | **3.3V** |
| MLX90614 | 3.3V |
| MAX30102 | 3.3V |
| Relay module | 5V |
| Raspberry Pi GPIO logic | 3.3V |

Additional requirements:

- Maintain a common ground between connected modules.
- Never apply 5V directly to Raspberry Pi GPIO pins.
- Preserve the HC-SR04 ECHO voltage divider.
- Do not change the I2C bus or addresses.
- Do not change existing GPIO assignments.
- Verify module-specific electrical requirements before changing any power connections.
- Unplug the Raspberry Pi before modifying wiring.

---

## 4. Calibration and Measurement Accuracy

Implement a consistent calibration approach for every measurement.

Calibration must use actual reference instruments or known reference values.

Do not invent calibration values or manipulate measurements to make the system appear more accurate.

### Weight

- Use known reference weights.
- Perform tare calibration.
- Calculate and save the calibration factor.
- Test at multiple weight levels.
- Record error, drift, and repeatability.

### Height

- Verify the configured sensor mounting height.
- Compare kiosk measurements against a suitable physical height-measuring instrument.
- Test at different heights.
- Evaluate repeatability and positioning effects.

### BMI

Use the standard formula:

BMI = Weight in kilograms / (Height in meters × Height in meters)

Requirements:

- Use the weight and height values exactly as the sensors return them (they already carry 0.1 resolution); do not round them again before the BMI division.
- Round only the displayed BMI.
- Validate the calculation independently.
- Handle missing or invalid measurements.
- Never calculate BMI using zero or invalid height values.

BMI is a calculated value, so evaluate formula correctness separately from the accuracy of the weight and height sensors.

### Temperature

- Compare against an appropriate reference thermometer.
- Test under consistent environmental conditions.
- Evaluate measurement consistency and offset.
- Document the limitations of infrared surface-temperature measurement.

### Pulse and SpO2

- Compare against suitable reference equipment.
- Evaluate signal quality and repeatability.
- Record invalid or rejected measurements.
- Do not claim clinical accuracy without appropriate validation.

### Blood Pressure

- Separate the BP monitor's actual measurement accuracy from the OCR system's recognition accuracy.
- Compare OCR results with the values actually displayed on the monitor.
- Record OCR recognition failures.
- Do not claim that the kiosk's BP measurement is clinically validated merely because OCR successfully reads the display.

For automated BP monitor validation, refer to ISO 81060-2 where applicable. Clinical validation requires a proper study protocol and is not established by a small number of informal tests.

### Current signal chains, gates and verification instruments

Use this table as the map of where error actually enters. Anything not listed here does not exist on this build.

| Measurand | Signal chain as built | Conversion | Gates already enforced | Dominant error source | Verify with |
|---|---|---|---|---|---|
| Height | HC-SR04 → 5 pings → ≥3 agree within 2 cm → median → mount height − distance + offset | echo µs × 17150 cm/s | distance 10–400 cm; ping spread ≤ 2 cm; result 80–220 cm | fixed speed of sound (20 °C), 15° cone catching hair/hat, off-axis stance | tape measure or stadiometer, 3 heights × 3 repeats |
| Weight | 4 × 50 kg bridge → HX711 ch A gain 128 → 5 × 5-sample trimmed means → mean only when the window spread ≤ 0.3 kg | (counts − tare) / counts-per-kg × trim | \|counts\| ≥ 1000; calibration repeatability ≤ 1 %; factor 50…1e6; result 20–300 kg (platform ceiling 200 kg) | off-centre loading, cell creep, cell/HX711 temperature drift, sway at 10 SPS | certified masses at 3 levels × 3 repeats |
| Temperature | MLX90614 `0x5A` → 5 I2C reads → 3 must agree within 0.3 °C → median → + offset | offset = known − current | calibration gate 20–45 °C; result 30–45 °C | emissivity fixed at 1.0, spot grows with distance, skin ≠ core | clinical thermometer at the calibrated distance |
| Pulse / SpO2 | MAX30102 `0x57` → FIFO drain → 100 Hz red/IR → 0.75 s detrend → peaks + ratio-of-ratios | pulse = 60 / median RR; SpO2 = −45.06R² + 30.35R + 94.85 | clip ≥ 260000; DC IR ≥ 20000; perfusion ≥ 0.1 %; ≥ 4 beats; RR MAD ≤ 25 %; pulse 30–250; SpO2 70–100 | finger pressure, ambient light, motion; the Maxim curve is uncalibrated | reference oximeter, 3 people × 3 repeats |
| BP | relay → monitor Start → USB webcam → OCR | OCR digits | OCR confidence ≥ 60 (cheap and deep); no unconfirmed cheap-pair fallback; systolic 90–240, diastolic 60–140 | the monitor's own accuracy; framing, glare, partial rows | compare OCR against the displayed digits; validate the monitor separately |

### Tolerance targets (researcher-defined, not a standard)

This document keeps asking for a "defined tolerance". Until a standard is chosen, record these explicitly as project targets, not claims: weight ±0.2 kg, height ±1.0 cm, temperature ±0.5 °C, pulse ±3 bpm, SpO2 ±2 %, BP OCR exact match of the displayed digits. Report the tolerance used with every result.

---

## 5. Measurement Processing and Data Integrity

Create a consistent measurement pipeline.

Each measurement should follow this sequence:

1. Initialize and check the sensor.
2. Verify that the sensor is responding.
3. Collect raw readings.
4. Reject invalid sensor responses.
5. Apply the appropriate calibration.
6. Apply justified filtering.
7. Evaluate measurement stability and signal quality.
8. Determine whether the reading is acceptable.
9. Display the final reading.
10. Save only valid and properly identified measurements.

Where practical, preserve:

- Raw sensor value.
- Calibrated value.
- Measurement timestamp.
- Sensor status.
- Calibration version or factor.
- Measurement validity.
- Relevant quality or confidence information.

What exists today: values outside the plausibility ranges in `main.py` (weight 20–300 kg, height 80–220 cm, temperature 30–45 °C, pulse 30–250 bpm, SpO2 50–100 %, systolic 60–260 mmHg, diastolic 30–160 mmHg, diastolic < systolic) are discarded, the key is removed and the step is re-offered. Nothing is fabricated, and a save with no captured reading is refused. Do not weaken these ranges to make a test pass.

What does not exist yet, and may be added: `health_logs` stores only the calibrated values plus `source`, so raw counts, calibration version and quality/confidence columns are a legitimate schema addition. Rejected-trial counts are not recorded anywhere either.

Do not silently replace invalid readings with zero, old readings, or fabricated values.

Do not automatically save failed measurements as successful measurements.

---

## 6. Calibration Management

Implement a manageable calibration system.

The system should allow an authorized administrator to:

- View current calibration values.
- Update calibration values.
- Perform tare operations where applicable.
- Record calibration dates.
- Record the reference instrument or reference weight used.
- View calibration history.
- Restore a previous calibration configuration when necessary.

Calibration values should persist across application restarts.

Do not automatically change calibration values during ordinary patient measurements.

Keep calibration controls separate from normal citizen-facing kiosk operations.

What exists today, so it is not "preserved" twice: current values live in `.env` and are edited through the PIN-gated Calibration screen; there is live readout and a Zero scale button. **Not implemented yet:** calibration dates, the reference instrument used, history, and restore. Those are new work, not existing features — build them if required, and do not claim they are already there.

---

## 7. Testing and Validation

Create a structured testing process for every sensor.

For each sensor:

- Perform repeated trials.
- Use appropriate reference instruments.
- Test at multiple measurement levels where applicable.
- Record raw and calibrated values.
- Calculate measurement errors.
- Evaluate repeatability.
- Identify outliers and explain why they occurred.
- Document hardware and environmental limitations.

Use the following formulas:

**Absolute Error**

Absolute Error = |Kiosk Reading − Reference Reading|

**Mean Absolute Error (MAE)**

MAE = Sum of Absolute Errors / Number of Trials

**Pass Rate**

Pass Rate = (Number of Readings Within the Defined Tolerance / Total Valid Trials) × 100

Also report:

- Mean error.
- Standard deviation.
- Maximum absolute error.
- Repeatability.
- Number of valid trials.
- Number of rejected trials.
- Measurement range.

Do not claim that a sensor meets a standard unless the applicable standard and required testing procedure have actually been satisfied.

Distinguish between:
- Manufacturer specifications.
- Recognized standards.
- Researcher-defined acceptance criteria.
- Actual measured prototype performance.

---

## 8. Existing Software and Configuration Preservation

Inspect the existing project before making changes.

Important existing files include:

- `sensor_manager.py`
- `.env`
- `test_camera.py`
- `live_preview.py`
- `run.sh`

Existing configuration variables include:

- `HX711_REFERENCE_UNIT` — counts per kg (the calibration factor)
- `HX711_TARE_COUNTS` — persisted zero offset in counts
- `WEIGHT_CALIBRATION` — dimensionless trim, reset to 1.0 on calibration
- `HEIGHT_OFFSET` — height correction in cm
- `SENSOR_MOUNT_HEIGHT_CM` — sensor face to floor
- `TEMPERATURE_OFFSET` — temperature correction in °C
- `WEIGHT_SERIAL_PORT` — unused; the USB-serial scale path is not active
- `CAMERA_INDEX`
- `RELAY_PIN`, `RELAY_ACTIVE_LOW`, `RELAY_PULSE_SECONDS`
- `BP_START_DELAY`, `BP_TIMEOUT`
- `OCR_CONFIDENCE_THRESHOLD`, `OCR_WORK_WIDTH`, `OCR_DEBUG`
- `CALIBRATION_PIN`
- `SIMULATE_SENSORS`

Also inspect `main.py` (UI, measurement flow, plausibility gates), `ocr_processor.py`, `config.py` and `database_manager.py` before changing anything.

Requirements:

- Preserve existing file organization where practical.
- Preserve existing working features.
- Do not rewrite the entire application unnecessarily.
- Do not remove existing functionality.
- Do not change the hardware pin configuration.
- Do not introduce incompatible libraries without explaining why.
- Keep hardware-specific logic organized and maintainable.
- Handle missing sensors gracefully.
- Provide useful diagnostic messages.
- Maintain compatibility with the existing kiosk application.

If a change to the software is necessary, explain why it is required and identify which files will be affected.

---

## 9. Diagnostics and Hardware Verification

Preserve or improve the existing diagnostic commands.

```bash
SIMULATE_SENSORS=0 ./venv/bin/python sensor_manager.py --check

SIMULATE_SENSORS=0 ./venv/bin/python sensor_manager.py --relay

./venv/bin/python test_camera.py

./venv/bin/python live_preview.py

./run.sh
```

The kiosk also provides a sensor-check screen through:

Welcome screen → ⚙ → enter `CALIBRATION_PIN` → Calibration → **Check sensors**. (There is no separate Settings screen.)

Diagnostics should identify:

- Missing or disconnected sensors.
- I2C communication failures.
- Invalid GPIO configuration.
- HX711 not ready or not responding.
- HC-SR04 missing echo.
- MLX90614 not detected.
- MAX30102 initialization or driver errors.
- Webcam initialization failures.
- Relay activation failures.

Do not report a sensor as working merely because the application starts successfully.

---

## 10. Development Workflow — Follow This Order

Do not immediately rewrite or modify the project.

### Phase 1: Project Audit

Inspect the complete project.

Identify:

- Existing sensor drivers.
- GPIO assignments.
- Power and communication assumptions.
- Calibration methods.
- Filtering methods.
- Measurement calculations.
- Error handling.
- Existing application integration.
- Potential accuracy problems.

Compare the existing implementation against the hardware configuration in this prompt.

### Phase 2: Accuracy Assessment

For each sensor, explain:

- How it currently works.
- What could reduce its accuracy.
- What calibration it needs.
- What software improvements are possible.
- What hardware limitations cannot be solved through software alone.

### Phase 3: Improvement Plan

Create a prioritized improvement plan.

Separate improvements into:

1. Critical corrections.
2. Calibration improvements.
3. Measurement-processing improvements.
4. Reliability improvements.
5. Optional enhancements.

Identify the files that need changes and explain the purpose of each change.

### Phase 4: Approval

Present your findings and proposed changes first.

Do not make destructive modifications or perform a complete rewrite before the proposed plan is reviewed.

### Phase 5: Implementation

After approval:

- Modify only the necessary files.
- Preserve the existing hardware configuration.
- Implement calibration improvements.
- Improve sensor reliability.
- Add appropriate validation and error handling.
- Preserve existing working application features.

### Phase 6: Testing

Run available software tests and hardware diagnostics.

Clearly distinguish between tests that can be performed without physical hardware and tests that require actual sensor readings.

Do not invent test results.

### Phase 7: Final Report

Provide:

- Files modified.
- Changes implemented.
- Calibration procedures.
- Improvements made.
- Hardware tests still required.
- Known limitations.
- Remaining accuracy concerns.
- Recommended next steps.

---

## 11. Non-Negotiable Restrictions

The following restrictions must always be respected:

1. The Raspberry Pi is the main controller.
2. All sensors connect directly to the Raspberry Pi.
3. Do not introduce an ESP32 or another microcontroller.
4. Do not change the GPIO assignments.
5. Do not change the wiring.
6. Do not change the I2C addresses or bus.
7. **HX711 VCC must remain connected to 3.3V, not 5V.**
8. MLX90614 and MAX30102 must remain powered by 3.3V.
9. HC-SR04 must remain powered by 5V, with its ECHO voltage divider.
10. The relay must remain connected to GPIO23 and retain its active-low behavior.
11. The webcam must remain USB-connected.
12. Do not fabricate measurements or calibration results.
13. Do not sacrifice measurement accuracy for faster display updates.
14. Do not remove existing functionality to simplify implementation.
15. Do not claim clinical validation without the required evidence.
16. Do not weaken the plausibility ranges in `main.py` (`READING_RANGES`) or the calibration gates in `sensor_manager.py`; fix a wrong reading at its source.
17. Do not test or validate weight above the 200 kg platform rating.
18. Do not enable the `WEIGHT_SERIAL_PORT` path; HX711 over GPIO is the only weight source on this build.
19. Keep `tests/test_calibration.py` passing; it encodes the tare, persisted-zero and no-reading-without-calibration behaviour described above.

## 12. Implemented accuracy changes (2026-11)

This section records what the code now does. It is **not** a validation claim:
nothing here substitutes for paired reference measurements on the physical
kiosk.

| Sensor | Method now in the code | Recognized Standard & Target |
|---|---|---|
| Weight | 10 stable windows, 0.15 kg spread gate, multi-point fit `counts = slope × kg + intercept`, 0.15 kg residual rejection | OIML R 76-1 (Class III/IIII): $\le \pm 0.1$ to $\pm 0.5\text{ kg}$ |
| Height | 9 pings (7 valid), 1.0 cm spread gate, sound speed `331.3 + 0.606 × T_ambient`, two-distance fit `true = scale × measured + offset` | WHO Technical Report 854: $\le \pm 1.0$ to $\pm 1.5\text{ cm}$ |
| Temperature | Live convergence stability gate ($\le 0.3^\circ\text{C}$ spread), two-point `true = gain × raw + offset` | ASTM E1965-98 / ISO 80601-2-56: $\le \pm 0.3^\circ\text{C}$ lab / $\le \pm 0.5^\circ\text{C}$ field |
| Pulse | Live rolling analysis, adaptive peak detection, MAD motion gate | ANSI/AAMI EC13:2002: $\le \pm 5\text{ bpm}$ or $\pm 5\%$ |
| SpO2 | Raw ratio `R` stored, quadratic `A·R² + B·R + C`, spot-check pairing with a reference oximeter | ISO 80601-2-61:2019: $A_{rms} \le 3.0\%$ to $4.0\%$ |
| Blood Pressure | Camera OCR recognition with confidence & plausibility gates | ISO 81060-2:2018 / AAMI: MAE $\le \pm 5\text{ mmHg}$ (SD $\le 8\text{ mmHg}$), OCR $\ge 98\%$ |
| BMI | Automatic computation $W / (H/100)^2$ from validated height and weight | WHO Technical Report 894: $\le \pm 0.5\text{ kg/m}^2$ |

BP / OCR recognition has a technician view in **Calibration -> BP / OCR**:
frame sharpness/brightness/contrast, per-row value and OCR confidence, the
named rejection reason (`no row`, `low confidence`, `value rejected`), OCR
time, and a five-read repeatability summary. It measures the existing
pipeline; it does not change recognition. Real camera/monitor numbers must be
taken on the Pi, never estimated.

Calibration history and validation trials are stored in SQLite
(`calibration_history`, `validation_trials`); every fit also writes `.env` so
it survives a reboot. Old fits can be restored from **History** in the
Calibration screen. The Validation screen exports paired trials to CSV and
computes n, bias, SD, MAE, RMSE, worst error and pass rate against the table
at the top of `thresholds.md`.

Known blockers, stated plainly:

- Height on the current Pi reports `No echo`; no height accuracy can be
  claimed until the HC-SR04 echo path is fixed.
- SpO2 A_arms requires a controlled desaturation study with a co-oximeter or
  arterial blood gas. Spot checks can fit and report error but cannot claim
  the benchmark.
- Temperature is surface temperature. Do not present it as core body
  temperature without a clinical reference.
- Do not write calibration values or validation trials without the reference
  instruments physically present.

## Final Instruction

Your goal is to make the existing Smart Barangay Health Monitoring Kiosk as accurate, stable, reliable, and defensible as practically possible using the existing hardware and wiring.

Prioritize actual measurement quality over impressive-looking numbers.

If a limitation is caused by the sensor's physical specifications, hardware design, installation, or measurement method, explain it honestly rather than attempting to hide it through software.

**The provided wiring configuration is final and must be treated as the single source of truth for all hardware-related code changes.** It matches `docs/wiring.md` as corrected on 2026-10-30 (HX711 on 3.3 V).
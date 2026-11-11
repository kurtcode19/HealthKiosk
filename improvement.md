# MASTER ENGINEERING PROMPT: Maximum Measurement Accuracy and Calibration Optimization
## Smart Barangay Health Monitoring Kiosk

Act as a senior embedded systems engineer, instrumentation and measurement specialist, biomedical device software engineer, Python developer, and quality assurance engineer.

Your task is to thoroughly inspect, optimize, and improve my existing Smart Barangay Health Monitoring Kiosk to achieve the highest practical measurement accuracy, repeatability, reliability, and consistency that its existing hardware can provide.

This is an existing project. Do not build a new system from scratch.

Your responsibility is to improve the complete measurement pipeline, from the moment a citizen begins a measurement until the final result is validated, displayed, and saved.

Do not focus exclusively on sensor calibration. Accuracy depends on hardware configuration, sensor positioning, environmental conditions, measurement timing, signal processing, calibration, user interaction, and software calculations.

Your improvements must address all of these factors.

---

# 1. ABSOLUTE HARDWARE CONFIGURATION LOCK

The Raspberry Pi is the main controller. All sensors and modules connect directly to the Raspberry Pi.

The following wiring is final and must not be changed.

## HC-SR04 — Height

| Connection | Raspberry Pi |
|---|---|
| VCC | 5V, physical pin 2 or 4 |
| GND | Physical pin 6 |
| TRIG | BCM GPIO14, physical pin 8 |
| ECHO | BCM GPIO15, physical pin 10, through 1kΩ/2kΩ voltage divider |

Configuration:
- Overhead-mounted sensor facing downward.
- `SENSOR_MOUNT_HEIGHT_CM` in `.env`.
- Default mounting height: 225 cm.
- Height = mounting height minus measured sensor-to-head distance.

## HX711 — Weight

| Connection | Raspberry Pi |
|---|---|
| VCC | **3.3V, physical pin 1 or 17** |
| GND | Physical pin 6 or 9 |
| DT/DOUT | BCM GPIO5, physical pin 29 |
| SCK | BCM GPIO6, physical pin 31 |

Configuration:
- Channel A.
- Gain 128.
- Load cells connected through the existing bridge arrangement.
- Calibration factor: `WEIGHT_CALIBRATION` in `.env`.

**IMPORTANT: HX711 VCC IS 3.3V, NOT 5V.**

Verify that the actual HX711 breakout board and load-cell excitation configuration support this supply voltage.

## MLX90614 / GY-906 — Temperature

| Connection | Raspberry Pi |
|---|---|
| VCC | 3.3V, physical pin 1 or 17 |
| GND | Physical pin 9 |
| SDA | BCM GPIO2, physical pin 3 |
| SCL | BCM GPIO3, physical pin 5 |

Configuration:
- I2C-1.
- Address `0x5A`.
- Offset: `TEMPERATURE_OFFSET` in `.env`.

## MAX30102 — Pulse and SpO2

| Connection | Raspberry Pi |
|---|---|
| VCC | 3.3V, physical pin 1 or 17 |
| GND | Physical pin 9 |
| SDA | BCM GPIO2, physical pin 3 |
| SCL | BCM GPIO3, physical pin 5 |

Configuration:
- I2C-1.
- Address `0x57`.
- Shares the I2C bus with MLX90614.

Implement the driver using the Raspberry Pi's I2C interface.

## BP Monitor Relay

| Connection | Raspberry Pi |
|---|---|
| VCC | 5V, physical pin 2 or 4 |
| GND | Physical pin 6 |
| IN | BCM GPIO23, physical pin 16 |

Configuration:
- Active-low.
- COM and NO across the BP monitor's low-voltage Start button only.
- Existing relay pulse duration: `RELAY_PULSE_SECONDS`.
- Default behavior: activate for 5 seconds, then release.

Do not connect the relay to mains electricity or the BP monitor's power supply, battery terminals, or pump.

## Webcam

- USB-A connection.
- OpenCV `cv2.VideoCapture(CAMERA_INDEX)`.
- `CAMERA_INDEX` in `.env`.
- Default index: 0.

## Power Restrictions

| Component | Supply |
|---|---|
| HC-SR04 | 5V |
| HX711 | **3.3V** |
| MLX90614 | 3.3V |
| MAX30102 | 3.3V |
| Relay | 5V |

Maintain common ground.

Never apply 5V directly to Raspberry Pi GPIO or 3.3V I2C connections.

**Do not change the wiring, GPIO assignments, voltage configuration, sensor locations, communication interfaces, or controller architecture without first identifying a genuine safety issue and requesting approval.**

---

# 2. PRIMARY OBJECTIVE: BUILD AN ACCURATE MEASUREMENT PIPELINE

Inspect the current implementation and redesign the measurement processing flow where necessary without unnecessarily rewriting the application.

Every sensor measurement must follow this general sequence:

1. Hardware initialization.
2. Sensor connection verification.
3. Sensor readiness verification.
4. User positioning and preparation.
5. Raw measurement acquisition.
6. Signal-quality assessment.
7. Invalid reading rejection.
8. Noise reduction and signal processing.
9. Calibration correction.
10. Measurement stability assessment.
11. Final measurement calculation.
12. Plausibility validation.
13. Result presentation.
14. User confirmation or retry when appropriate.
15. Database storage with measurement metadata.

The system must never assume that a sensor is accurate simply because it returns a number.

A reading should only be accepted when it passes the appropriate sensor-specific quality and validity checks.

Do not use one universal filtering or acceptance method for every sensor. Each sensor has different physical characteristics and measurement errors.

---

# 3. SENSOR-SPECIFIC ACCURACY OPTIMIZATION

## A. Weight Measurement — HX711

Investigate the complete weight measurement process.

### Hardware and mechanical assessment

Inspect:
- Load-cell arrangement.
- Mechanical mounting.
- Platform stability.
- Load distribution.
- Mechanical interference.
- Cable connections.
- Electrical noise.
- HX711 supply voltage.
- Grounding.
- Load-cell excitation voltage.
- HX711 sampling configuration.

Determine whether the existing physical setup limits the accuracy before attempting software compensation.

### Calibration implementation

Implement a proper multi-point calibration procedure.

The procedure should include:

1. Allow the sensor to initialize and stabilize.
2. Ensure the weighing platform is unloaded.
3. Collect multiple raw readings.
4. Calculate a stable zero offset.
5. Perform tare.
6. Place a known reference weight on the platform.
7. Record multiple raw measurements.
8. Calculate the calibration factor.
9. Repeat using additional reference weights.
10. Evaluate linearity across the intended measurement range.
11. Save the approved calibration factor.
12. Verify calibration using independent reference weights.

Do not calculate calibration from a single unstable reading.

If multi-point calibration demonstrates significant nonlinearity, determine whether a justified correction model is appropriate. Do not introduce unnecessary polynomial corrections that overfit the calibration samples.

### Signal processing

Evaluate:
- Median filtering.
- Moving average.
- Exponential moving average.
- Standard deviation.
- Measurement stability.
- Outlier rejection.
- Zero drift.
- Long-term drift.

Choose the most appropriate method based on actual test data.

Implement a stability detection mechanism.

The system should only finalize weight when readings remain within a justified stability threshold for a specified period.

Do not simply average unstable measurements.

### Weight measurement flow

1. Check that the platform is empty before a new measurement.
2. Perform or verify tare.
3. Ask the citizen to stand properly.
4. Wait for the load-cell readings to stabilize.
5. Collect the measurement window.
6. Reject unstable measurements.
7. Calculate the final weight.
8. Display the result.
9. Save the accepted reading.

Allow the citizen to retry if the measurement is unstable.

Preserve `WEIGHT_CALIBRATION` in `.env`.

---

## B. Height Measurement — HC-SR04

Investigate the complete ultrasonic distance measurement process.

### Sensor configuration

Verify:
- Trigger pulse duration.
- Echo pulse timing.
- GPIO timing reliability.
- Timeout handling.
- Distance calculation.
- Sensor mounting.
- Sensor alignment.
- Measurement angle.
- Sensor-to-head distance.
- Environmental interference.

Ensure that the ECHO voltage divider remains in place.

### Mounting calibration

Create a calibration procedure using a known physical distance.

The procedure should:

1. Measure the actual distance from the sensor face to the floor.
2. Compare it with the configured mounting height.
3. Verify sensor distance measurements using known reference distances.
4. Determine any consistent offset or scale error.
5. Save the approved mounting height.
6. Validate the resulting height calculation using independent reference measurements.

Preserve:

`SENSOR_MOUNT_HEIGHT_CM`

### Signal processing

Evaluate:
- Multiple ultrasonic samples.
- Median filtering.
- Outlier rejection.
- Invalid echo detection.
- Measurement timeouts.
- Measurement stability.
- Positioning-related variation.

Avoid treating the sensor's displayed decimal precision as proof of accuracy.

### Height measurement flow

1. Instruct the citizen to stand directly beneath the sensor.
2. Ensure proper head positioning.
3. Ensure the citizen is standing upright.
4. Ask the citizen to remain still.
5. Collect multiple distance measurements.
6. Reject invalid or inconsistent echoes.
7. Calculate the sensor-to-head distance.
8. Calculate height using the configured mounting height.
9. Validate the result against plausible measurement limits.
10. Display the result.
11. Allow another attempt if the measurement is unstable.

Do not silently substitute old readings when the sensor fails.

---

## C. Temperature Measurement — MLX90614

Investigate the sensor's actual operating characteristics.

Do not treat an infrared surface-temperature sensor as automatically equivalent to a clinical body-temperature instrument.

### Calibration

Implement a comparison-based calibration procedure:

1. Verify the sensor's exact model and variant.
2. Confirm I2C communication at `0x5A`.
3. Allow the sensor to stabilize.
4. Use an appropriate reference thermometer.
5. Collect repeated measurements under controlled conditions.
6. Compare readings at multiple temperature points when possible.
7. Determine whether there is a consistent offset or another error pattern.
8. Save only justified calibration adjustments.

Preserve:

`TEMPERATURE_OFFSET`

Do not continuously adjust the offset to force readings to match individual reference readings.

### Measurement conditions

Evaluate:
- Sensor-to-forehead distance.
- Sensor field of view.
- Forehead positioning.
- Ambient temperature.
- Airflow.
- Sensor stabilization.
- Measurement repeatability.
- Surface temperature variation.

Create instructions that help citizens maintain a consistent measurement position.

### Measurement flow

1. Check sensor availability.
2. Verify sensor readiness.
3. Instruct the citizen to position their forehead correctly.
4. Collect multiple valid object-temperature readings.
5. Reject invalid measurements.
6. Apply approved calibration.
7. Evaluate measurement consistency.
8. Display the result with appropriate limitations.

Clearly identify the result as an infrared forehead/object-temperature measurement unless the complete system has undergone the required clinical validation.

---

## D. Pulse and SpO2 — MAX30102

Implement and optimize the MAX30102 driver for the Raspberry Pi.

Do not fabricate values or use simulated values when actual sensor data is unavailable.

### Initialization

Verify:
- I2C communication at `0x57`.
- Sensor identity and initialization.
- LED configuration.
- Sampling frequency.
- ADC range.
- FIFO handling.
- Red and infrared signal acquisition.
- Sensor readiness.

### Signal processing

Implement appropriate:
- DC removal.
- Signal filtering.
- Pulse waveform extraction.
- Peak detection.
- Beat interval validation.
- Motion artifact detection.
- Signal quality assessment.
- Pulse calculation.
- SpO2 estimation.

Choose algorithm parameters based on the sensor's actual sampling configuration and collected signal data.

Do not apply arbitrary filters that remove meaningful physiological signal information.

### Measurement flow

1. Initialize the sensor.
2. Instruct the citizen to position their finger correctly.
3. Wait for sufficient signal acquisition.
4. Check signal quality.
5. Reject measurements with poor signal quality.
6. Process red and infrared signals.
7. Calculate pulse rate and SpO2.
8. Evaluate consistency.
9. Display accepted results.
10. Allow retry when necessary.

Separate signal-quality failure from actual physiological readings.

Do not display zero or an old measurement as a current reading.

Do not claim clinical validation without suitable reference testing.

---

## E. Blood Pressure — Relay and Webcam OCR

The BP monitor performs the actual blood pressure measurement.

The kiosk activates the monitor through the existing relay and reads the displayed result using webcam OCR.

These are two different processes and must be evaluated separately.

### BP monitor activation

Preserve:
- GPIO23.
- Active-low behavior.
- Existing relay pulse configuration.
- Low-voltage Start button connection.

Ensure:
- Correct activation timing.
- No accidental repeated activation.
- Relay returns to its inactive state.
- Camera capture starts at the appropriate time.

### OCR accuracy optimization

Inspect and optimize the entire image-processing pipeline.

Evaluate:
- Camera resolution.
- Focus.
- Exposure.
- Brightness.
- Contrast.
- Glare.
- Camera positioning.
- Display cropping.
- Perspective correction.
- Rotation correction.
- Thresholding.
- Noise removal.
- Digit segmentation.
- OCR engine configuration.

Use the most appropriate preprocessing methods based on actual captured images.

### OCR validation

The system must identify:

- Systolic pressure.
- Diastolic pressure.
- Pulse rate, if displayed.

Implement:
- OCR confidence assessment.
- Numeric validation.
- Field identification.
- Plausibility checks.
- Incomplete result detection.
- Retry handling.
- Manual review when recognition is uncertain.

Do not silently convert uncertain OCR output into a valid reading.

Where possible, store the captured image or a suitable audit reference so OCR errors can be reviewed.

### Blood pressure measurement flow

1. Verify that the monitor and relay are ready.
2. Position the citizen correctly.
3. Explain the measurement process.
4. Activate the BP monitor.
5. Wait for the monitor to finish.
6. Capture the display.
7. Process the image.
8. Extract the displayed values.
9. Validate the extracted values.
10. Present the result for review when confidence is insufficient.
11. Save only accepted readings.

Do not claim that improved OCR improves the BP monitor's clinical measurement accuracy.

---

# 4. GLOBAL CALIBRATION SYSTEM

Build a centralized calibration management mechanism.

Each sensor must have its own calibration configuration and validation procedure.

The calibration system should support:

- Current calibration values.
- Calibration date.
- Calibration version.
- Reference instrument used.
- Reference values.
- Measured values.
- Calibration operator or authorized administrator.
- Previous calibration records.
- Calibration verification status.

Calibration must be persistent across application restarts.

Do not allow ordinary citizen measurements to automatically modify calibration factors.

Use separate calibration and normal measurement modes.

### Calibration workflow

The recommended calibration workflow is:

1. Administrator opens calibration settings.
2. System verifies sensor availability.
3. System checks sensor readiness.
4. Administrator selects the sensor.
5. System explains the reference equipment required.
6. Administrator enters or collects reference values.
7. System collects repeated sensor measurements.
8. System calculates calibration parameters.
9. System evaluates calibration quality.
10. System displays the proposed correction.
11. Administrator reviews and approves it.
12. System saves the calibration configuration.
13. System performs a verification measurement.
14. System records the calibration history.

If calibration quality is poor, reject the calibration instead of saving an unreliable correction.

---

# 5. MEASUREMENT FLOW AND CITIZEN EXPERIENCE

Optimize the entire kiosk measurement session.

Create a consistent sequence while accounting for different sensor requirements.

Recommended sequence:

1. Citizen login or registration.
2. Explain measurement preparation.
3. Check hardware readiness.
4. Measure height.
5. Measure weight.
6. Calculate BMI.
7. Measure temperature.
8. Measure pulse and SpO2.
9. Perform blood pressure measurement.
10. Validate collected readings.
11. Display the completed results.
12. Save the measurement session.
13. Display previous readings and trends when available.
14. Return to the welcome screen securely.

The sequence may be adjusted only when there is a justified technical or measurement-quality reason.

### User positioning instructions

Provide clear instructions for each measurement.

Examples:

**Height**
- Stand upright.
- Look straight ahead.
- Remain beneath the sensor.
- Avoid unnecessary movement.

**Weight**
- Stand centrally on the platform.
- Keep both feet positioned properly.
- Avoid touching surrounding structures.
- Remain still until the reading stabilizes.

**Temperature**
- Position the forehead correctly.
- Maintain the specified measurement distance.
- Avoid unnecessary movement.

**Pulse and SpO2**
- Position the finger correctly.
- Avoid movement.
- Wait until signal quality is sufficient.

**Blood pressure**
- Sit comfortably.
- Follow the BP monitor's instructions.
- Maintain appropriate arm and cuff positioning.
- Avoid movement during measurement.

Do not overwhelm citizens with unnecessary instructions. Present them at the appropriate step.

---

# 6. SENSOR READINESS AND FAILURE HANDLING

Implement a proper hardware readiness system.

Before beginning a measurement session, verify that the necessary sensors are connected and functioning.

Distinguish these conditions:

- Sensor disconnected.
- Sensor initialization failed.
- Sensor responding but not ready.
- Measurement acquisition failed.
- Measurement unstable.
- Measurement rejected.
- Measurement successfully completed.

A sensor returning a value does not automatically mean that its reading is valid.

If one sensor fails, determine whether the rest of the measurement session can continue safely.

Never fabricate missing data.

Never replace missing readings with zero.

Never silently reuse previous readings.

Display useful error messages and provide appropriate retry options.

---

# 7. DATA STORAGE AND MEASUREMENT TRACEABILITY

Improve the measurement records so that the accuracy of the system can be evaluated later.

Where practical, store:

- Citizen or session identifier.
- Measurement timestamp.
- Raw sensor reading.
- Calibrated reading.
- Final accepted reading.
- Sensor status.
- Measurement validity.
- Signal-quality information.
- Calibration version.
- Measurement retry count.
- OCR confidence where applicable.
- Relevant error or rejection reason.

Do not expose identifiable patient information in research exports unless authorized and necessary.

Protect sensitive health records through appropriate access controls.

Ensure that failed measurements are not confused with successful measurements.

---

# 8. ACCURACY TESTING AND STATISTICAL EVALUATION

Create a formal testing framework.

Do not assume that software improvements increase accuracy without experimental evidence.

For each sensor, test using appropriate reference equipment.

### Recommended evaluation metrics

**Absolute Error**

Absolute Error = |Measured Value − Reference Value|

**Mean Absolute Error**

MAE = Sum of Absolute Errors / Number of Valid Trials

**Mean Error**

Mean Error = Sum of (Measured Value − Reference Value) / Number of Valid Trials

**Standard Deviation**

Evaluate how much repeated measurements vary.

**Pass Rate**

Pass Rate = (Number of Measurements Within Defined Tolerance / Total Valid Measurements) × 100

Also report:

- Maximum absolute error.
- Repeatability.
- Measurement stability.
- Valid measurement rate.
- Rejection rate.
- Number of trials.
- Measurement range.
- Calibration status.

### Important testing rules

1. Use reference instruments with known specifications.
2. Record actual results.
3. Do not fabricate readings.
4. Do not remove inconvenient results without a documented reason.
5. Do not tune calibration and evaluate it on the exact same data only.
6. Separate calibration trials from independent validation trials.
7. Test multiple measurement levels.
8. Document environmental conditions.
9. Identify outliers and explain their treatment.
10. Report limitations honestly.

For each sensor, distinguish:

- Manufacturer accuracy specification.
- Applicable recognized standards.
- Researcher-defined acceptance criteria.
- Actual prototype performance.

Do not claim compliance with ISO or other standards unless the relevant requirements and testing procedures have been followed.

---

# 9. PERFORMANCE OPTIMIZATION WITHOUT SACRIFICING ACCURACY

Optimize the application without introducing unnecessary latency or unstable readings.

Investigate:

- GPIO timing.
- I2C communication.
- Sensor sampling frequency.
- CPU usage.
- Memory usage.
- Threading and asynchronous operations where appropriate.
- Database write performance.
- Sensor initialization time.
- Camera processing time.

Do not optimize speed by reducing the number of measurements below what is needed for reliable results.

Do not use aggressive filtering merely to make displayed values appear stable.

A stable but biased reading is not an accurate reading.

Prioritize measurement validity over presentation speed.

---

# 10. SOFTWARE AND CONFIGURATION PRESERVATION

Inspect the existing codebase before modifying anything.

Important existing files include:

- `sensor_manager.py`
- `.env`
- `test_camera.py`
- `live_preview.py`
- `run.sh`

Existing configuration variables:

- `WEIGHT_CALIBRATION`
- `SENSOR_MOUNT_HEIGHT_CM`
- `TEMPERATURE_OFFSET`
- `CAMERA_INDEX`
- `RELAY_PULSE_SECONDS`
- `SIMULATE_SENSORS`

Requirements:

- Preserve existing architecture where possible.
- Preserve existing working features.
- Avoid unnecessary full rewrites.
- Keep sensor logic modular.
- Keep calibration values configurable.
- Add validation and error handling.
- Preserve database compatibility.
- Do not change wiring or pin assignments.
- Do not remove existing features.
- Do not introduce another controller.
- Do not introduce simulated readings into production measurement sessions.

If a database schema change is necessary, explain the migration and preserve existing records.

---

# 11. REQUIRED DEVELOPMENT WORKFLOW

Follow this workflow in order.

## Phase 1 — Full Project Audit

Inspect the entire project.

Understand:
- Application architecture.
- Sensor drivers.
- Measurement flow.
- Calibration implementation.
- Database structure.
- Existing interfaces.
- Error handling.
- Configuration.
- Hardware assumptions.

Identify every weakness that could reduce measurement accuracy.

Do not modify files during this phase.

## Phase 2 — Technical Accuracy Assessment

Produce a detailed assessment for each sensor.

For each one, explain:

- Current implementation.
- Potential measurement errors.
- Calibration weaknesses.
- Signal-processing weaknesses.
- Hardware limitations.
- Software limitations.
- Recommended improvements.

Classify findings as critical, high, medium, or low priority.

## Phase 3 — Proposed Engineering Plan

Provide an implementation plan.

Include:
- Files to modify.
- Files to create.
- Calibration changes.
- Measurement-flow changes.
- Signal-processing changes.
- Database changes.
- UI changes.
- Testing requirements.

Explain the expected benefit and possible disadvantages of every major change.

## Phase 4 — Implementation

After presenting the audit and implementation plan, proceed with the approved improvements.

Modify only the necessary files.

Preserve all working functionality and the exact hardware configuration.

## Phase 5 — Testing

Run available tests.

Separate:
- Static code checks.
- Unit tests.
- Simulated tests.
- Hardware communication tests.
- Actual sensor measurement tests.
- Reference-instrument validation.

Clearly identify tests that require physical access to the kiosk.

Never report a hardware test as successful if it was not actually performed.

## Phase 6 — Final Engineering Report

Provide:

1. Summary of improvements.
2. Files modified.
3. Calibration algorithms implemented.
4. Measurement-flow changes.
5. Filtering and signal-processing methods.
6. Error-handling improvements.
7. Test results.
8. Remaining limitations.
9. Required physical validation.
10. Recommended future improvements.

---

# 12. NON-NEGOTIABLE RULES

- Raspberry Pi remains the only controller.
- All sensors remain directly connected to the Raspberry Pi.
- Do not introduce an ESP32.
- Do not change GPIO assignments.
- Do not change wiring.
- Do not change sensor power requirements.
- HX711 VCC remains **3.3V**.
- MLX90614 and MAX30102 remain on 3.3V.
- HC-SR04 remains on 5V with its ECHO voltage divider.
- Relay remains on GPIO23 and active-low.
- Webcam remains USB-connected.
- Do not invent calibration results.
- Do not fabricate sensor readings.
- Do not hide sensor limitations.
- Do not claim clinical accuracy without proper evidence.
- Do not sacrifice accuracy for speed.
- Do not make destructive changes without explaining them.
- Do not overwrite existing calibration values without authorization.

# FINAL OBJECTIVE

Make this kiosk the most accurate and reliable system that its existing hardware can realistically achieve.

Do not simply make the readings look stable. Make the measurements technically defensible.

Every improvement must have a clear engineering justification, and every accuracy claim must be supported by actual testing.

The final system should have a repeatable measurement process, reliable calibration procedures, robust signal processing, clear error handling, traceable measurement records, and documented validation results.

**Begin with Phase 1: Full Project Audit. Do not modify any files until the audit and proposed engineering plan have been presented.**
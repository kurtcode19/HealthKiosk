# Task: Improve the Existing Blood Pressure OCR Extraction Pipeline

You are working on an existing Smart Barangay Health Monitoring Kiosk application running on a Raspberry Pi 4 (2GB RAM).

Your task is to **inspect, improve, and optimize the existing blood pressure (BP) image capture and OCR extraction pipeline only**.

The objective is to reliably extract the Systolic (SYS), Diastolic (DIA), and Pulse (PUL) numerical readings from a photograph of the BP monitor display after the measurement has finished.

## 1. CRITICAL: Preserve the Existing Application

Before making any modifications:

1. Inspect the entire existing project structure.
2. Identify the current BP measurement workflow, camera implementation, OCR implementation, data extraction logic, validation, and database integration.
3. Identify all existing functions, classes, routes, APIs, database models, configuration variables, and UI components involved in the BP workflow.
4. Understand how the existing relay activation and measurement completion process works.
5. Identify which components are already working and must remain untouched.

**Strict modification rules:**

- Do not rebuild or rewrite the application.
- Do not replace the existing architecture.
- Do not modify unrelated features or modules.
- Do not change the existing database schema unless absolutely necessary and explicitly justified.
- Do not change authentication, citizen registration, health records, dashboards, or other sensor implementations.
- Do not modify the existing BP relay wiring, GPIO configuration, or relay activation logic.
- Do not change the BP monitor hardware communication method.
- Do not introduce an ESP32 or another controller.
- Do not change existing API contracts or function signatures unless absolutely necessary.
- Preserve existing configuration variables and environment settings.
- Reuse existing dependencies whenever possible.
- Avoid introducing heavyweight AI models or unnecessary packages.

If a required change could affect another part of the application, explain the impact before implementing it.

## 2. Primary Objective

Improve the existing pipeline:

BP measurement finishes → Camera captures the BP monitor display → Image preprocessing → OCR extraction → Numerical parsing → Validation → Existing application receives the extracted readings.

The expected output is:

- Systolic blood pressure (SYS), in mmHg
- Diastolic blood pressure (DIA), in mmHg
- Pulse rate (PUL), in BPM

Example:

SYS: 120 mmHg  
DIA: 80 mmHg  
PUL: 75 BPM

The extracted values must be returned in the exact format expected by the existing application.

## 3. Hardware and Performance Constraints

The application runs on:

- Raspberry Pi 4
- 2GB RAM
- Linux operating system
- Existing USB webcam
- Existing BP monitor with a digital display

Optimize the pipeline for limited CPU and memory resources.

Preferred technologies:

- Python
- OpenCV
- Tesseract OCR 5
- NumPy

Do not introduce EasyOCR, PaddleOCR, large neural networks, GPU dependencies, or cloud OCR services unless the existing application already depends on them and there is a compelling technical reason.

The OCR process must run locally and work without an internet connection.

## 4. Camera Capture Improvements

Inspect the existing camera implementation before modifying it.

Improve the capture process while preserving its existing interface.

Requirements:

1. Reuse the existing webcam initialization and camera configuration.
2. Capture a still image after the existing BP measurement completion mechanism indicates that the measurement is finished.
3. Do not trigger image capture prematurely.
4. Allow the camera to settle before capturing.
5. Capture multiple frames when necessary.
6. Check that the display is sufficiently stable before proceeding.
7. Select a clear, sharp frame rather than blindly using the first captured image.
8. Avoid unnecessary continuous image processing that could consume excessive CPU resources.
9. Release camera resources correctly after capture.
10. Handle camera errors and failed captures without crashing the application.

Do not invent a new measurement completion detection mechanism if the existing program already has one. Reuse it.

## 5. Image Processing Pipeline

Implement or improve the image preprocessing using OpenCV.

Recommended processing sequence:

1. Load the captured image.
2. Locate or use the existing configured region of interest (ROI) for the BP display.
3. Crop the display to remove unnecessary background, monitor casing, and surrounding objects.
4. Convert the cropped image to grayscale.
5. Apply contrast enhancement when necessary.
6. Apply Otsu thresholding or adaptive thresholding depending on the image conditions.
7. Resize the image approximately 2–3 times to improve character recognition.
8. Apply light noise removal when necessary.
9. Generate alternative preprocessing versions if the primary version produces an unreliable result.

Do not blindly apply every preprocessing technique. Select methods based on actual image quality and recognition results.

Avoid excessive morphological operations that could remove or connect LCD digit segments.

### ROI requirements

If the existing program already uses predefined display coordinates, preserve them unless there is a demonstrated reason to improve them.

If the display layout allows it, separate the image into three regions:

- SYS region
- DIA region
- PUL region

Use the existing BP monitor's display layout to determine the actual coordinates.

Do not invent arbitrary crop coordinates.

If the monitor model or image is unavailable, implement configurable ROI coordinates and clearly document how they must be calibrated.

## 6. OCR Configuration

Use Tesseract OCR as the primary recognition engine.

Configure it specifically for numerical readings.

Recommended initial configuration:

- OCR Engine Mode: `--oem 1`
- Page Segmentation Mode: `--psm 7` for individual single-line numeric regions
- Character whitelist: `0123456789`

Example:

```bash
tesseract processed_bp.png stdout \
  --oem 1 \
  --psm 7 \
  -c tessedit_char_whitelist=0123456789
```

Test alternative page segmentation modes where appropriate, particularly:

- PSM 6 for a uniform text block.
- PSM 7 for a single line.
- PSM 11 for sparse text.

Choose the best configuration based on actual test images.

If the SYS, DIA, and PUL regions are processed independently, recognize them separately instead of relying exclusively on whole-image OCR.

Do not assume that a successful Tesseract execution means the recognized values are correct.

## 7. Numerical Parsing

Implement robust extraction of the three BP readings.

The parser must:

1. Remove unnecessary whitespace and OCR artifacts.
2. Extract numeric characters.
3. Associate each value with its correct field (SYS, DIA, PUL).
4. Avoid confusing systolic and diastolic values.
5. Avoid confusing pulse digits with BP digits.
6. Reject missing or incomplete readings.
7. Reject ambiguous results instead of guessing.
8. Preserve the numerical values without changing their meaning.

Do not simply assume that the first three numbers recognized by Tesseract always correspond to SYS, DIA, and PUL.

Use the actual display layout and existing field labels or ROI positions to identify each reading.

## 8. Validation and Reliability

Implement a validation layer without changing the existing application's data model.

Requirements:

- Check that all three readings were extracted.
- Check that each value contains only valid numerical characters.
- Apply configurable plausibility limits appropriate to the device and intended testing population.
- Reject malformed or incomplete results.
- Compare repeated captures when multiple frames are used.
- Detect inconsistent readings across captures.
- Avoid saving questionable results automatically.
- Return a clear success or failure status to the existing application.

Important:

Do not treat Tesseract's OCR confidence score as proof of medical correctness.

A high-confidence but incorrect digit must still be treated as a possible extraction error.

If recognition is unsuccessful, return a structured failure result and allow the existing application to retry or request manual review.

Never fabricate missing digits or silently replace uncertain readings with estimated values.

## 9. Integration With Existing Application

This is a modification of an existing application, not a new standalone OCR application.

Preserve the existing integration points.

The improved pipeline must return the extracted values in the format expected by the current BP workflow.

The existing application must continue to handle:

- BP measurement initiation.
- Existing relay activation.
- Measurement completion.
- Displaying the extracted results.
- Saving the results to the existing database.
- Associating readings with the correct citizen and measurement session.
- Existing health-record functionality.

Do not duplicate database insertion logic inside the OCR module.

The OCR component should focus on image capture, preprocessing, recognition, parsing, and returning validated extraction results.

## 10. Error Handling and Logging

Add useful diagnostic logging without exposing unnecessary patient information.

Record relevant technical details such as:

- Capture timestamp.
- Camera capture success or failure.
- Image preprocessing method.
- OCR configuration used.
- Extracted values.
- OCR confidence where available.
- Validation outcome.
- Retry count.
- Processing duration.
- Error details.

Avoid logging identifiable patient information or unnecessary health information in ordinary application logs.

Do not allow an OCR failure to crash or corrupt the rest of the application.

## 11. Testing and Performance Evaluation

Create or improve tests for the OCR pipeline independently of the rest of the application.

Use actual photographs of the BP monitor display whenever possible.

Test:

- Clear display images.
- Slightly blurred images.
- Low-light images.
- Uneven lighting.
- Glare and reflections.
- Different camera distances.
- Slight camera positioning changes.
- Different displayed numerical values.
- Partially obstructed or unreadable displays.
- Repeated captures of the same measurement.

Measure:

1. Exact SYS recognition rate.
2. Exact DIA recognition rate.
3. Exact PUL recognition rate.
4. Complete-record exact recognition rate.
5. Invalid extraction/rejection rate.
6. Processing time per measurement.
7. CPU and memory usage on the Raspberry Pi 4 (2GB).

Calculate exact recognition accuracy using:

Correctly extracted values / Total reference values × 100

Evaluate the complete record separately:

Records where SYS, DIA, and PUL are all correct / Total valid test records × 100

Do not claim 100% accuracy without test results demonstrating it.

Keep a set of independent validation images that are not used to tune the OCR pipeline.

## 12. Implementation Workflow

Work in the following stages:

### Phase 1 — Audit

Inspect the existing project and identify the current OCR and BP workflow.

Report:

- Existing files involved.
- Existing functions and dependencies.
- Current image capture mechanism.
- Current OCR method.
- Current extraction and validation logic.
- Problems identified.
- Proposed minimal modifications.

Do not modify files during this phase.

### Phase 2 — Implementation Plan

Provide a concise plan identifying exactly which files need modification and why.

Clearly distinguish between:

- Files that need modification.
- New files that are genuinely necessary.
- Files that must remain untouched.

Avoid unnecessary restructuring.

### Phase 3 — Implementation

Implement the improvements using the smallest reasonable changes.

Preserve existing behavior outside the OCR extraction pipeline.

Do not replace working functionality simply to introduce a different coding style or architecture.

### Phase 4 — Testing

Run the existing tests and the new OCR tests.

Check that:

- The application still starts.
- The existing BP workflow still works.
- Relay activation remains unchanged.
- The camera remains functional.
- OCR extraction returns the expected data structure.
- Invalid OCR results are rejected safely.
- Existing database integration remains functional.
- No unrelated functionality has been broken.

Test resource consumption on the actual Raspberry Pi 4 (2GB), if available.

### Phase 5 — Final Report

Provide:

1. Summary of existing OCR problems.
2. Files modified.
3. Files created, if any.
4. Improvements implemented.
5. OCR configuration selected.
6. Image preprocessing methods selected.
7. Test results.
8. Processing time and memory usage.
9. Known limitations.
10. Instructions for calibrating the display ROI and testing with the actual BP monitor.

Clearly identify anything that could not be tested due to unavailable hardware or sample images.

## FINAL RESTRICTION

**Modify only the existing BP image capture, image preprocessing, OCR extraction, parsing, and directly necessary validation pipeline.**

Preserve the existing application architecture, hardware connections, relay logic, database structure, and unrelated features.

Do not proceed with broad refactoring or rebuilding.

Begin with Phase 1 (Audit) and wait for approval before making modifications.
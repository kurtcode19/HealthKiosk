You are a senior Python Computer Vision engineer. Generate a complete, production-ready Python script to perform local OCR on a specific digital blood pressure monitor using a Raspberry Pi 4 (2GB RAM).

CONTEXT & TARGET IMAGE
----------------------
We are building a kiosk. The camera captures an image of an "Indoplas" blood pressure monitor. 
The monitor has a bright green seven-segment LCD display. 
The layout has three rows of digits:
- Top: Systolic (SYS)
- Middle: Diastolic (DIA)
- Bottom: Pulse (PUL)
The image will likely have bright white glare on the plastic and dark shadows on the edges. 
We must use OpenCV for preprocessing and the system-level `ssocr` (Seven Segment OCR) tool for extraction.

REQUIRED PIPELINE ARCHITECTURE
------------------------------
The script must execute the following steps in order:

1. IMAGE INPUT & DOWNSCALING
   - Accept a single image path via CLI argument (`--image`).
   - Immediately resize the image so its width is exactly 800 pixels (preserve aspect ratio). This is critical to save RAM and CPU on the Pi 4.

2. HSV GREEN MASKING (Remove Glare and Shadows)
   - Convert the resized image to HSV color space.
   - Apply a mask to isolate ONLY the bright glowing green digits. (Use standard HSV bounds for bright green, e.g., lower=[40, 100, 100], upper=[80, 255, 255], but make these tunable constants at the top of the script).
   - This step should output a black-and-white image where the digits are white and everything else (white plastic, glare, shadow) is black.

3. MORPHOLOGICAL DILATION
   - Seven-segment digits are broken into separate segments. 
   - Apply `cv2.dilate` using a 3x3 kernel with 1 iteration to connect the segments into solid digits.
   - Invert the image (`cv2.bitwise_not`) so the digits are black on a white background (required by SSOCR).

4. DYNAMIC CROPPING (Row Extraction)
   - Find the bounding box of all non-zero pixels (the digits) to crop out any empty space.
   - Slice the image horizontally into three distinct regions based on the vertical percentages of the digits' bounding box:
     * Top 40%: Systolic
     * Middle 35%: Diastolic
     * Bottom 25%: Pulse

5. OCR EXTRACTION (SSOCR via subprocess)
   - Use Python's `subprocess.run` to call the `ssocr` command-line tool on each of the three cropped images.
   - Pass arguments to `ssocr` to expect a maximum of 3 digits (e.g., `ssocr -d 3 image.png`).
   - Capture the standard output, strip whitespace, and attempt to cast it to an integer.

6. DETERMINISTIC VALIDATION
   - Pass the three extracted integers through a validation function.
   - Rules:
     * Systolic must be 60-250.
     * Diastolic must be 40-150.
     * Pulse must be 30-220.
     * Systolic must be strictly greater than Diastolic.
   - If validation fails, or if `ssocr` returns unparseable text, the script must return a failed status and log which specific rule failed.

7. DEBUGGING OUTPUT (CRITICAL)
   - Add a `--debug` flag. 
   - When active, save the intermediate images to a `/debug` folder:
     * `01_original.jpg`
     * `02_masked.png`
     * `03_dilated_inverted.png`
     * `04_sys_crop.png`
     * `05_dia_crop.png`
     * `06_pul_crop.png`
   - This allows the developer to visually see exactly where the pipeline failed on the Raspberry Pi.

CLI INTERFACE
-------------
The script must be named `bp_ocr_pipeline.py` and support:
  python bp_ocr_pipeline.py --image path/to/image.jpg --debug

CODE QUALITY REQUIREMENTS
-------------------------
- Python 3.9+ compatible (Raspberry Pi OS).
- Dependencies: `opencv-python-headless` and `numpy`. (Do NOT use standard `opencv-python` to avoid GUI dependencies on the Pi).
- Include a function to check if `ssocr` is installed via `shutil.which('ssocr')` and print a helpful error message if missing.
- Output the final result as a clean JSON string to stdout so the main kiosk software can easily parse it:
  `{"status": "success", "systolic": 110, "diastolic": 61, "pulse": 40}`
  or
  `{"status": "failed", "reason": "SYS out of range", "raw_ocr": {"sys": 310, "dia": 61, "pul": 40}}`
- Use type hints and docstrings.
- No placeholder code. All logic must be fully implemented.

Provide the complete script and a `requirements.txt`.
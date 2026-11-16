# Smart Barangay Health Monitoring Kiosk — User Manual
**A Complete Guide for Barangay Citizens, Health Workers, and Operators**

---

## Table of Contents
1. [About the Smart Health Kiosk](#1-about-the-smart-health-kiosk)
2. [Kiosk Overview & Hardware Layout](#2-kiosk-overview--hardware-layout)
3. [Quick Start: Taking a Health Check](#3-quick-start-taking-a-health-check)
   - [Guest Mode (Anonymous)](#guest-mode-anonymous)
   - [Citizen Account Mode (Track History)](#citizen-account-mode-track-history)
   - [Language Selection (English / Tagalog / Bisaya)](#language-selection)
4. [Assessment Modes](#4-assessment-modes)
   - [Automatic Check (⚡ Hands-Free)](#automatic-check--hands-free)
   - [Choose Readings (☑ Custom Selection)](#choose-readings--custom-selection)
5. [Step-by-Step Measurement Guide](#5-step-by-step-measurement-guide)
   - [Step 1: Heart Rate & Blood Oxygen (SpO₂)](#step-1-heart-rate--blood-oxygen-spo2)
   - [Step 2: Body Temperature (Non-Contact Infrared)](#step-2-body-temperature-non-contact-infrared)
   - [Step 3: Weight Measurement](#step-3-weight-measurement)
   - [Step 4: Height Measurement](#step-4-height-measurement)
   - [Step 5: Blood Pressure Measurement](#step-5-blood-pressure-measurement)
6. [Understanding Your Results & Health Classifications](#6-understanding-your-results--health-classifications)
   - [Body Mass Index (BMI)](#body-mass-index-bmi)
   - [Blood Pressure (BP)](#blood-pressure-bp)
   - [Body Temperature](#body-temperature)
   - [Heart Rate (Pulse)](#heart-rate-pulse)
   - [Blood Oxygen Saturation (SpO₂)](#blood-oxygen-saturation-spo2)
   - [Overall Health Status](#overall-health-status)
   - [Important Clinical Disclaimer](#important-clinical-disclaimer)
7. [Citizen Accounts & Data Privacy](#7-citizen-accounts--data-privacy)
   - [Creating an Account (3 Easy Steps)](#creating-an-account-3-easy-steps)
   - [Logging In & Logging Out](#logging-in--logging-out)
   - [Managing BHW Consent](#managing-bhw-consent)
   - [Using the Citizen Web Portal](#using-the-citizen-web-portal)
8. [Barangay Health Worker (BHW) & Operator Manual](#8-barangay-health-worker-bhw--operator-manual)
   - [Daily Opening & Startup](#daily-opening--startup)
   - [Hygiene & Disinfection Guidelines](#hygiene--disinfection-guidelines)
   - [Assisting Seniors and PWDs](#assisting-seniors-and-pwds)
   - [Data Synchronization & Offline Storage](#data-synchronization--offline-storage)
   - [Technician & Calibration Access (⚙)](#technician--calibration-access-)
9. [Troubleshooting Guide](#9-troubleshooting-guide)
10. [Frequently Asked Questions (FAQ)](#10-frequently-asked-questions-faq)

---

## 1. About the Smart Health Kiosk

The **Smart Barangay Health Monitoring Kiosk** is a self-service health screening station built for Philippine barangay health centers. It empowers citizens to self-monitor vital signs and track health trends while providing Barangay Health Workers (BHWs) with actionable, community-level health data.

### Measured Vital Signs:
- ❤️ **Pulse Rate** (Heartbeats per minute / bpm)
- 🫁 **Blood Oxygen Saturation** (% SpO₂)
- 🌡️ **Body Surface Temperature** (°C)
- ⚖️ **Weight** (kg)
- 📏 **Height** (cm)
- 📊 **Body Mass Index (BMI)** (kg/m², automatically computed from height and weight)
- 🩺 **Blood Pressure** (Systolic / Diastolic in mmHg)

---

## 2. Kiosk Overview & Hardware Layout

```
                  ┌───────────────────────────────┐
                  │    HC-SR04 Height Sensor     │ (Overhead ultrasonic)
                  └───────────────┬───────────────┘
                                  │
                                  ▼
      ┌────────────────────────────────────────────────────────┐
      │                                                        │
      │   ┌────────────────────────────────────────────────┐   │
      │   │                                                │   │
      │   │           7-Inch Touchscreen Display           │   │
      │   │                                                │   │
      │   └────────────────────────────────────────────────┘   │
      │                                                        │
      │   [❤️ MAX30102]     [🌡️ MLX90614]     [📷 BP Webcam]  │
      │   Pulse / SpO2       Infrared Temp      OCR Camera     │
      │   Finger Clip        5 cm Sensor        & BP Monitor   │
      │                                                        │
      └───────────────────────────┬────────────────────────────┘
                                  │
                                  ▼
                  ┌───────────────────────────────┐
                  │   HX711 Weight Scale Platform │ (4x 50kg load cells)
                  └───────────────────────────────┘
```

| Sensor / Component | Location | How it Works |
|---|---|---|
| **7" Touchscreen** | Center console | Touch interface for navigation, instructions, and results. |
| **MAX30102 Pulse Oximeter** | Finger clip on console | Red/Infrared optical sensor measuring pulse and blood oxygen. |
| **MLX90614 IR Thermometer** | Target aperture on console | Non-contact thermopile sensing forehead infrared radiation. |
| **HC-SR04 Height Sensor** | Top overhead bracket | Ultrasonic sensor measuring clearance to top of head. |
| **HX711 Scale Platform** | Floor base | Four precision load cells measuring body weight. |
| **BP Monitor + Relay + Camera** | Arm cuff station | Relay activates cuff; camera reads display digits automatically. |

---

## 3. Quick Start: Taking a Health Check

When you walk up to the kiosk, you will see the **Welcome Screen**.

### Guest Mode (Anonymous)
> *Best for quick walk-in checks without saving a profile.*
1. Tap the large blue button: **"Start Health Check"** *(Simulan ang Pagsusuri)*.
2. Select your assessment mode: **Automatic Check** or **Choose Readings**.
3. Follow the guided on-screen instructions.
4. On the results screen, your vitals will be displayed immediately.
5. *(Optional)* Select your age bracket and gender to help the barangay with anonymous public health statistics.
6. Tap **"Done"** to finish. No personal identifying information is stored.

### Citizen Account Mode (Track History)
> *Best for regular monitoring, viewing trends, and sharing records with your BHW.*
1. Tap **"Log In"** *(Mag-log In)* on the welcome screen.
2. Enter your username and password using the on-screen touch keyboard.
3. Tap **"Log In"**.
4. Take your measurements.
5. On the results screen, tap **"Save Results"** *(I-save ang Resulta)* to record the readings in your personal profile.
6. Tap **"Logout"** when you are done to protect your account.

### Language Selection
At any time on the welcome and home screens, tap the **Language** button in the top navigation bar to choose your preferred language:
- **English** (Default)
- **Tagalog** *(Pagsusuri ng Kalusugan)*
- **Bisaya** *(Pagsusi sa Panglawas)*

---

## 4. Assessment Modes

After starting, you will choose how you want to take your readings:

### Automatic Check (⚡ Hands-Free)
- **Recommended for full health checkups.**
- The kiosk guides you through each sensor in sequential order:
  1. Pulse & Oxygen → 2. Temperature → 3. Weight → 4. Height → 5. Blood Pressure.
- Hands-free flow: as soon as one reading is successfully captured, the kiosk advances automatically to the next step.

### Choose Readings (☑ Custom Selection)
- **Ideal if you only want to check a specific vital sign** (e.g. only Blood Pressure or only Weight).
- Displays a grid of reading cards. Tap any active card to measure that specific vital sign.
- Cards colored grey are currently disabled or undergoing maintenance.
- Tap **"See Results"** once you have completed your chosen checks.

---

## 5. Step-by-Step Measurement Guide

### Step 1: Heart Rate & Blood Oxygen (SpO₂)
*Sensor: MAX30102 Pulse Oximeter Finger Clip*

1. **Positioning**: Insert your left or right **index finger** fully into the sensor clip until the tip reaches the end.
2. **Hand Placement**: Keep your palm facing down and rest your hand flat and relaxed on the console.
3. **During Measurement**: Stay completely still and breathe normally. Do not talk, tap your feet, or wiggle your finger.
4. **Duration**: Takes approximately **10 to 15 seconds** to stabilize.
5. **Tips for Best Accuracy**:
   - Cold hands reduce blood flow. Rub your hands together to warm them up if needed.
   - Heavy nail polish or artificial nails may block the optical light sensor. Use an unpolished finger.

---

### Step 2: Body Temperature (Non-Contact Infrared)
*Sensor: MLX90614 Medical IR Thermometer*

1. **Positioning**: Stand or sit facing the temperature sensor opening.
2. **Distance**: Position your forehead approximately **3 to 5 cm (about 2 finger widths)** from the sensor aperture.
3. **Preparation**: Push hair, bangs, hats, and eyeglasses away from your forehead.
4. **During Measurement**: Hold steady for 2 to 3 seconds until you hear the completion chime.
5. **Note on Readings**: This sensor reads forehead surface skin temperature, which correlates with body temperature. If you just arrived from direct hot sun or heavy rain, rest in the health center for 3 minutes before measuring.

---

### Step 3: Weight Measurement
*Sensor: 4x 50kg Heavy-Duty Load Cells + HX711 Amplifier*

1. **Positioning**: Step onto the center of the weighing platform with **both feet**.
2. **Posture**: Stand upright with your weight distributed evenly between both feet.
3. **Do Not Lean**: Do not lean against the kiosk frame, walls, or support bars while measuring, as this produces false light readings.
4. **Hold Still**: Remain still for 3 seconds while the scale stabilizes.
5. **Footwear**: For most accurate tracking, remove heavy boots, work shoes, and thick jackets or heavy bags.

---

### Step 4: Height Measurement
*Sensor: HC-SR04 Ultrasonic Overhead Sensor*

1. **Positioning**: Stand directly underneath the overhead height sensor beam while standing on the scale base.
2. **Posture**:
   - Keep heels together against the back guide.
   - Stand straight and tall.
   - Look straight ahead (do not tilt your chin up or look down at the floor).
   - Relax your shoulders and keep arms at your sides.
3. **Do Not Tiptoe**: Keep feet flat on the base.
4. **Hair & Headwear**: Remove hats, thick beanies, or bulky hair accessories (like high hair buns or caps) that could reflect ultrasonic sound prematurely.

---

### Step 5: Blood Pressure Measurement
*Sensor: Digital Blood Pressure Monitor with Auto-Relay & Camera OCR*

1. **Prepare**: Rest quietly for 3 to 5 minutes before checking blood pressure. Avoid caffeine or smoking 30 minutes prior.
2. **Apply Cuff**:
   - Wrap the cuff around your **bare upper arm** (left arm preferred), approximately 2 cm (1 inch) above your elbow crease.
   - The air tube should run down the center of your inner arm.
   - Fasten snugly: you should just be able to slide two fingertips under the cuff edge.
3. **Mount Monitor**: Hold or place the blood pressure monitor so its LCD display screen is facing directly towards the kiosk's camera lens.
4. **Start**:
   - Tap the blue **"Start BP"** button on the touchscreen.
   - The kiosk automatically triggers the monitor via its internal relay.
   - You will feel the cuff inflate.
5. **Hold Still**:
   - Keep your arm rested at heart level.
   - Do not talk, move, or clench your fist while the cuff is inflating or deflating.
6. **Verify Display**:
   - Once the reading is complete, the kiosk camera photographs the screen and recognizes the numbers (Systolic, Diastolic, and Pulse).
   - Confirm that the numbers shown on screen match the monitor's display. Tap **Confirm** to accept.

---

## 6. Understanding Your Results & Health Classifications

When all readings are complete, the **Your Results** screen displays your health summary cards. Every vital sign is evaluated against Philippine Department of Health (DOH), Philippine Heart Association (PHA), and World Health Organization (WHO) clinical thresholds.

### Color Code Indicators
- 🟢 **Green (Normal)**: Your reading is within the healthy recommended reference range.
- 🟡 **Yellow / Amber (Elevated / Caution)**: Borderline reading. Maintain healthy lifestyle habits and re-check periodically.
- 🔴 **Red (Attention Required)**: Out-of-range value. Consult with a Barangay Health Worker or Rural Health Unit physician.

---

### Body Mass Index (BMI)
*Computed automatically from Weight (kg) ÷ Height (m)²*

| BMI Range (kg/m²) | Classification | Color | Health Recommendation |
|---|---|---|---|
| Less than 18.5 | **Underweight** | 🟡 Yellow | Consider a nutrient-rich, balanced diet with more calories. |
| 18.5 – 24.9 | **Normal Weight** | 🟢 Green | Great job! Maintain regular physical activity and a balanced diet. |
| 25.0 – 29.9 | **Overweight** | 🟡 Yellow | Engage in regular exercise (30 mins/day) and portion control. |
| 30.0 – 34.9 | **Obese Class I** | 🔴 Red | Consult BHW for nutritional counseling and lifestyle guidance. |
| 35.0 – 39.9 | **Obese Class II** | 🔴 Red | Clinical consultation recommended for metabolic screening. |
| 40.0 and above | **Obese Class III** | 🔴 Red | Seek medical evaluation from an RHU doctor promptly. |

---

### Blood Pressure (BP)
*Measured in millimeters of mercury (Systolic / Diastolic mmHg)*

| Systolic (top) | Diastolic (bottom) | Classification | Color | Recommendation |
|---|---|---|---|---|
| Less than 120 | **and** Less than 80 | **Normal** | 🟢 Green | Healthy reading. Maintain low sodium diet and regular exercise. |
| 120 – 129 | **and** Less than 80 | **Elevated** | 🟡 Yellow | Watch sodium intake; stay physically active and re-test weekly. |
| 130 – 139 | **or** 80 – 89 | **Stage 1 Hypertension** | 🟡 Yellow | Reduce salt, manage stress, exercise, and monitor regularly. |
| 140 – 180 | **or** 90 – 120 | **Stage 2 Hypertension** | 🔴 Red | Consult a doctor for diagnostic confirmation and management. |
| Higher than 180 | **or** Higher than 120 | **Hypertensive Crisis** | 🔴 Red | **Seek immediate medical attention** at the nearest clinic/ER. |

---

### Body Temperature
*Forehead surface reading in degrees Celsius (°C)*

| Temperature Range | Classification | Color | Recommendation |
|---|---|---|---|
| Below 35.0 °C | **Hypothermia** | 🔴 Red | Keep warm with blankets; seek immediate medical attention. |
| 35.0 °C – 36.4 °C | **Below Normal** | 🟡 Yellow | Rest in a warm room and drink warm fluids. |
| 36.5 °C – 37.5 °C | **Normal** | 🟢 Green | Healthy body temperature. |
| 37.6 °C – 38.0 °C | **Low Fever** | 🟡 Yellow | Rest, drink plenty of water/electrolytes, monitor every 4 hours. |
| 38.1 °C – 39.0 °C | **Moderate Fever** | 🔴 Red | Rest, hydrate, apply cold compresses; consult a health worker. |
| Above 39.0 °C | **High Fever** | 🔴 Red | Seek prompt medical evaluation and fever management. |

---

### Heart Rate (Pulse)
*Measured in beats per minute (bpm) at rest*

| Resting Heart Rate | Classification | Color | Recommendation |
|---|---|---|---|
| Below 60 bpm | **Bradycardia (Slow)** | 🟡 Yellow | Normal in well-trained athletes; consult doctor if feeling dizzy or faint. |
| 60 – 100 bpm | **Normal** | 🟢 Green | Normal resting heart rate. |
| Above 100 bpm | **Tachycardia (Fast)** | 🔴 Red | Rest for 5 minutes and re-test. If persistent, notify a health worker. |

---

### Blood Oxygen Saturation (SpO₂)
*Percentage of oxygen-carrying hemoglobin in the blood (%)*

| SpO₂ Reading | Classification | Color | Recommendation |
|---|---|---|---|
| 95% – 100% | **Normal** | 🟢 Green | Healthy blood oxygen level. |
| 90% – 94% | **Mild Low** | 🟡 Yellow | Take deep breaths, sit upright, and re-test in 2 minutes. |
| 80% – 89% | **Moderate Low** | 🔴 Red | Consult a Barangay Health Worker promptly. |
| Below 80% | **Severe Low** | 🔴 Red | **Seek urgent medical oxygen support immediately.** |

---

### Overall Health Status
The kiosk aggregates your individual vitals into a quick assessment summary:
- **Good (🟢)**: All captured vital signs are in the Normal range.
- **Fair (🟡)**: One or more readings are in the Caution / Elevated range.
- **Needs Attention (🔴)**: One or more readings are in the Red alert range. Consult your health center staff.

### Important Clinical Disclaimer
> [!IMPORTANT]
> **Not a Substitute for Professional Medical Diagnosis**
> The Smart Barangay Health Monitoring Kiosk is designed for general wellness screening, routine monitoring, and health education. It is not an automated medical diagnostic tool. If you experience chest pain, severe shortness of breath, sudden numbness, severe dizziness, or high fever, do not rely solely on kiosk readings — consult a qualified healthcare professional immediately.

---

## 7. Citizen Accounts & Data Privacy

### Creating an Account (3 Easy Steps)
Creating an account lets you track your health over time and view trend charts.
1. Tap **"Create Account"** *(Gumawa ng Account)* on the welcome screen.
2. **Step 1 of 3 (Username)**: Enter your desired username (at least 3 characters) and tap **Continue**.
3. **Step 2 of 3 (Password)**: Create a password (at least 8 characters) and confirm it.
4. **Step 3 of 3 (Profile)**: Enter your full name, birthdate (Day, Month, Year), and gender.
5. Tap **Create Account**. Your account is created immediately!

### Logging In & Logging Out
- Tap **Log In**, type your username and password on the virtual touchscreen keyboard, and tap **Log In**.
- When you are finished, tap **Logout** *(Mag-log Out)*.
- **Auto-Logout Security**: If left unattended, the kiosk automatically logs out after 90 seconds of inactivity to protect your personal privacy.

### Managing BHW Consent
Under Republic Act No. 10173 (Philippine Data Privacy Act of 2012):
- Your health data belongs to **you**.
- By default, Barangay Health Workers **cannot** view your individual profile or health history.
- When logged in, you can toggle **"Share my health data with Barangay Health Workers"**:
  - **ON (Granted)**: BHWs can review your records, track chronic conditions (e.g. hypertension), and assist you with referrals to the Rural Health Unit (RHU).
  - **OFF (Revoked)**: BHWs can no longer access your individual records.
- Every consent change is recorded in an immutable audit trail.

### Using the Citizen Web Portal
Citizens can also access their health history on their smartphones or home computers:
1. Open the barangay health center web link (e.g., `http://barangay-health.local:5000/citizen`).
2. Log in with your kiosk username and password.
3. View your interactive trend charts (weight, BMI, blood pressure) and update your profile or consent settings anytime.

---

## 8. Barangay Health Worker (BHW) & Operator Manual

### Daily Opening & Startup
1. **Power Check**: Ensure the Raspberry Pi power adapter (5V/3A USB-C) is plugged into a surge-protected outlet or UPS.
2. **Booting**: Turn on the kiosk power switch. The system will boot Raspberry Pi OS and automatically launch the Kiosk GUI.
3. **Boot Diagnostics**: The kiosk automatically probes all 5 hardware sensors on startup.
   - If all sensors pass: The welcome screen loads normally.
   - If a sensor is disconnected: The kiosk displays a notification banner and disables only that sensor, keeping the rest of the kiosk operational.
4. **Paperwork / Station Prep**:
   - Ensure the blood pressure cuff is clean, unknotted, and placed beside the camera mount.
   - Ensure the pulse oximeter clip cable is tangle-free.

### Hygiene & Disinfection Guidelines
To prevent cross-contamination between patients:
- **Finger Clip**: Wipe the inside silicone pads of the pulse oximeter with a **70% isopropyl alcohol wipe** after each citizen. Allow to air-dry for 15 seconds.
- **Scale Base**: Wipe the platform with a mild disinfectant wipe at least twice daily or if visibly soiled.
- **BP Arm Cuff**: Disinfect the nylon cuff surface using disinfectant spray/wipe. Do not submerge cuff in liquids.
- **Touchscreen**: Clean with a microfiber cloth lightly dampened with 70% alcohol. Never spray liquid directly onto the screen.
- Provide a hand sanitizer dispenser beside the kiosk for citizens to use before and after checking.

### Assisting Seniors and PWDs
- **Wheelchair Access**: For citizens in wheelchairs, help them transfer safely to the scale if able, or measure blood pressure, pulse, SpO₂, and temperature while seated.
- **Hearing / Vision Support**: Guide elders through the screen prompts verbally. The kiosk interface uses high-contrast text and simple icons.

### Data Synchronization & Offline Storage
- **Offline-First Resilience**: If the health center internet or local Wi-Fi goes down, the kiosk continues operating normally. All records are stored securely in local SQLite storage.
- **Automatic Sync**: As soon as internet connectivity is restored, the kiosk automatically transmits queued records to the cloud/server platform.

### Technician & Calibration Access (⚙)
- Located at the bottom-left corner of the Welcome Screen is a small **⚙ (Gear)** button.
- Tap **⚙** and enter the security PIN (Default: `1234`).
- **Available Tools**:
  - **Check Sensors**: Tests I2C bus, GPIO lines, camera feed, and HX711 communication in real time.
  - **Calibration Wizards**: Guided wizards for Weight (tare zeroing + 2 test weights), Height, Temperature (1-point offset or 2-point fit), and Pulse LED current.
  - **Calibration History & Validation**: Review past calibration runs or test against a reference mercury sphygmomanometer / digital thermometer.
- Refer to `docs/calibration_manual.md` for technical sensor calibration steps.

---

## 9. Troubleshooting Guide

| Issue / Message | Probable Cause | Corrective Action |
|---|---|---|
| **"No finger" / "Weak signal"** | Finger not inserted deeply enough, or cold hands. | Slide finger completely into clip until it touches end. Rub hands to warm them up. |
| **"Motion - hold still"** | Citizen moved, spoke, or gestured during reading. | Keep hand flat on console and rest quietly for 15 seconds. |
| **"Scale not calibrated - ask health worker"** | Scale zero-point drifted or load cell wire loose. | Have BHW enter calibration menu (⚙) and perform **Zero Scale**. |
| **"Both feet on the scale, stand still"** | Citizen shifted weight or leaned against the kiosk wall. | Stand centered on scale with feet shoulder-width apart; do not lean. |
| **"Move monitor until all 3 rows fit"** | BP display is outside camera view or angled away. | Hold BP monitor straight facing the camera lens until 3 green boxes appear. |
| **BP reading shows "No reading"** | Cuff placed incorrectly or camera glare from sunlight. | Re-seat cuff snugly; shield monitor from direct overhead sun glare. |
| **Height reads 0 or abnormal** | User standing off-center or bulky hat worn. | Stand directly under ultrasonic cone; remove hats and hair buns. |
| **Touchscreen unresponsive** | Screen locked or dirty touch glass. | Clean glass with dry microfiber; check USB touchscreen cable. |
| **Kiosk displays "SIMULATION"** | System is in developer simulation mode. | Set `SIMULATE_SENSORS=0` in `.env` file on Raspberry Pi and restart. |

---

## 10. Frequently Asked Questions (FAQ)

**Q1: Do I need to pay or create an account to use the kiosk?**  
*A: No. The kiosk is completely free for barangay residents. You can tap "Start Health Check" to take an anonymous test in Guest Mode in under 2 minutes.*

**Q2: Can Barangay Health Workers see my results?**  
*A: Only if you create an account AND choose to turn ON "Share my health data with Barangay Health Workers". Guest readings are anonymous and cannot be traced to your name.*

**Q3: How long does a full checkup take?**  
*A: A full automatic checkup (pulse, SpO₂, temperature, weight, height, and blood pressure) takes about **90 to 120 seconds**.*

**Q4: Can children use the kiosk?**  
*A: The kiosk is calibrated for individuals weighing between 20 kg and 300 kg, and height between 80 cm and 220 cm. Young children should be assisted by a parent or BHW.*

**Q5: What should I do if my blood pressure or temperature is in the RED zone?**  
*A: Rest quietly for 5 minutes and take a second test. If your reading remains in the red alert zone, inform the attending Barangay Health Worker or visit the Rural Health Unit (RHU) for evaluation.*

---

*Smart Barangay Health Monitoring Kiosk Project — Developed for Barangay Health Centers.*  
*Documentation Version: 2.0 | Reference: Republic Act No. 10173 (Data Privacy Act of 2012)*

# Smart Barangay Health Monitoring Kiosk
## Project README for AI Code Generation

---

## 📋 Project Overview

**Project Title:** Smart Barangay Health Monitoring Kiosk for Basic Vital Signs Assessment and BMI Computation

**Project Type:** Capstone Project - Bachelor of Science in Information Technology

**Description:** An integrated digital health platform consisting of a physical kiosk with sensors and a web-based dashboard. The system allows citizens to self-monitor their vital signs while providing Barangay Health Workers (BHWs) with aggregated community health data for evidence-based planning.

---

## 🏗️ System Architecture

### Hardware Components

| Component | Quantity | Purpose |
|-----------|----------|---------|
| Raspberry Pi 4 (2GB RAM) | 1 | Main controller |
| 7-inch Touchscreen Display | 1 | User interface |
| HC-SR04 Ultrasonic Sensor | 1 | Height measurement |
| 4x 50kg Load Cells + HX711 | 1 set | Weight measurement |
| MLX90614 Infrared Thermometer | 1 | Non-contact temperature |
| MAX30102 Pulse Oximeter | 1 | SpO2 and heart rate |
| Raspberry Pi Camera Module / USB Webcam | 1 | BP monitor OCR |
| USB-C Power Supply (5V/3A) | 1 | Power |
| UPS HAT (optional) | 1 | Graceful shutdown |
| MicroSD Card (32GB, A2-rated) | 1 | Storage |

### Software Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    USER INTERFACE LAYER                 │
├───────────────┬───────────────────┬─────────────────────┤
│  Kiosk GUI    │  Citizen Portal   │  BHW Dashboard      │
│  (Python/     │  (HTML/CSS/JS)    │  (HTML/CSS/JS)      │
│  CustomTkinter)│                   │                     │
├───────────────┴───────────────────┴─────────────────────┤
│                  BACKEND API LAYER                      │
│              (Python Flask RESTful API)                 │
├─────────────────────────────────────────────────────────┤
│                  DATA STORAGE LAYER                     │
├───────────────┬───────────────────┬─────────────────────┤
│  Local        │   Cloud          │   Audit Trail       │
│  (SQLite)     │   (MySQL)        │   (Append-only)     │
└───────────────┴───────────────────┴─────────────────────┘
```

---

## 📁 Project Directory Structure

```
kiosk_project/
├── main.py                     # Main kiosk GUI application
├── sensor_manager.py           # All sensor reading functions
├── database_manager.py         # SQLite local database operations
├── api_client.py               # Cloud API communication
├── ocr_processor.py            # BP monitor OCR processing
├── config.py                   # Configuration settings
├── launcher.sh                 # Auto-start script
├── requirements.txt            # Python dependencies
├── venv/                       # Python virtual environment
├── assets/                     # Images, fonts, etc.
│   ├── logo.png
│   └── icons/
├── docs/                       # Documentation
│   ├── user_manual.md
│   └── api_reference.md
└── tests/                      # Test scripts
    ├── test_sensors.py
    ├── test_gui.py
    └── test_api.py
```

---

## 🐍 Python Dependencies (requirements.txt)

```
# Core GUI
customtkinter==5.2.2
tkinter

# Hardware Interface
RPi.GPIO==0.7.1
smbus2==0.4.3
adafruit-circuitpython-mlx90614  # Alternative MLX90614 library

# Image Processing & OCR
opencv-python==4.8.1.78
pillow==10.1.0
pytesseract==0.3.10

# API & Networking
flask==3.0.0
flask-cors==4.0.0
requests==2.31.0

# Database
sqlalchemy==2.0.23
mysql-connector-python==8.1.0

# Security
bcrypt==4.0.1
PyJWT==2.8.0
python-dotenv==1.0.0

# Utilities
python-dateutil==2.8.2
```

---

## 🔧 Configuration (config.py)

```python
# config.py
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Database
    DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///kiosk_data.db')
    
    # API Settings
    API_BASE_URL = os.getenv('API_BASE_URL', 'https://your-api-domain.com')
    API_KEY = os.getenv('API_KEY', 'your-secret-key')
    
    # Sensor Settings
    WEIGHT_CALIBRATION = float(os.getenv('WEIGHT_CALIBRATION', '1.0'))
    HEIGHT_OFFSET = float(os.getenv('HEIGHT_OFFSET', '0.0'))
    TEMPERATURE_OFFSET = float(os.getenv('TEMPERATURE_OFFSET', '0.0'))
    
    # OCR Settings
    OCR_CONFIDENCE_THRESHOLD = 60
    CAMERA_RESOLUTION = (640, 480)
    
    # Security
    JWT_SECRET = os.getenv('JWT_SECRET', 'your-jwt-secret')
    JWT_EXPIRATION_HOURS = 24
    
    # Offline Sync
    SYNC_INTERVAL_SECONDS = 60
    MAX_RETRY_ATTEMPTS = 5
    
    # Display
    SCREEN_WIDTH = 800
    SCREEN_HEIGHT = 480
    FONT_SIZE_LARGE = 32
    FONT_SIZE_MEDIUM = 24
    FONT_SIZE_SMALL = 18
```

---

## 🗄️ Database Schema

### SQLite / MySQL Tables

```sql
-- 1. Users Table
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    birthdate DATE NOT NULL,
    gender ENUM('male', 'female', 'other') NOT NULL,
    role ENUM('citizen', 'bhw', 'admin') DEFAULT 'citizen',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_login DATETIME,
    INDEX idx_username (username)
);

-- 2. Health Logs Table
CREATE TABLE health_logs (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    weight DECIMAL(5,2),
    height DECIMAL(5,2),
    bmi DECIMAL(4,1),
    temperature DECIMAL(4,1),
    pulse_rate INTEGER,
    spo2 INTEGER,
    systolic_bp INTEGER,
    diastolic_bp INTEGER,
    source ENUM('kiosk', 'manual') DEFAULT 'kiosk',
    synced BOOLEAN DEFAULT FALSE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_timestamp (user_id, timestamp),
    INDEX idx_synced (synced)
);

-- 3. Consent Audit Table
CREATE TABLE consent_audit (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    consent_granted BOOLEAN NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    ip_address VARCHAR(45),
    user_agent VARCHAR(255),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_consent (user_id, timestamp)
);

-- 4. Access Audit Trail Table
CREATE TABLE access_audit_trail (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    bhw_user_id INTEGER NOT NULL,
    citizen_id INTEGER NOT NULL,
    access_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    action_type VARCHAR(50) NOT NULL,
    ip_address VARCHAR(45),
    FOREIGN KEY (bhw_user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (citizen_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_bhw_access (bhw_user_id, access_timestamp)
);

-- 5. Kiosk Sessions Table
CREATE TABLE kiosk_sessions (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    user_id INTEGER NOT NULL,
    start_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    end_time DATETIME,
    measurements_taken INTEGER DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_session_user (user_id, start_time)
);
```

---

## 🔌 Sensor Wiring

The full schematic, pin map, relay button wiring and troubleshooting are in
**[docs/wiring.md](docs/wiring.md)**. Quick reference:

| Device | BCM | Physical pin |
|---|---|---|
| HC-SR04 TRIG / ECHO | 14 / 15 | 8 / 10 (ECHO via 1kΩ/2kΩ divider) |
| HX711 DT / SCK | 5 / 6 | 29 / 31 |
| MLX90614 + MAX30102 SDA / SCL | 2 / 3 | 3 / 5 |
| BP Start relay IN | 23 | 16 (active-low, 5 s) |
| BP camera | - | USB webcam |

Check the rig with `SIMULATE_SENSORS=0 ./venv/bin/python sensor_manager.py --check`.

---

## 📝 Core Code Structure

### 1. main.py - Main Kiosk GUI Application

```python
# main.py
import customtkinter as ctk
from sensor_manager import SensorManager
from database_manager import DatabaseManager
from api_client import APIClient
from ocr_processor import OCRProcessor
import threading

class KioskApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        # Initialize components
        self.sensor_manager = SensorManager()
        self.db_manager = DatabaseManager()
        self.api_client = APIClient()
        self.ocr_processor = OCRProcessor()
        
        # Current user session
        self.current_user = None
        self.current_measurements = {}
        
        # Configure main window
        self.title("Smart Barangay Health Kiosk")
        self.geometry("800x480")
        self.resizable(False, False)
        
        # Set theme
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        
        # Create main frame
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Show welcome screen
        self.show_welcome_screen()
    
    def clear_frame(self):
        """Clear all widgets from the main frame."""
        for widget in self.main_frame.winfo_children():
            widget.destroy()
    
    def show_welcome_screen(self):
        """Display welcome/login/register screen."""
        self.clear_frame()
        
        # Title
        title = ctk.CTkLabel(
            self.main_frame,
            text="🏥 Smart Barangay Health Kiosk",
            font=ctk.CTkFont(size=32, weight="bold")
        )
        title.pack(pady=40)
        
        # Login Button
        login_btn = ctk.CTkButton(
            self.main_frame,
            text="Login",
            font=ctk.CTkFont(size=24),
            height=60,
            command=self.show_login_screen
        )
        login_btn.pack(pady=10, padx=50, fill="x")
        
        # Register Button
        register_btn = ctk.CTkButton(
            self.main_frame,
            text="Register",
            font=ctk.CTkFont(size=24),
            height=60,
            command=self.show_register_screen
        )
        register_btn.pack(pady=10, padx=50, fill="x")
    
    def show_login_screen(self):
        """Display login screen."""
        self.clear_frame()
        
        # Title
        title = ctk.CTkLabel(
            self.main_frame,
            text="Login",
            font=ctk.CTkFont(size=28, weight="bold")
        )
        title.pack(pady=30)
        
        # Username
        username_label = ctk.CTkLabel(
            self.main_frame,
            text="Username:",
            font=ctk.CTkFont(size=20)
        )
        username_label.pack(pady=(20, 5))
        username_entry = ctk.CTkEntry(
            self.main_frame,
            font=ctk.CTkFont(size=18),
            height=40,
            width=300
        )
        username_entry.pack()
        
        # Password
        password_label = ctk.CTkLabel(
            self.main_frame,
            text="Password:",
            font=ctk.CTkFont(size=20)
        )
        password_label.pack(pady=(10, 5))
        password_entry = ctk.CTkEntry(
            self.main_frame,
            font=ctk.CTkFont(size=18),
            height=40,
            width=300,
            show="*"
        )
        password_entry.pack()
        
        # Login Button
        def handle_login():
            username = username_entry.get()
            password = password_entry.get()
            user = self.db_manager.authenticate_user(username, password)
            if user:
                self.current_user = user
                self.show_measurement_screen()
            else:
                self.show_message("Login Failed", "Invalid username or password")
        
        login_btn = ctk.CTkButton(
            self.main_frame,
            text="Login",
            font=ctk.CTkFont(size=20),
            height=50,
            command=handle_login
        )
        login_btn.pack(pady=20)
        
        # Back button
        back_btn = ctk.CTkButton(
            self.main_frame,
            text="← Back",
            font=ctk.CTkFont(size=16),
            width=100,
            command=self.show_welcome_screen
        )
        back_btn.pack(pady=5)
    
    def show_register_screen(self):
        """Display registration screen."""
        self.clear_frame()
        
        # Title
        title = ctk.CTkLabel(
            self.main_frame,
            text="Register",
            font=ctk.CTkFont(size=28, weight="bold")
        )
        title.pack(pady=20)
        
        # Form fields (full_name, birthdate, gender, username, password, confirm)
        # ... (similar structure to login)
        pass
    
    def show_measurement_screen(self):
        """Display measurement guide screen."""
        self.clear_frame()
        
        # Title
        title = ctk.CTkLabel(
            self.main_frame,
            text="Health Measurement",
            font=ctk.CTkFont(size=28, weight="bold")
        )
        title.pack(pady=20)
        
        # Step-by-step instructions
        steps = [
            "1. Please step on the weighing scale",
            "2. Place your finger on the pulse oximeter",
            "3. Look at the camera (temperature)",
            "4. Place BP monitor in the camera view and press Start"
        ]
        
        self.step_label = ctk.CTkLabel(
            self.main_frame,
            text=steps[0],
            font=ctk.CTkFont(size=24)
        )
        self.step_label.pack(pady=20)
        
        # Progress indicator
        self.progress_var = ctk.IntVar(value=0)
        progress_bar = ctk.CTkProgressBar(
            self.main_frame,
            variable=self.progress_var,
            width=400
        )
        progress_bar.pack(pady=10)
        progress_bar.set(0.0)
        
        # Start Measurement Button
        self.measure_btn = ctk.CTkButton(
            self.main_frame,
            text="Start Measurement",
            font=ctk.CTkFont(size=20),
            height=50,
            command=self.start_measurement
        )
        self.measure_btn.pack(pady=20)
        
        # Logout Button
        logout_btn = ctk.CTkButton(
            self.main_frame,
            text="Logout",
            font=ctk.CTkFont(size=16),
            width=100,
            command=self.logout
        )
        logout_btn.pack(pady=5)
    
    def start_measurement(self):
        """Start the measurement sequence."""
        self.measure_btn.configure(state="disabled", text="Measuring...")
        
        # Run measurement in background thread
        threading.Thread(target=self.perform_measurements, daemon=True).start()
    
    def perform_measurements(self):
        """Perform all sensor measurements."""
        # Step 1: Weight
        self.update_status("Measuring weight...")
        weight = self.sensor_manager.read_weight()
        
        # Step 2: Height
        self.update_status("Measuring height...")
        height = self.sensor_manager.read_height()
        
        # Step 3: BMI
        bmi = self.calculate_bmi(weight, height)
        
        # Step 4: Temperature
        self.update_status("Measuring temperature...")
        temperature = self.sensor_manager.read_temperature()
        
        # Step 5: Pulse & SpO2
        self.update_status("Measuring pulse and SpO2...")
        pulse, spo2 = self.sensor_manager.read_pulse_oximeter()
        
        # Step 6: Blood Pressure (OCR)
        self.update_status("Reading blood pressure...")
        bp = self.ocr_processor.read_bp()
        
        # Store measurements
        self.current_measurements = {
            'weight': weight,
            'height': height,
            'bmi': bmi,
            'temperature': temperature,
            'pulse_rate': pulse,
            'spo2': spo2,
            'systolic_bp': bp.get('systolic'),
            'diastolic_bp': bp.get('diastolic')
        }
        
        # Show results
        self.show_results_screen()
    
    def show_results_screen(self):
        """Display measurement results."""
        self.clear_frame()
        
        # Title
        title = ctk.CTkLabel(
            self.main_frame,
            text="Your Health Results",
            font=ctk.CTkFont(size=28, weight="bold")
        )
        title.pack(pady=20)
        
        # Display all measurements with large font
        measurements = self.current_measurements
        results_text = f"""
        Height:   {measurements.get('height', 0):.1f} cm
        Weight:   {measurements.get('weight', 0):.1f} kg
        BMI:      {measurements.get('bmi', 0):.1f}
        Temp:     {measurements.get('temperature', 0):.1f} °C
        HR:       {measurements.get('pulse_rate', 0)} bpm
        SpO2:     {measurements.get('spo2', 0)} %
        BP:       {measurements.get('systolic_bp', 0)}/{measurements.get('diastolic_bp', 0)} mmHg
        """
        
        results_label = ctk.CTkLabel(
            self.main_frame,
            text=results_text,
            font=ctk.CTkFont(size=20),
            justify="left"
        )
        results_label.pack(pady=20)
        
        # Save Button
        save_btn = ctk.CTkButton(
            self.main_frame,
            text="Save to Account",
            font=ctk.CTkFont(size=20),
            height=50,
            command=self.save_measurements
        )
        save_btn.pack(pady=10)
        
        # New Measurement Button
        new_btn = ctk.CTkButton(
            self.main_frame,
            text="New Measurement",
            font=ctk.CTkFont(size=18),
            height=40,
            command=self.show_measurement_screen
        )
        new_btn.pack(pady=5)
    
    def save_measurements(self):
        """Save measurements to local database and sync to cloud."""
        if self.current_user:
            self.db_manager.save_health_log(
                user_id=self.current_user['id'],
                **self.current_measurements
            )
            self.show_message("Saved", "Your health data has been saved!")
    
    def logout(self):
        """Logout current user."""
        self.current_user = None
        self.current_measurements = {}
        self.show_welcome_screen()
```

### 2. sensor_manager.py

```python
# sensor_manager.py
import time
import RPi.GPIO as GPIO
import smbus2
import board
import adafruit_mlx90614

class SensorManager:
    def __init__(self):
        # GPIO setup
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        
        # HC-SR04 Ultrasonic setup
        self.TRIG = 14
        self.ECHO = 15
        GPIO.setup(self.TRIG, GPIO.OUT)
        GPIO.setup(self.ECHO, GPIO.IN)
        
        # HX711 setup will go here
        # MLX90614 setup
        self.i2c = board.I2C()
        self.mlx = adafruit_mlx90614.MLX90614(self.i2c)
        
        # MAX30102 setup will go here
        # Initialize sensors
        self._init_hx711()
        self._init_max30102()
    
    def _init_hx711(self):
        # HX711 initialization code
        pass
    
    def _init_max30102(self):
        # MAX30102 initialization code
        pass
    
    def read_weight(self):
        """Read weight from HX711 load cell."""
        # Implement HX711 reading logic
        # Return weight in kilograms
        return 65.5  # Placeholder
    
    def read_height(self):
        """Read height from HC-SR04 ultrasonic sensor."""
        # Trigger the sensor
        GPIO.output(self.TRIG, False)
        time.sleep(0.2)
        
        GPIO.output(self.TRIG, True)
        time.sleep(0.00001)
        GPIO.output(self.TRIG, False)
        
        # Read echo time
        while GPIO.input(self.ECHO) == 0:
            pulse_start = time.time()
        
        while GPIO.input(self.ECHO) == 1:
            pulse_end = time.time()
        
        pulse_duration = pulse_end - pulse_start
        
        # Calculate distance (speed of sound = 343 m/s)
        distance = pulse_duration * 17150
        distance = round(distance, 2)
        
        # Assuming sensor is mounted at 225cm from floor
        height_cm = 225 - distance
        return max(0, height_cm)  # Ensure non-negative
    
    def read_temperature(self):
        """Read temperature from MLX90614."""
        try:
            temp_c = self.mlx.object_temperature
            return round(temp_c, 1)
        except:
            return None  # no reading when the sensor fails
    
    def read_pulse_oximeter(self):
        """Read pulse rate and SpO2 from MAX30102."""
        # Implement MAX30102 reading logic
        # Return (pulse_rate, spo2)
        return (None, None)  # no driver yet: never invent a reading
```

### 3. database_manager.py

```python
# database_manager.py
import sqlite3
import bcrypt
from datetime import datetime

class DatabaseManager:
    def __init__(self, db_path='kiosk_data.db'):
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        """Initialize SQLite database tables."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Create users table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                birthdate TEXT NOT NULL,
                gender TEXT NOT NULL,
                role TEXT DEFAULT 'citizen',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Create health_logs table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS health_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                weight REAL,
                height REAL,
                bmi REAL,
                temperature REAL,
                pulse_rate INTEGER,
                spo2 INTEGER,
                systolic_bp INTEGER,
                diastolic_bp INTEGER,
                synced INTEGER DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')
        
        # Create consent_audit table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS consent_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                consent_granted INTEGER NOT NULL,
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                ip_address TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')
        
        # Create access_audit_trail table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS access_audit_trail (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bhw_user_id INTEGER NOT NULL,
                citizen_id INTEGER NOT NULL,
                access_timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                action_type TEXT NOT NULL,
                FOREIGN KEY (bhw_user_id) REFERENCES users(id),
                FOREIGN KEY (citizen_id) REFERENCES users(id)
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def register_user(self, username, password, full_name, birthdate, gender):
        """Register a new user."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Hash password
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        try:
            cursor.execute('''
                INSERT INTO users (username, password_hash, full_name, birthdate, gender)
                VALUES (?, ?, ?, ?, ?)
            ''', (username, password_hash, full_name, birthdate, gender))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()
    
    def authenticate_user(self, username, password):
        """Authenticate user and return user data."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        conn.close()
        
        if user and bcrypt.checkpw(password.encode('utf-8'), user['password_hash']):
            return dict(user)
        return None
    
    def save_health_log(self, user_id, **kwargs):
        """Save health measurement to database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO health_logs (
                user_id, weight, height, bmi, temperature,
                pulse_rate, spo2, systolic_bp, diastolic_bp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            user_id,
            kwargs.get('weight'),
            kwargs.get('height'),
            kwargs.get('bmi'),
            kwargs.get('temperature'),
            kwargs.get('pulse_rate'),
            kwargs.get('spo2'),
            kwargs.get('systolic_bp'),
            kwargs.get('diastolic_bp')
        ))
        conn.commit()
        conn.close()
    
    def get_user_health_logs(self, user_id, limit=20):
        """Get health logs for a specific user."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM health_logs
            WHERE user_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        ''', (user_id, limit))
        
        logs = cursor.fetchall()
        conn.close()
        return [dict(log) for log in logs]
    
    def set_consent(self, user_id, granted, ip_address=None):
        """Set user consent status."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO consent_audit (user_id, consent_granted, ip_address)
            VALUES (?, ?, ?)
        ''', (user_id, 1 if granted else 0, ip_address))
        conn.commit()
        conn.close()
    
    def get_consent(self, user_id):
        """Get current consent status."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT consent_granted FROM consent_audit
            WHERE user_id = ?
            ORDER BY timestamp DESC
            LIMIT 1
        ''', (user_id,))
        result = cursor.fetchone()
        conn.close()
        
        return bool(result[0]) if result else False
```

### 4. api_client.py

```python
# api_client.py
import requests
import json
import time
from datetime import datetime

class APIClient:
    def __init__(self, base_url='https://your-api-domain.com'):
        self.base_url = base_url
        self.token = None
    
    def login(self, username, password):
        """Login to API and get JWT token."""
        try:
            response = requests.post(
                f'{self.base_url}/api/login',
                json={'username': username, 'password': password}
            )
            if response.status_code == 200:
                data = response.json()
                self.token = data.get('token')
                return True
        except:
            pass
        return False
    
    def upload_health_data(self, data):
        """Upload health data to cloud API."""
        if not self.token:
            return False
        
        try:
            headers = {'Authorization': f'Bearer {self.token}'}
            response = requests.post(
                f'{self.base_url}/api/health-data',
                json=data,
                headers=headers,
                timeout=10
            )
            return response.status_code == 200
        except:
            return False
    
    def sync_pending_data(self, db_manager):
        """Sync pending data from local database to cloud."""
        # Get unsynced logs
        conn = db_manager.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM health_logs
            WHERE synced = 0
            ORDER BY timestamp
            LIMIT 100
        ''')
        
        logs = cursor.fetchall()
        success_count = 0
        
        for log in logs:
            data = dict(log)
            if self.upload_health_data(data):
                # Mark as synced
                cursor.execute('''
                    UPDATE health_logs SET synced = 1
                    WHERE id = ?
                ''', (log['id'],))
                success_count += 1
        
        conn.commit()
        conn.close()
        return success_count
```

### 5. ocr_processor.py

```python
# ocr_processor.py
import cv2
import pytesseract
import re
import time
from PIL import Image
import numpy as np

class OCRProcessor:
    def __init__(self, camera_id=0):
        self.camera_id = camera_id
        self.cap = None
    
    def _init_camera(self):
        """Initialize camera."""
        if self.cap is None:
            self.cap = cv2.VideoCapture(self.camera_id)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        return self.cap.isOpened()
    
    def capture_image(self):
        """Capture image from camera."""
        if not self._init_camera():
            return None
        
        ret, frame = self.cap.read()
        if not ret:
            return None
        
        return frame
    
    def preprocess_image(self, image):
        """Preprocess image for OCR."""
        # Convert to grayscale
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        # Apply threshold
        _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
        
        return thresh
    
    def extract_bp_values(self, image):
        """Extract BP values from image using OCR."""
        # Preprocess image
        processed = self.preprocess_image(image)
        
        # OCR configuration
        config = '--psm 7 --oem 1 -c tessedit_char_whitelist=0123456789/'
        
        # Extract text
        text = pytesseract.image_to_string(processed, config=config)
        
        # Parse numbers
        numbers = re.findall(r'\d+', text)
        
        result = {
            'systolic': None,
            'diastolic': None,
            'pulse': None
        }
        
        if len(numbers) >= 2:
            result['systolic'] = int(numbers[0])
            result['diastolic'] = int(numbers[1])
            if len(numbers) >= 3:
                result['pulse'] = int(numbers[2])
        
        return result
    
    def read_bp(self):
        """Complete BP reading process."""
        # Show instruction to user
        print("Please position BP monitor in camera view.")
        time.sleep(2)
        
        # Capture image
        image = self.capture_image()
        if image is None:
            return {'systolic': None, 'diastolic': None, 'pulse': None}
        
        # Extract values
        return self.extract_bp_values(image)
    
    def __del__(self):
        """Cleanup camera."""
        if self.cap is not None:
            self.cap.release()
```

---

## 📦 Installation & Setup Instructions

### Step 1: Flash Raspberry Pi OS

1. Download Raspberry Pi Imager from https://www.raspberrypi.com/software/
2. Insert 32GB microSD card into computer
3. Open Raspberry Pi Imager
4. Select:
   - Device: Raspberry Pi 4
   - OS: Raspberry Pi OS (64-bit)
   - Storage: Your SD card
5. Click gear icon (⚙️) and configure:
   - Set username/password
   - Configure Wi-Fi
   - Enable SSH
6. Click Write and wait for completion

### Step 2: Boot Raspberry Pi

1. Insert SD card into Raspberry Pi
2. Connect monitor, keyboard, mouse
3. Connect power and boot
4. Login with credentials you set

### Step 3: Set Up Project

```bash
# Open Terminal

# Create project directory
mkdir ~/kiosk_project
cd ~/kiosk_project

# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Install dependencies
pip install customtkinter RPi.GPIO smbus2 opencv-python pillow pytesseract flask flask-cors requests sqlalchemy mysql-connector-python bcrypt PyJWT python-dotenv

# Save dependencies
pip freeze > requirements.txt
```

### Step 4: Create Project Files

Create all the Python files described above in the project directory.

### Step 5: Test the System

```bash
# Test GUI
python main.py

# Test individual sensors (when connected)
python -c "from sensor_manager import SensorManager; s = SensorManager(); print(s.read_height())"
```

### Step 6: Set Up Auto-Start

```bash
# Create launcher script
nano ~/kiosk_project/launcher.sh
```

Add:
```bash
#!/bin/bash
cd /home/pi/kiosk_project
source venv/bin/activate
python main.py
```

Make executable:
```bash
chmod +x ~/kiosk_project/launcher.sh
```

Add to autostart:
```bash
nano ~/.config/lxsession/LXDE-pi/autostart
```

Add line:
```
@/home/pi/kiosk_project/launcher.sh
```

---

## 🌐 Web Dashboard References

For the web dashboards (Citizen Portal and BHW Dashboard), use:

### HTML Structure Reference

```html
<!DOCTYPE html>
<html>
<head>
    <title>Smart Barangay Health Kiosk</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body>
    <!-- Header -->
    <!-- Content -->
    <!-- Footer -->
</body>
</html>
```

### CSS Framework Recommendation

- Use **Tailwind CSS** or plain CSS with responsive design
- Mobile-first approach
- Large touch targets (44px minimum)

### JavaScript Libraries

- **Chart.js** - For health data visualizations
- **Fetch API** - For backend communication
- **JWT** - For authentication

---

## 🤖 AI Generation Instructions

When generating code, please provide:

1. **Complete, working code** with all imports and dependencies
2. **Error handling** for all operations
3. **Comments** explaining key functions
4. **Security best practices** (password hashing, SQL injection prevention)
5. **Offline-first** capability (local storage before cloud sync)
6. **Consent enforcement** (check consent before displaying citizen data)
7. **Audit trail** logging for all data access

---

## 📝 Summary for AI

| Requirement | Details |
|-------------|---------|
| **Project Type** | Health monitoring kiosk with sensors and web dashboards |
| **Main Language** | Python (kiosk), HTML/CSS/JS (web) |
| **Key Libraries** | customtkinter, RPi.GPIO, smbus2, opencv-python, flask, sqlalchemy |
| **Database** | SQLite (local), MySQL (cloud) |
| **Security** | JWT, bcrypt, HTTPS, consent gates, audit trails |
| **Key Features** | User management, vital signs measurement, offline sync, role-based access |
| **Target Platform** | Raspberry Pi 4, touchscreen, web browsers |

---

**Generate complete, production-ready code for all components with proper error handling and documentation.**
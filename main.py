import os
import csv
import json
import queue
from collections import Counter
import threading
import time
import traceback
from datetime import date, datetime
import tempfile
import cv2
import customtkinter as ctk
from PIL import Image

from config import Config
from health_classifier import (assess_health, classify_bmi, classify_bp,
                               classify_pulse, classify_spo2, classify_temperature,
                               format_bp, format_value)
from sensor_manager import SensorManager, print_checks, validation_stats
from database_manager import DatabaseManager
from api_client import APIClient
from ocr_processor import OCRProcessor, camera_status
from virtual_keyboard import VirtualKeyboard, KEYBOARD_HEIGHT
from i18n import LANGUAGES, current_language, set_language, t, untranslate


# Layout is designed for a 480-tall window; scale to the kiosk panel height.
IDLE_TIMEOUT_MS = 90_000
TEXT_MUTED = "#5b5b5b"  # >= 6:1 on white; customtkinter gray60/70 are too light
DANGER = "#c62828"
SUCCESS = "#2e7d32"

# Sanity bounds, not medical ones: a value outside these is a misread (or
# nobody standing there), so it is discarded and the step is offered again.
READING_RANGES = {
    'weight': (20, 300),        # kg
    'height': (80, 220),        # cm
    'temperature': (30, 45),    # C
    'pulse_rate': (40, 140),    # bpm (sanity check: reject >=145-150+ bpm spikes)
    'spo2': (50, 100),          # %
    'systolic_bp': (60, 260),   # mmHg
    'diastolic_bp': (30, 160),
}

# Pulse reasons from sensor_manager -> the card text shown when no value came.
PULSE_REASONS = {
    'no finger': 'No finger',
    'weak signal': 'Weak signal',
    'motion': 'Motion - hold still',
    'high pulse': 'Signal noisy (high BPM) - relax finger & hold still',
    'saturated': 'Saturated - lower LED current',
    'not connected': 'Not connected',
    'unstable': 'Reading is not stable - keep still',
    'settling': 'Reading pulse... keep finger still',
    'uncalibrated': 'Calibrating signal - keep still',
    'cancelled': 'Cancelled',
}

# Temperature reasons from read_temperature_stable
TEMPERATURE_REASONS = {
    'aim forehead': 'Forehead at sensor, ~5 cm away',
    'settling': 'Measuring temperature... hold still',
    'not settled': 'Sensor did not settle - aim again and retry',
    'not connected': 'Temperature sensor not connected',
    'cancelled': 'Cancelled',
}

# Weight reasons from read_weight_stable -> the card text shown when no value came.
WEIGHT_REASONS = {
    'not connected': 'Not connected',
    'not calibrated': 'Scale not calibrated - ask a health worker',
    'not zeroed': 'Scale not calibrated - ask a health worker',
    'no weight': 'Step on the scale with both feet and stand still',
    'moving': 'Both feet on the scale, stand still and do not hold on',
}


def bad_readings(values):
    """Keys in `values` that no human body would produce."""
    bad = [key for key, (low, high) in READING_RANGES.items()
           if key in values and values[key] is not None
           and not low <= float(values[key]) <= high]
    systolic, diastolic = values.get('systolic_bp'), values.get('diastolic_bp')
    if systolic and diastolic and diastolic >= systolic:
        bad += [key for key in ('systolic_bp', 'diastolic_bp') if key not in bad]
    return bad


def parse_birthdate(day, month, year):
    """Typed DD / MM / YYYY parts -> 'YYYY-MM-DD', or None when invalid."""
    try:
        d, m, y = int(day), int(month), int(year)
        if not 1900 <= y <= date.today().year:
            return None
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def text_on(background):
    """White or near-black, whichever reads on this banner colour."""
    r, g, b = (int(background[i:i + 2], 16) for i in (1, 3, 5))
    return "#ffffff" if (0.299 * r + 0.587 * g + 0.114 * b) < 150 else "#1f1f1f"


def camera_hint(rows_found):
    """Calibration preview verdict: all three BP rows boxed means aligned."""
    if rows_found >= 3:
        return t("3 of 3 rows found - aligned"), True
    return t("{} of 3 rows found - move the monitor until all three rows fit"
             ).format(rows_found), False


OCR_REPEAT_READS = 5


def repeat_summary(values_list):
    """Repeatability of N reads of the same scene (values dicts, in order).

    `complete` counts reads with all three numbers, `stable` is how often the
    most common full triple appeared, `spans` gives each field's observed
    min-max across complete reads.
    """
    keys = ('systolic', 'diastolic', 'pulse')
    pairs = [tuple(v.get(k) for k in keys) for v in values_list]
    complete = [p for p in pairs if all(n is not None for n in p)]
    return {'n': len(pairs), 'complete': len(complete),
            'stable': max(Counter(complete).values()) if complete else 0,
            'spans': {k: ((min(p[i] for p in complete),
                           max(p[i] for p in complete)) if complete else None)
                      for i, k in enumerate(keys)}}


class KioskApp(ctk.CTk):
    def __init__(self):
        self.design_height = 480
        self.scale = Config.SCREEN_HEIGHT / self.design_height
        ctk.set_widget_scaling(self.scale)
        ctk.set_window_scaling(self.scale)

        super().__init__()

        # Components
        self.sensor_manager = SensorManager()
        self.db_manager = DatabaseManager(Config.LOCAL_DB_PATH)
        self.api_client = APIClient()
        self.ocr_processor = OCRProcessor()

        # Probe the hardware once at boot: the kiosk only offers readings it
        # can actually take, and the technician screen shows what failed.
        self.sensor_checks = []
        try:
            rows = self._run_sensor_checks()
            print(f"Sensor check ({'simulation' if Config.SIMULATE_SENSORS else 'hardware'}):")
            print_checks(rows)
        except Exception:
            traceback.print_exc()  # a broken probe must never block boot

        # Session state
        self.current_user = None
        self.current_session_id = None
        self.current_measurements = {}
        self.guest_mode = False
        self.guest_age_group = None
        self.guest_gender = None
        self.reg_data = {}
        self.assessment_mode = None   # 'auto' or 'pick', chosen after start/login
        self._auto_mode = False
        self._pick_mode = False
        self._auto_after = None       # pending auto-flow countdown

        # Measurement runs on a worker thread; it only talks to the UI through
        # this queue (Tk widgets are not thread-safe).
        self._measuring = False
        self._measure_queue = queue.Queue()
        self._measure_cancel = threading.Event()
        self._ready = threading.Event()   # set by the "I'm ready" tap
        self._tick_job = None
        self._calib_job = None            # live calibration readout
        self._cam_job = None              # camera alignment preview pump
        self._cam_stop = None             # stops the preview worker thread
        self._cam_queue = queue.Queue(maxsize=1)
        self._cam_ocr = threading.Event()  # set = Read mode (boxes), clear = video only
        self._cam_snap = threading.Event()  # calibration: take one still
        self._cam_hold = threading.Event()  # calibration: freeze on that still
        self._cam_repeat = threading.Event()  # calibration: repeatability run
        self._cam_btns = {}
        # "Looks right" gate on a BP read; the worker thread waits on it.
        self._confirm_event = threading.Event()
        self._confirm_ok = False
        self._confirm_dialog = None
        self._measure_run = None          # retry subset, None = full check
        self._current_step = None         # card on screen (cuff countdown)
        self._saving = False

        # Idle watchdog and header blocks hidden while the keyboard is up.
        self._idle_job = None
        self._chrome = []

        # Window (matches the kiosk touchscreen panel pixels)
        self.title("Smart Barangay Health Kiosk")
        # Windowed geometry requesting exactly the panel height gets clamped by
        # the window manager to 538px of 600, silently losing 62px of layout
        # space. Fullscreen is the only way to get the whole panel.
        self.attributes("-fullscreen", True)
        self.bind("<Escape>", lambda e: self.confirm_exit())

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        # Wrap main_frame in padded white so the app reads as a clean card.
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.pack(fill="both", expand=True, padx=24, pady=24)

        self.bind_all("<Key>", self._activity, add="+")

        # In-app docked keyboard (no Onboard/xdotool). It overlays the bottom
        # strip only while a form is on screen; forms hide their headers then.
        self.keyboard = VirtualKeyboard(
            self, on_activity=self._activity, on_done=self._kbd_hide,
            on_select=self._kbd_show)

        # Floating top-right button:
        # On homepage: red "✕" to exit kiosk (with confirmation).
        # On all other screens: blue "←" to safely navigate back (avoids accidental exit).
        self._back_action = None
        self.top_btn = ctk.CTkButton(
            self, text="✕", width=48, height=48, corner_radius=24,
            fg_color="#e11d48", hover_color="#be123c",
            font=ctk.CTkFont(size=20, weight="bold"),
            command=self.confirm_exit)
        self.top_btn.place(relx=1.0, x=-14, y=14, anchor="ne")

        # Language switch lives on every screen: same top-right strip as ✕,
        # outside main_frame so a screen change never destroys it.
        self._rerender = self.show_welcome_screen
        self._lang_btn = ctk.CTkButton(
            self, text="🌐", width=48, height=48, corner_radius=24,
            fg_color="transparent", hover_color="gray90",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=18),
            command=self.open_language_menu)
        self._lang_btn.place(relx=1.0, x=-14, y=70, anchor="ne")

        self._sync_running = False
        self._schedule_cloud_sync()
        self.show_welcome_screen()

    # -------------------------------------------------------------- helpers

    def _trigger_cloud_sync(self):
        """Run a non-blocking background sync of users, citizen logs, and guest logs."""
        if Config.SIMULATE_SENSORS or getattr(self, "_sync_running", False):
            return
        self._sync_running = True

        def _worker():
            try:
                # 1. Pull newly registered web citizens down to kiosk SQLite
                if hasattr(self.api_client, "pull_users"):
                    self.api_client.pull_users(self.db_manager)
                # 2. Push any local kiosk-registered citizens to the cloud
                if hasattr(self.api_client, "sync_users"):
                    self.api_client.sync_users(self.db_manager)
                # 3. Sync pending health and guest logs
                self.api_client.sync_pending_data(self.db_manager)
                self.api_client.sync_guest_data(self.db_manager)
            except Exception as e:
                print(f"[CloudSync] Sync error: {e}")
            finally:
                self._sync_running = False

        threading.Thread(target=_worker, daemon=True).start()

    def _schedule_cloud_sync(self):
        """Periodic background sync every SYNC_INTERVAL_SECONDS."""
        self._trigger_cloud_sync()
        interval_ms = int(getattr(Config, "SYNC_INTERVAL_SECONDS", 60) * 1000)
        self.after(interval_ms, self._schedule_cloud_sync)

    def _run_sensor_checks(self):
        """Live probe of every device; cached for the measurement filter."""
        rows = self.sensor_manager.check_sensors()
        rows.append(camera_status(self.ocr_processor))
        self.sensor_checks = rows
        return rows

    def clear_frame(self):
        """Clear all widgets from the main frame."""
        self._cancel_auto()
        if self._calib_job is not None:
            self.after_cancel(self._calib_job)
            self._calib_job = None
        if self._cam_job is not None:
            self.after_cancel(self._cam_job)
            self._cam_job = None
        if self._cam_stop is not None:
            self._cam_stop.set()
            self._cam_stop = None
        self._cam_snap.clear()
        self._cam_hold.clear()
        self._cam_repeat.clear()
        if self._confirm_dialog is not None:
            # Leaving the screen must not leave the measurement worker waiting.
            self._confirm_dialog.destroy()
            self._confirm_dialog = None
            self._confirm_ok = True
            self._confirm_event.set()
        self.keyboard.hide()
        for widget in self.main_frame.winfo_children():
            widget.destroy()
        self._chrome = []
        self._update_top_button(is_home=False)

    def _update_top_button(self, is_home=False):
        """Update top-right button: red ✕ on homepage, blue ← on all other screens."""
        if not hasattr(self, 'top_btn'):
            return
        if is_home:
            self.top_btn.configure(
                text="✕",
                fg_color="#e11d48",
                hover_color="#be123c",
                command=self.confirm_exit)
        else:
            self.top_btn.configure(
                text="←",
                fg_color="#007AFF",
                hover_color="#0051D5",
                command=self._nav_back)

    def _nav_back(self):
        """Safely navigate back to previous screen or welcome screen."""
        self._kbd_hide()
        if getattr(self, '_measuring', False):
            self.cancel_measurement()
            return
        if callable(getattr(self, '_back_action', None)):
            action = self._back_action
            self._back_action = None
            action()
        else:
            self.show_welcome_screen()

    # ----------------------------------------------------------- idle + chrome

    def _arm_idle(self):
        """Return to Welcome when a public session sits untouched."""
        self._cancel_idle()
        if not self._measuring:
            self._idle_job = self.after(IDLE_TIMEOUT_MS, self._on_idle)

    def _cancel_idle(self):
        if self._idle_job is not None:
            try:
                self.after_cancel(self._idle_job)
            except Exception:
                pass
            self._idle_job = None

    def _activity(self, _event=None):
        if not self._measuring:
            self._arm_idle()

    def _on_idle(self):
        self._idle_job = None
        # A modal (PIN, confirmation) owns the screen; don't pull it down.
        if self._measuring or any(isinstance(w, ctk.CTkToplevel)
                                  for w in self.winfo_children()):
            self._arm_idle()
            return
        self.logout()

    def _register_chrome(self, *frames):
        """Header/progress blocks hidden while the touch keyboard is up, so the
        action buttons stay above the docked keyboard."""
        slaves = self.main_frame.pack_slaves()
        self._chrome = []
        for frame in frames:
            info = {k: v for k, v in frame.pack_info().items() if k != "in"}
            after = next((w for w in slaves[slaves.index(frame) + 1:]
                          if w not in frames), None)
            self._chrome.append((frame, info, after))

    def _compact_layout(self, compact):
        """Hide or restore the registered chrome blocks."""
        for frame, info, after in self._chrome:
            if compact:
                if frame.winfo_manager():
                    frame.pack_forget()
            elif not frame.winfo_manager():
                if after is not None and after.winfo_manager():
                    frame.pack(**info, before=after)
                else:
                    frame.pack(**info)

    def _dialog_geometry(self, width, height):
        """Keep dialogs above the docked keyboard and horizontally centred."""
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        return f"{width}x{height}+{x}+48"

    def _confirm(self, title, text, on_yes, accept="Continue"):
        """Yes/no dialog; runs on_yes only when the user accepts."""
        dialog = ctk.CTkToplevel(self)
        dialog.title(t(title))
        dialog.geometry(self._dialog_geometry(420, 240))
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text=t(text), font=ctk.CTkFont(size=18),
                     wraplength=360).pack(pady=(26, 18))
        row = ctk.CTkFrame(dialog, fg_color="transparent")
        row.pack(pady=(0, 16))
        ctk.CTkButton(row, text=t("Cancel"), font=ctk.CTkFont(size=17),
                      height=48, width=150, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF",
                      border_width=2, border_color="#007AFF",
                      command=dialog.destroy).pack(side="left", padx=8)

        def accept_and_close():
            dialog.destroy()
            on_yes()

        ctk.CTkButton(row, text=t(accept), font=ctk.CTkFont(size=17, weight="bold"),
                      height=48, width=150, corner_radius=12,
                      command=accept_and_close).pack(side="left", padx=8)

    def _create_password_entry(self, parent, placeholder):
        wrapper = ctk.CTkFrame(parent, fg_color="transparent")
        wrapper.pack(fill="x", pady=(0, 10))
        entry = ctk.CTkEntry(wrapper, font=ctk.CTkFont(size=18), height=48,
                             placeholder_text=placeholder, show="•", corner_radius=12)
        entry.pack(side="left", fill="x", expand=True)
        self.keyboard.attach(entry, "text")

        def toggle():
            entry.configure(show="" if entry.cget("show") == "•" else "•")
            entry.focus_set()  # keep typing after revealing the password

        # Toggle button
        ctk.CTkButton(wrapper, text=t("👁"), width=40, height=48, corner_radius=12,
                      fg_color="transparent", text_color="gray60",
                      command=toggle).pack(side="right", padx=(8, 0))
        return entry

    def _create_date_fields(self, parent):
        """Typed DD / MM / YYYY boxes. Equal share so they always fit the column."""
        wrapper = ctk.CTkFrame(parent, fg_color="transparent")
        wrapper.pack(fill="x")

        entries = []
        for i, placeholder in enumerate(("DD", "MM", "YYYY")):
            entry = ctk.CTkEntry(wrapper, placeholder_text=placeholder, height=48,
                                 font=ctk.CTkFont(size=18), corner_radius=12,
                                 justify="center", width=0)
            entry.pack(side="left", expand=True, fill="x",
                       padx=(0, 8) if i < 2 else 0)
            self.keyboard.attach(entry, "int")
            entries.append(entry)
        return entries  # day, month, year

    # ------------------------------------------------------------- keyboard

    def _kbd_show(self, entry=None):
        """Dock the keyboard for a whole form and put the cursor in its first
        field. It stays up until Done or a screen change, so typing never
        depends on tapping a field (and never flaps when focus moves)."""
        self._compact_layout(True)
        # Tighter bottom margin while docked: the gap above the keyboard is
        # spent on the form instead (login needs it).
        self.main_frame.pack_configure(pady=(24, 8))
        self.keyboard.show(entry)

    def _kbd_hide(self):
        self.keyboard.hide()
        self._compact_layout(False)
        self.main_frame.pack_configure(pady=24)

    def show_message(self, title, text, on_close=None):
        """Pop-up message box; on_close runs after the user taps OK."""
        dialog = ctk.CTkToplevel(self)
        dialog.title(t(title))
        dialog.geometry(self._dialog_geometry(420, 230))
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text=t(text), font=ctk.CTkFont(size=18),
                     wraplength=360).pack(pady=(28, 16))

        def close():
            dialog.destroy()
            if on_close:
                on_close()

        ctk.CTkButton(dialog, text=t("OK"), font=ctk.CTkFont(size=17),
                      width=150, height=48, corner_radius=12,
                      command=close).pack()

    def confirm_exit(self):
        """The ✕/Escape quits the kiosk for good; make that deliberate."""
        self._confirm("Exit kiosk?", "Close the kiosk app?", self.on_close,
                      accept="Exit")

    def open_language_menu(self):
        """Pick a language; the current screen is rebuilt in it."""
        if self._measuring:
            return
        dialog = ctk.CTkToplevel(self)
        dialog.title("Language / Wika")
        dialog.geometry(self._dialog_geometry(360, 320))
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text="Language / Wika",
                     font=ctk.CTkFont(size=18, weight="bold")
                     ).pack(pady=(18, 8))
        for name in LANGUAGES:
            active = name == current_language()
            ctk.CTkButton(dialog, text=name, height=48, corner_radius=12,
                          font=ctk.CTkFont(size=17,
                                           weight="bold" if active else "normal"),
                          fg_color="#e8f0fe" if active else "transparent",
                          text_color="#0b57d0" if active else TEXT_MUTED,
                          hover_color="gray90",
                          command=lambda n=name: self._choose_language(n, dialog)
                          ).pack(fill="x", padx=24, pady=4)
        ctk.CTkButton(dialog, text="Cancel", height=44, corner_radius=12,
                      fg_color="transparent", font=ctk.CTkFont(size=15),
                      text_color=TEXT_MUTED, hover_color="gray90",
                      command=dialog.destroy).pack(pady=(6, 4))

    def _choose_language(self, name, dialog):
        dialog.destroy()
        if name == current_language():
            return
        set_language(name)
        self._rerender()

    def calculate_bmi(self, weight_kg, height_cm):
        """BMI = kg / m^2. Returns None when inputs are unusable."""
        if not weight_kg or not height_cm or height_cm <= 0:
            return None
        meters = height_cm / 100.0
        return round(weight_kg / (meters * meters), 1)

    # --------------------------------------------------------------- screens

    def show_welcome_screen(self):
        """Welcome / login / register."""
        self.clear_frame()
        self._back_action = None
        self._update_top_button(is_home=True)
        self._rerender = self.show_welcome_screen
        self._kbd_hide()

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(20, 0))

        ctk.CTkLabel(header, text=t("Health Screening"),
                     font=ctk.CTkFont(size=36, weight="bold")).pack(pady=(0, 6))
        ctk.CTkLabel(header,
                     text=("SIMULATION - readings are not real"
                           if Config.SIMULATE_SENSORS
                           else "Quick health checks for your community"),
                     font=ctk.CTkFont(size=16),
                     text_color=DANGER if Config.SIMULATE_SENSORS else TEXT_MUTED).pack()

        content = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        content.pack(fill="x", padx=50, pady=(20, 24))

        # The health check needs no account; keep it the primary action and
        # leave logging in as the optional path.
        ctk.CTkButton(content, text=t("Start Health Check"),
                      font=ctk.CTkFont(size=20, weight="bold"), height=56,
                      corner_radius=12, fg_color="#007AFF", hover_color="#0051D5",
                      command=self.start_guest
                      ).pack(fill="x")
        ctk.CTkLabel(content, text=t("No account needed - results stay anonymous"),
                     font=ctk.CTkFont(size=14), text_color=TEXT_MUTED
                     ).pack(pady=(6, 12))
        ctk.CTkButton(content, text=t("Log In"),
                      font=ctk.CTkFont(size=18, weight="bold"), height=52,
                      corner_radius=12, fg_color="transparent", text_color="#007AFF",
                      border_width=2, border_color="#007AFF", hover_color="gray95",
                      command=self.show_login_screen
                      ).pack(fill="x", pady=(0, 10))
        ctk.CTkButton(content, text=t("Create Account"),
                      font=ctk.CTkFont(size=16), height=48,
                      corner_radius=12, fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color="gray95", command=self.show_register_screen
                      ).pack(fill="x")

        # Low-prominence technician entry to calibration (PIN-gated below).
        ctk.CTkButton(self.main_frame, text=t("⚙"), width=48, height=48,
                      corner_radius=24, fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color="gray90", font=ctk.CTkFont(size=18),
                      command=self.open_calibration
                      ).place(relx=0.0, rely=1.0, x=6, y=-6, anchor="sw")

        # Discreet Data Gathering entry for research / reference device comparison
        ctk.CTkButton(self.main_frame, text="🔬 " + t("Data Gathering"), height=36,
                      corner_radius=18, fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color="gray90", font=ctk.CTkFont(size=13),
                      command=self.open_data_gathering
                      ).place(relx=1.0, rely=1.0, x=-10, y=-10, anchor="se")
        self._arm_idle()

    def start_guest(self):
        """Anonymous session: no login, no user row, guest data is aggregate-only."""
        self.current_user = None
        self.current_session_id = None
        self.guest_mode = True
        self.show_assessment_mode_screen()

    def show_login_screen(self):
        """Login form."""
        self.clear_frame()
        self._rerender = self.show_login_screen

        # Back lives top-left and is not chrome, so it stays reachable while
        # the keyboard is docked and the title block below it is hidden.
        top = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        top.pack(fill="x", padx=40, pady=(10, 0))
        ctk.CTkButton(top, text=t("← Back"), font=ctk.CTkFont(size=16), width=100,
                      height=36, corner_radius=10, fg_color="transparent",
                      text_color="#007AFF", hover_color="gray90",
                      command=self.show_welcome_screen).pack(side="left")

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(6, 4))
        ctk.CTkLabel(header, text=t("Welcome back"),
                     font=ctk.CTkFont(size=30, weight="bold")).pack(anchor="w", padx=40)
        ctk.CTkLabel(header, text=t("Log in to keep your history"),
                     font=ctk.CTkFont(size=16), text_color=TEXT_MUTED).pack(anchor="w", padx=40, pady=(2, 0))

        form = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        form.pack(fill="x", padx=40, expand=True, pady=(12, 0))

        # Side by side: stacked fields put the password box under the docked
        # keyboard, and the panel is wide enough for both.
        fields = ctk.CTkFrame(form, fg_color="transparent")
        fields.pack(fill="x")
        fields.columnconfigure((0, 1), weight=1, uniform="f")
        left = ctk.CTkFrame(fields, fg_color="transparent")
        left.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        right = ctk.CTkFrame(fields, fg_color="transparent")
        right.grid(row=0, column=1, sticky="ew", padx=(12, 0))

        ctk.CTkLabel(left, text=t("Username"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        username_entry = ctk.CTkEntry(left, font=ctk.CTkFont(size=18), height=48,
                                      placeholder_text=t("Enter username"), corner_radius=12)
        username_entry.pack(fill="x", pady=(0, 10))
        self.keyboard.attach(username_entry, "text")

        ctk.CTkLabel(right, text=t("Password"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        password_entry = self._create_password_entry(right, "Enter password")
        password_entry.bind("<Return>", lambda e: handle_login())

        error_label = ctk.CTkLabel(form, text="", font=ctk.CTkFont(size=14), text_color=DANGER)
        error_label.pack(anchor="w", pady=(0, 6))

        def handle_login():
            error_label.configure(text="")
            un = username_entry.get().strip()
            pw = password_entry.get()
            if not un or not pw:
                error_label.configure(text=t("Please enter username and password"))
                return
            user = self.db_manager.authenticate_user(un, pw)
            if not user:
                # Online fallback: check if user registered on web portal
                try:
                    cloud_user = self.api_client.fetch_user(un)
                    if cloud_user and cloud_user.get('password_hash'):
                        import bcrypt
                        pw_hash = cloud_user['password_hash']
                        if isinstance(pw_hash, str):
                            pw_hash = pw_hash.encode('utf-8')
                        elif isinstance(pw_hash, memoryview):
                            pw_hash = pw_hash.tobytes()
                        if bcrypt.checkpw(pw.encode('utf-8'), pw_hash):
                            self.db_manager.import_user(
                                username=cloud_user['username'],
                                password_hash=cloud_user['password_hash'],
                                full_name=cloud_user.get('full_name', un),
                                birthdate=cloud_user.get('birthdate', '2000-01-01'),
                                gender=cloud_user.get('gender', 'other'),
                                role=cloud_user.get('role', 'citizen'),
                                synced=1
                            )
                            user = self.db_manager.authenticate_user(cloud_user['username'], pw)
                except Exception as e:
                    print(f"[Login] Cloud fallback error: {e}")

            if user:
                self.current_user = user
                self.current_session_id = self.db_manager.create_session(user['id'])
                threading.Thread(target=lambda: self.api_client.login(un, pw), daemon=True).start()
                self._trigger_cloud_sync()
                self.show_assessment_mode_screen()
            else:
                error_label.configure(text=t("Invalid username or password"))

        ctk.CTkButton(form, text=t("Log In"), font=ctk.CTkFont(size=18, weight="bold"),
                      height=52, corner_radius=12, fg_color="#007AFF", hover_color="#0051D5",
                      command=handle_login).pack(fill="x", pady=(10, 0))

        self._register_chrome(header)
        self._kbd_show(username_entry)
        self._arm_idle()

    def show_register_screen(self):
        """Registration step 1: username."""
        self.clear_frame()
        self.reg_data = {"username": "", "password": "", "name": "", "birthdate": "", "gender": "male"}
        self._show_register_step_1()

    def _show_register_step_1(self):
        """Step 1: Choose username."""
        self.clear_frame()
        self._rerender = self._show_register_step_1

        progress = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        progress.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(progress, text=t("Step 1 of 3"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack()
        progress_bar = ctk.CTkProgressBar(progress, height=3, progress_color="#007AFF", fg_color="gray85")
        progress_bar.pack(fill="x", pady=(6, 0))
        progress_bar.set(0.33)

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(16, 4))
        ctk.CTkLabel(header, text=t("Create your account"),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text=t("Choose your username"),
                     font=ctk.CTkFont(size=16), text_color=TEXT_MUTED).pack(anchor="w", pady=(2, 0))

        form = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        form.pack(fill="x", padx=40, expand=True)

        ctk.CTkLabel(form, text=t("Username"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        username_entry = ctk.CTkEntry(form, font=ctk.CTkFont(size=18), height=48,
                                      placeholder_text=t("Enter username"), corner_radius=12)
        username_entry.pack(fill="x", pady=(0, 10))
        self.keyboard.attach(username_entry, "text")
        if self.reg_data.get("username"):
            username_entry.insert(0, self.reg_data["username"])

        error_label = ctk.CTkLabel(form, text="", font=ctk.CTkFont(size=14), text_color=DANGER)
        error_label.pack(anchor="w", pady=(0, 6))

        def handle_next():
            username = username_entry.get().strip()
            error_label.configure(text="")
            
            if not username:
                error_label.configure(text=t("Username is required"))
                return
            if len(username) < 3:
                error_label.configure(text=t("Username must be at least 3 characters"))
                return
            if self.db_manager.username_taken(username):
                error_label.configure(text=t("That username is already taken"))
                return
            
            self.reg_data["username"] = username
            self._show_register_step_2()

        btn_frame = ctk.CTkFrame(form, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(btn_frame, text=t("Continue"), font=ctk.CTkFont(size=18, weight="bold"),
                      height=52, corner_radius=12, command=handle_next
                      ).pack(fill="x", pady=(0, 10))
        ctk.CTkButton(btn_frame, text=t("Back"), font=ctk.CTkFont(size=16), 
                      height=48, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF", hover_color="gray90",
                      command=self.show_welcome_screen).pack(fill="x")

        self._register_chrome(progress, header)
        self._kbd_show(username_entry)
        self._arm_idle()

    def _show_register_step_2(self):
        """Step 2: Choose password."""
        self.clear_frame()
        self._rerender = self._show_register_step_2

        progress = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        progress.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(progress, text=t("Step 2 of 3"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack()
        progress_bar = ctk.CTkProgressBar(progress, height=3, progress_color="#007AFF", fg_color="gray85")
        progress_bar.pack(fill="x", pady=(6, 0))
        progress_bar.set(0.66)

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(16, 4))
        ctk.CTkLabel(header, text=t("Secure your account"),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text=t("Create a strong password"),
                     font=ctk.CTkFont(size=16), text_color=TEXT_MUTED).pack(anchor="w", pady=(2, 0))

        form = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        form.pack(fill="x", padx=40, expand=True)

        # Side-by-side: at 1024px wide a stacked pair blows the panel height.
        row = ctk.CTkFrame(form, fg_color="transparent")
        row.pack(fill="x", pady=(0, 6))
        row.columnconfigure((0, 1), weight=1, uniform="pw")

        left = ctk.CTkFrame(row, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right = ctk.CTkFrame(row, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        ctk.CTkLabel(left, text=t("Password"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        password_entry = self._create_password_entry(left, "Enter password")

        ctk.CTkLabel(right, text=t("Confirm Password"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        confirm_entry = self._create_password_entry(right, "Confirm password")

        if self.reg_data.get("password"):
            password_entry.insert(0, self.reg_data["password"])
            confirm_entry.insert(0, self.reg_data["password"])

        error_label = ctk.CTkLabel(form, text="", font=ctk.CTkFont(size=14), text_color=DANGER)
        error_label.pack(anchor="w", pady=(0, 6))

        def handle_next():
            password = password_entry.get()
            confirm = confirm_entry.get()
            error_label.configure(text="")
            
            if not password:
                error_label.configure(text=t("Password is required"))
                return
            if len(password) < 8:
                error_label.configure(text=t("Password must be at least 8 characters"))
                return
            if password != confirm:
                error_label.configure(text=t("Passwords do not match"))
                return
            
            self.reg_data["password"] = password
            self._show_register_step_3()

        def go_back():
            # Keep what was typed so coming forward again doesn't wipe it.
            self.reg_data["password"] = password_entry.get()
            self._show_register_step_1()

        btn_frame = ctk.CTkFrame(form, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(btn_frame, text=t("Continue"), font=ctk.CTkFont(size=18, weight="bold"),
                      height=52, corner_radius=12, command=handle_next
                      ).pack(fill="x", pady=(0, 10))
        ctk.CTkButton(btn_frame, text=t("Back"), font=ctk.CTkFont(size=16), 
                      height=48, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF", hover_color="gray90",
                      command=go_back).pack(fill="x")

        self._register_chrome(progress, header)
        self._kbd_show(password_entry)
        self._arm_idle()

    def _show_register_step_3(self):
        """Step 3: Personal info (name, birthdate, gender)."""
        self.clear_frame()
        self._rerender = self._show_register_step_3

        progress = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        progress.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(progress, text=t("Step 3 of 3"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack()
        progress_bar = ctk.CTkProgressBar(progress, height=3, progress_color="#007AFF", fg_color="gray85")
        progress_bar.pack(fill="x", pady=(6, 0))
        progress_bar.set(1.0)

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(16, 4))
        ctk.CTkLabel(header, text=t("Tell us about you"),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text=t("Complete your profile"),
                     font=ctk.CTkFont(size=16), text_color=TEXT_MUTED).pack(anchor="w", pady=(2, 0))

        form = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        form.pack(fill="x", padx=40, expand=True)

        # All three fields on one row: stacked, this screen needs 556px of a
        # 540px panel.
        row = ctk.CTkFrame(form, fg_color="transparent")
        row.pack(fill="x", pady=(0, 6))
        row.columnconfigure((0, 1, 2), weight=1, uniform="pi")

        cols = []
        for i in range(3):
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.grid(row=0, column=i, sticky="nsew",
                     padx=(0, 8) if i == 0 else ((8, 8) if i == 1 else (8, 0)))
            cols.append(col)

        ctk.CTkLabel(cols[0], text=t("Full Name"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        name_entry = ctk.CTkEntry(cols[0], font=ctk.CTkFont(size=18), height=48,
                                  placeholder_text=t("Enter full name"), corner_radius=12)
        name_entry.pack(fill="x")
        self.keyboard.attach(name_entry, "text")
        if self.reg_data.get("name"):
            name_entry.insert(0, self.reg_data["name"])

        ctk.CTkLabel(cols[1], text=t("Date of Birth"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        date_entries = self._create_date_fields(cols[1])
        if self.reg_data.get("birthdate"):
            year, month, day = self.reg_data["birthdate"].split("-")
            for entry, value in zip(date_entries, (day, month, year)):
                entry.insert(0, str(int(value)))

        ctk.CTkLabel(cols[2], text=t("Gender"), font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        gender_var = ctk.StringVar(value=self.reg_data.get("gender", "male"))
        gender_menu = ctk.CTkOptionMenu(cols[2], values=["male", "female", "other"],
                                        variable=gender_var, height=48, font=ctk.CTkFont(size=16),
                                        dropdown_font=ctk.CTkFont(size=16),
                                        corner_radius=12)
        gender_menu.pack(fill="x")

        consent_var = ctk.BooleanVar(value=self.reg_data.get("consent_granted", True))
        consent_cb = ctk.CTkCheckBox(
            form,
            text=t("Allow Barangay Health Workers to view my records for healthcare support"),
            variable=consent_var,
            font=ctk.CTkFont(size=14),
            checkbox_height=24,
            checkbox_width=24,
            corner_radius=6,
            fg_color="#007AFF"
        )
        consent_cb.pack(anchor="w", pady=(8, 4))

        error_label = ctk.CTkLabel(form, text="", font=ctk.CTkFont(size=14), text_color=DANGER)
        error_label.pack(anchor="w", pady=(0, 6))

        def handle_register():
            name = name_entry.get().strip()
            error_label.configure(text="")
            
            if not name:
                error_label.configure(text=t("Full name is required"))
                return
            
            # Typed DD / MM / YYYY -> YYYY-MM-DD; dropdowns used to guarantee this.
            birthdate = parse_birthdate(*(e.get().strip() for e in date_entries))
            if not birthdate:
                error_label.configure(text=t("Enter a valid date of birth (DD MM YYYY)"))
                return
            
            self.reg_data["name"] = name
            self.reg_data["birthdate"] = birthdate
            self.reg_data["gender"] = gender_var.get()
            self.reg_data["consent_granted"] = consent_var.get()
            
            ok = self.db_manager.register_user(
                self.reg_data["username"],
                self.reg_data["password"],
                self.reg_data["name"],
                self.reg_data["birthdate"],
                self.reg_data["gender"]
            )
            
            if ok:
                user = self.db_manager.authenticate_user(
                    self.reg_data["username"], self.reg_data["password"])
                if user:
                    c_val = consent_var.get()
                    cid = self.db_manager.set_consent(user['id'], c_val)
                    if not Config.SIMULATE_SENSORS:
                        def _sync_new_user(uid=user['id'], u_name=user['username'], u_pw=self.reg_data['password'], granted=c_val, consent_id=cid):
                            self.api_client._provision_user(self.db_manager, uid)
                            if self.api_client.set_citizen_consent(u_name, u_pw, granted=granted):
                                self.db_manager.mark_consent_synced(consent_id)
                            self._trigger_cloud_sync()
                        threading.Thread(target=_sync_new_user, daemon=True).start()
                self.show_message("Success", "Account created! Please log in.",
                                  on_close=self.show_login_screen)
            else:
                error_label.configure(text=t("Username is already taken"))

        def go_back():
            # Keep what was typed (an invalid date simply isn't kept).
            self.reg_data["name"] = name_entry.get().strip()
            self.reg_data["gender"] = gender_var.get()
            self.reg_data["consent_granted"] = consent_var.get()
            if parse_birthdate(*(e.get().strip() for e in date_entries)):
                self.reg_data["birthdate"] = parse_birthdate(
                    *(e.get().strip() for e in date_entries))
            self._show_register_step_2()

        btn_frame = ctk.CTkFrame(form, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(btn_frame, text=t("Complete Registration"), font=ctk.CTkFont(size=18, weight="bold"),
                      height=52, corner_radius=12, command=handle_register
                      ).pack(fill="x", pady=(0, 10))
        ctk.CTkButton(btn_frame, text=t("Back"), font=ctk.CTkFont(size=16), 
                      height=48, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF", hover_color="gray90",
                      command=go_back).pack(fill="x")

        self._register_chrome(progress, header)
        self._kbd_show(name_entry)
        self._arm_idle()

    def show_assessment_mode_screen(self):
        """Let the user pick hands-free or single readings, guest or logged in."""
        self.clear_frame()
        self._rerender = self.show_assessment_mode_screen
        self._kbd_hide()
        self.assessment_mode = None
        self._auto_mode = False
        self._pick_mode = False
        self._measure_run = None
        self.current_measurements = {}   # a new assessment, not the old results

        steps = self._measure_steps()
        all_steps = self._measure_steps(include_unavailable=True)
        unavailable = [s['title'] for s in all_steps if not s['available']]

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(14, 4), padx=40)
        ctk.CTkLabel(header, text=t("How would you like to check?"),
                     font=ctk.CTkFont(size=30, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header,
                     text=(t("Both options take the same readings - only the pace is different.")
                           if steps else
                           t("This kiosk cannot take a reading right now.")),
                     font=ctk.CTkFont(size=16), text_color=TEXT_MUTED,
                     wraplength=760).pack(anchor="w", pady=(2, 0))
        if unavailable:
            ctk.CTkLabel(header,
                         text=t("Not available: {} - ask a health worker to check the kiosk.")
                              .format(", ".join(t(name) for name in unavailable)),
                         font=ctk.CTkFont(size=15), text_color="#b26a00",
                         wraplength=760).pack(anchor="w")

        content = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        content.pack(expand=True, fill="both", padx=40, pady=10)
        content.columnconfigure((0, 1), weight=1, uniform="mode")

        ctk.CTkButton(content,
                      text="⚡  " + t("Automatic Check") + "\n\n" +
                           t("All readings, one after another.\nJust follow each card."),
                      font=ctk.CTkFont(size=19, weight="bold"), height=190,
                      corner_radius=16, fg_color="#007AFF", hover_color="#0051D5",
                      state="normal" if steps else "disabled",
                      command=lambda: self.show_measurement_screen(auto=True)
                      ).grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        ctk.CTkButton(content,
                      text="☑  " + t("Choose Readings") + "\n\n" +
                           t("Only the checks you want.\nTap a card to start it."),
                      font=ctk.CTkFont(size=19, weight="bold"), height=190,
                      corner_radius=16, fg_color="#e8f0fe", hover_color="#d6e4fc",
                      text_color="#0b57d0", command=self.show_reading_menu
                      ).grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=40, pady=(0, 10))
        ctk.CTkLabel(footer,
                     text=t("{} of {} readings available").format(
                         len(steps), len(all_steps)),
                     font=ctk.CTkFont(size=14),
                     text_color=TEXT_MUTED if steps else DANGER
                     ).pack(side="left")
        ctk.CTkButton(footer, text=t("Exit") if self.guest_mode else t("Logout"),
                      font=ctk.CTkFont(size=16), width=130, height=48,
                      corner_radius=12, fg_color="transparent", text_color="#007AFF",
                      hover_color="gray90", command=self.logout).pack(side="right")

        if not self.guest_mode and self.current_user:
            is_c = self.db_manager.get_consent(self.current_user['id'])
            c_text = "🛡️ " + (t("BHW Access: Granted") + " ✓" if is_c else t("BHW Access: Off") + " 🔒")
            c_fg = "#E6F4EA" if is_c else "#FEE2E2"
            c_tc = "#137333" if is_c else "#C5221F"
            def _quick_toggle_mode():
                new_val = not self.db_manager.get_consent(self.current_user['id'])
                cid = self.db_manager.set_consent(self.current_user['id'], new_val)
                def _sync(u_name=self.current_user['username'], g=new_val, cid=cid):
                    if self.api_client.set_citizen_consent(u_name, granted=g):
                        self.db_manager.mark_consent_synced(cid)
                threading.Thread(target=_sync, daemon=True).start()
                self.show_assessment_mode_screen()
            ctk.CTkButton(footer, text=c_text, font=ctk.CTkFont(size=14, weight="bold"),
                          height=44, corner_radius=10, fg_color=c_fg, text_color=c_tc,
                          hover_color="gray85", command=_quick_toggle_mode
                          ).pack(side="right", padx=(0, 14))

        self._arm_idle()

    def show_reading_menu(self):
        """Optional flow: one card per reading, tap the ones you want."""
        self.clear_frame()
        self._rerender = self.show_reading_menu
        self._kbd_hide()
        self.assessment_mode = 'pick'
        self._auto_mode = False
        self._pick_mode = True
        self._measure_run = None

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(14, 4), padx=40)
        ctk.CTkLabel(header, text=t("Choose Readings"),
                     font=ctk.CTkFont(size=30, weight="bold")).pack(anchor="w")

        m = self.current_measurements
        steps = self._measure_steps(include_unavailable=True)
        usable = sum(1 for s in steps if s['available'])
        if not usable:
            hint = t("This kiosk cannot take a reading right now - ask a health worker.")
        elif usable < len(steps):
            hint = t("Tap a card to take that reading. Grey cards are not available "
                     "on this kiosk.")
        else:
            hint = t("Tap a card to take that reading. Take one or all of them.")
        ctk.CTkLabel(header, text=hint, font=ctk.CTkFont(size=16),
                     text_color=TEXT_MUTED, wraplength=760
                     ).pack(anchor="w", pady=(2, 0))

        cols = 3 if Config.SCREEN_WIDTH > 900 else 2
        grid = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=34, pady=(6, 4))
        grid.columnconfigure(tuple(range(cols)), weight=1, uniform="read")

        for i, step in enumerate(steps):
            ok = step['available']
            done = ok and all(m.get(k) for k in step['keys'])
            if not ok:
                detail = t("Not available")
            elif done:
                detail = step['show'](m)
            else:
                detail = t("Tap to measure")
            ctk.CTkButton(
                grid, text=f"{step['icon']}  {t(step['title'])}\n{detail}",
                font=ctk.CTkFont(size=16, weight="bold"), height=120,
                corner_radius=14,
                fg_color="#e8f7ee" if done else ("gray90" if not ok else "gray95"),
                hover_color="gray85",
                text_color=SUCCESS if done else ("#8a8a8a" if not ok else "#2b2b2b"),
                state="normal" if ok else "disabled",
                command=lambda s=step: self._measure_one(s)
            ).grid(row=i // cols, column=i % cols, sticky="nsew", padx=5, pady=5)

        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=40, pady=(0, 10))
        measured = any(m.get(k) is not None for k in READING_RANGES)

        def back():
            if measured:
                self._confirm("Switch mode?",
                              "The readings you already took will be discarded.",
                              self.show_assessment_mode_screen, accept="Discard")
            else:
                self.show_assessment_mode_screen()

        ctk.CTkButton(footer, text=t("See Results"), font=ctk.CTkFont(size=18, weight="bold"),
                      height=52, corner_radius=12, fg_color="#007AFF",
                      hover_color="#0051D5", state="normal" if measured else "disabled",
                      command=self.show_results_screen
                      ).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(footer, text=t("Exit") if self.guest_mode else t("Logout"),
                      font=ctk.CTkFont(size=16), width=120, height=52,
                      corner_radius=12, fg_color="transparent", text_color="#007AFF",
                      hover_color="gray90", command=self.logout
                      ).pack(side="left", padx=(10, 0))
        ctk.CTkButton(footer, text=t("Back"), font=ctk.CTkFont(size=16), width=100,
                      height=52, corner_radius=12, fg_color="transparent",
                      text_color=TEXT_MUTED, hover_color="gray90",
                      command=back).pack(side="left", padx=(10, 0))

        if not self.guest_mode and self.current_user:
            is_c = self.db_manager.get_consent(self.current_user['id'])
            c_text = "🛡️ " + (t("BHW Access: Granted") + " ✓" if is_c else t("BHW Access: Off") + " 🔒")
            c_fg = "#E6F4EA" if is_c else "#FEE2E2"
            c_tc = "#137333" if is_c else "#C5221F"
            def _quick_toggle_reading():
                new_val = not self.db_manager.get_consent(self.current_user['id'])
                cid = self.db_manager.set_consent(self.current_user['id'], new_val)
                def _sync(u_name=self.current_user['username'], g=new_val, cid=cid):
                    if self.api_client.set_citizen_consent(u_name, granted=g):
                        self.db_manager.mark_consent_synced(cid)
                threading.Thread(target=_sync, daemon=True).start()
                self.show_reading_menu()
            ctk.CTkButton(footer, text=c_text, font=ctk.CTkFont(size=14, weight="bold"),
                          height=52, corner_radius=12, fg_color=c_fg, text_color=c_tc,
                          hover_color="gray85", command=_quick_toggle_reading
                          ).pack(side="left", padx=(10, 0))

        self._arm_idle()

    def _measure_one(self, step):
        """Open the instruction card for one chosen reading."""
        if not step.get('available'):
            return
        self.show_measurement_screen(steps=[step], pick=True)

    def show_measurement_screen(self, steps=None, auto=False, pick=False):
        """One instruction card per reading; nothing is read until the user is
        in position and taps. steps=only the failed subset (retry).
        auto=True runs every card on a countdown; pick=True returns to the menu."""
        self.clear_frame()
        self._rerender = lambda: self.show_measurement_screen(
            steps=steps, auto=auto, pick=pick)
        self._kbd_hide()
        self._measure_run = steps
        self._auto_mode = auto
        self._pick_mode = pick
        if auto:
            self.assessment_mode = 'auto'
        elif pick:
            self.assessment_mode = 'pick'
        else:
            self.assessment_mode = None

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(16, 2), padx=40)
        ctk.CTkLabel(header, text=t("Health Check"),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")

        if Config.SIMULATE_SENSORS:
            subtitle, sub_color = t("SIMULATION - readings are not real"), DANGER
        elif auto:
            subtitle, sub_color = t("Hands-free - follow each card, no tapping"), TEXT_MUTED
        elif pick:
            subtitle, sub_color = t("Take this reading when you are ready"), TEXT_MUTED
        elif steps:
            subtitle, sub_color = t("Retrying the missing readings"), TEXT_MUTED
        else:
            missing = [name for name, ok, _ in self.sensor_checks if not ok]
            if missing:
                subtitle = t("Not available: {}").format(", ".join(missing))
                sub_color = "#b26a00"
            else:
                subtitle = t("{} readings, one at a time").format(
                    len(self._measure_steps()))
                sub_color = TEXT_MUTED
        ctk.CTkLabel(header, text=subtitle, font=ctk.CTkFont(size=16),
                     text_color=sub_color).pack(anchor="w", pady=(2, 0))

        content = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        content.pack(expand=True, fill="both", padx=40, pady=6)

        card = ctk.CTkFrame(content, corner_radius=14, fg_color="gray95")
        card.pack(fill="x")
        self.card_icon = ctk.CTkLabel(card, text=t("❤️"), font=ctk.CTkFont(size=40))
        self.card_icon.pack(pady=(10, 0))
        self.card_step = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=15),
                                      text_color=TEXT_MUTED)
        self.card_step.pack(pady=(2, 0))
        self.card_how = ctk.CTkLabel(card, text=t("Tap Start when you are in position"),
                                     font=ctk.CTkFont(size=17),
                                     text_color="#2b2b2b", wraplength=600)
        self.card_how.pack(pady=(4, 0))
        self.card_result = ctk.CTkLabel(card, text="", font=ctk.CTkFont(size=18, weight="bold"))
        self.card_result.pack(pady=(6, 10))

        self.progress_var = ctk.IntVar(value=0)
        progress_bar = ctk.CTkProgressBar(content, variable=self.progress_var, height=6,
                                          progress_color="#007AFF", fg_color="gray85",
                                          corner_radius=3)
        progress_bar.pack(fill="x", pady=(10, 10))
        progress_bar.set(0.0)

        if auto:
            label = t("Starting...")
        elif pick:
            label = t("Start Reading")
        elif steps:
            label = t("Retry Missing Readings")
        else:
            label = t("Start Measurement")

        self.measure_btn = ctk.CTkButton(
            content, text=label,
            font=ctk.CTkFont(size=18, weight="bold"), height=56,
            corner_radius=12, fg_color="#007AFF", hover_color="#0051D5",
            state="disabled" if auto else "normal",
            command=self._start_from_screen)
        self.measure_btn.pack(fill="x", pady=(0, 10))

        self.exit_btn = ctk.CTkButton(content, text=t("Exit") if self.guest_mode else t("Logout"),
                                      font=ctk.CTkFont(size=16),
                                      height=48, corner_radius=12,
                                      fg_color="transparent", text_color="#007AFF",
                                      hover_color="gray90", command=self.logout)
        self.exit_btn.pack(fill="x")

        # Takes the exit button's slot while a measurement runs, so the screen
        # keeps the same height either way.
        self.cancel_btn = ctk.CTkButton(content, text=t("Cancel"),
                                        font=ctk.CTkFont(size=16),
                                        height=48, corner_radius=12,
                                        fg_color="transparent", text_color=DANGER,
                                        border_width=2, border_color=DANGER,
                                        hover_color="gray95",
                                        command=self.cancel_measurement)
        self._arm_idle()

        # Hands-free: nothing to tap, so start as soon as the card is up.
        if auto:
            self.after(150, self._start_from_screen)

    def _start_from_screen(self):
        """Start the full check, or only the readings that failed."""
        if not self.measure_btn.winfo_exists():
            return
        steps = self._measure_run
        self.start_measurement(steps, base=self.current_measurements if steps else None)

    def _show_step_card(self, index, total, step, result="", color=TEXT_MUTED):
        """Card for one reading: what to do, and what came back."""
        self.card_icon.configure(image=None, text=step['icon'])
        self.card_step.configure(text=t("Step {} of {} - {}").format(
            index, total, t(step['title'])))
        self.card_how.configure(text=t(step['how']))
        self.card_result.configure(text=result, text_color=color)

    def _live_pulse(self, payload):
        """Card text for one live oximeter evaluation."""
        pulse, spo2, reason = payload
        if reason:
            muted = reason in ('no finger', 'weak signal', 'settling', 'uncalibrated', 'cancelled')
            return (t(PULSE_REASONS.get(reason,
                                        'Place your finger fully into the hole')),
                    TEXT_MUTED if muted else DANGER)
        return (f"{format_value(pulse, 'bpm', 0)} · "
                f"{format_value(spo2, '% SpO2', 0)} - {t('hold still')}",
                TEXT_MUTED)

    def _live_weight(self, payload):
        """Card text for one live scale window."""
        kg, reason = payload
        if kg is None:
            return (t(WEIGHT_REASONS.get(
                reason, 'Step on the scale with both feet and stand still')),
                DANGER)
        return (f"{format_value(kg, 'kg')} - {t('hold still')}", TEXT_MUTED)

    def _live_temperature(self, payload):
        """Card text for live MLX90614 infrared stability monitoring."""
        temp, status = payload
        if status == 'aim forehead':
            return (t(TEMPERATURE_REASONS.get(status, 'Forehead at sensor, ~5 cm away')), DANGER)
        if status == 'settling':
            return (f"{format_value(temp, '°C')} - {t('hold still')}", TEXT_MUTED)
        if status == 'stable':
            return (f"{format_value(temp, '°C')} - {t('locked')}", SUCCESS)
        if temp is not None:
            return (f"{format_value(temp, '°C')} - {t('hold still')}", TEXT_MUTED)
        return (t(TEMPERATURE_REASONS.get(status, 'Aim forehead at sensor and hold still')), TEXT_MUTED)

    def _send_ready(self):
        """The user says they are in position: let the worker read."""
        if not self._measuring:
            return
        wear = int((self._current_step or {}).get('wear_seconds', 0))
        if wear > 0:
            self._cancel_auto()
            self.measure_btn.configure(state="normal", text=t("Start now"),
                                       command=self._begin_reading)
            self._wear_tick(wear)
            return
        self._begin_reading()

    def _wear_tick(self, remaining):
        """Cuff-on countdown; the button below starts the relay early."""
        self._auto_after = None
        if (not self._measuring or not self.card_result.winfo_exists()
                or self._measure_cancel.is_set()):
            return
        if remaining <= 0:
            self._begin_reading()
            return
        self.card_result.configure(
            text=t("Cuff on in {} s...").format(remaining), text_color=TEXT_MUTED)
        self._auto_after = self.after(1000, self._wear_tick, remaining - 1)

    def _begin_reading(self):
        """Release the worker; also skips the cuff countdown."""
        self._cancel_auto()
        if not self._measuring:
            return
        self.measure_btn.configure(state="disabled", text=t("Reading..."))
        if (self._current_step or {}).get('live'):
            # Live steps report their own progress; a timer would overwrite it.
            self.card_result.configure(text=t("Reading..."), text_color=TEXT_MUTED)
        else:
            self._start_ticker()
        self._ready.set()

    def _start_auto(self, step):
        """Auto mode: a visible countdown replaces the ready tap."""
        self._cancel_auto()
        if not self.measure_btn.winfo_exists():
            return
        remaining = int(step.get('countdown', 3))
        self.measure_btn.configure(state="disabled",
                                   text=t("Starting in {}...").format(remaining))
        self._auto_after = self.after(1000, self._auto_tick, remaining - 1)

    def _auto_tick(self, remaining):
        self._auto_after = None
        if not self._measuring or not self.measure_btn.winfo_exists():
            return
        if remaining <= 0:
            self._send_ready()
            return
        self.measure_btn.configure(text=t("Starting in {}...").format(remaining))
        self._auto_after = self.after(1000, self._auto_tick, remaining - 1)

    def _cancel_auto(self):
        if self._auto_after is not None:
            try:
                self.after_cancel(self._auto_after)
            except Exception:
                pass
            self._auto_after = None

    def _start_ticker(self):
        """A visible counter, because a BP read can take 15 seconds."""
        self._stop_ticker()
        self._tick_seconds = 0
        self._tick_job = self.after(1000, self._tick)

    def _tick(self):
        self._tick_job = None
        if not self._measuring or not self.card_result.winfo_exists():
            return
        self._tick_seconds += 1
        self.card_result.configure(
            text=t("Hold still... {} s").format(self._tick_seconds),
            text_color=TEXT_MUTED)
        self._tick_job = self.after(1000, self._tick)

    def _stop_ticker(self):
        if self._tick_job is not None:
            self.after_cancel(self._tick_job)
            self._tick_job = None


    def open_calibration(self):
        """PIN gate for the on-device calibration screen.

        The dialog grabs input, so it carries its own number pad instead of
        the docked keyboard (a grab would swallow every key tap).
        """
        dialog = ctk.CTkToplevel(self)
        dialog.title("Calibration")
        dialog.geometry(self._dialog_geometry(420, 450))
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text=t("Enter calibration PIN"),
                     font=ctk.CTkFont(size=18)).pack(pady=(22, 10))
        entry = ctk.CTkEntry(dialog, show="•", font=ctk.CTkFont(size=18), height=48,
                             justify="center", corner_radius=12, width=240)
        entry.pack(padx=30)
        entry.focus_set()

        def backspace():
            position = entry.index("insert")
            if position:
                entry.delete(position - 1)

        def clear():
            entry.delete(0, "end")

        def type_digit(ch):
            entry.insert("end", ch)

        pad = ctk.CTkFrame(dialog, fg_color="transparent")
        pad.pack(pady=(12, 0))
        for r, labels in enumerate((("1", "2", "3"), ("4", "5", "6"),
                                    ("7", "8", "9"), ("⌫", "0", "Clear"))):
            for c, label in enumerate(labels):
                if label == "⌫":
                    command = backspace
                elif label == "Clear":
                    command = clear
                else:
                    command = lambda ch=label: type_digit(ch)
                ctk.CTkButton(pad, text=label, width=96, height=52,
                              corner_radius=10, font=ctk.CTkFont(size=20),
                              command=command
                              ).grid(row=r, column=c, padx=4, pady=4)

        def submit(_=None):
            if entry.get().strip() == str(Config.CALIBRATION_PIN):
                dialog.destroy()
                self.show_calibration_screen()
            else:
                entry.delete(0, "end")

        def cancel():
            dialog.destroy()

        entry.bind("<Return>", submit)
        row = ctk.CTkFrame(dialog, fg_color="transparent")
        row.pack(pady=14)
        ctk.CTkButton(row, text=t("Cancel"), height=48, width=150, corner_radius=12,
                      font=ctk.CTkFont(size=16), fg_color="transparent",
                      text_color="#007AFF", border_width=2, border_color="#007AFF",
                      command=cancel).pack(side="left", padx=6)
        ctk.CTkButton(row, text=t("Unlock"), height=48, width=150, corner_radius=12,
                      font=ctk.CTkFont(size=16, weight="bold"),
                      command=submit).pack(side="left", padx=6)

    def show_calibration_screen(self):
        """Technician hub: one guided wizard per sensor, plus validation."""
        self.clear_frame()
        self._rerender = self.show_calibration_screen
        self._kbd_hide()
        sim = self.sensor_manager.simulate

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(6, 2), padx=34)
        ctk.CTkLabel(header, text=t("Calibration"),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header,
                     text=("SIMULATION - connect the sensors to calibrate" if sim
                           else t("Pick a sensor. Each wizard takes a few reference points "
                                  "and saves the fit to this kiosk.")),
                     font=ctk.CTkFont(size=14),
                     text_color=DANGER if sim else TEXT_MUTED,
                     wraplength=820, justify="left").pack(anchor="w", pady=(1, 0))

        grid = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=30, pady=(4, 0))
        grid.columnconfigure((0, 1), weight=1, uniform="calib")
        grid.rowconfigure((0, 1, 2), weight=1, uniform="calib")
        cards = [
            ("Weight", "Multi-point weights: gain + zero", "⚖️"),
            ("Height", "Two tape distances + sound speed", "📏"),
            ("Temperature", "1-point offset or 2-point fit", "🌡️"),
            ("Pulse/SpO2", "Signal check + spot-check SpO2 curve", "❤️"),
            ("BP / OCR", "Camera view, confidence and repeatability", "🔎"),
        ]
        for i, (name, detail, icon) in enumerate(cards):
            button = ctk.CTkButton(
                grid, text=f"{icon}  {t(name)}\n{detail}",
                font=ctk.CTkFont(size=15, weight="bold"), height=68,
                corner_radius=12, fg_color="#e8f0fe", hover_color="#d6e4fc",
                text_color="#0b57d0", anchor="w",
                state="disabled" if sim else "normal",
                command=(self.show_camera_check_screen if name == 'BP / OCR'
                         else lambda n=name: self.show_calibration_wizard(n)))
            if i == len(cards) - 1:  # the BP card is wide: OCR needs the room
                button.grid(row=2, column=0, columnspan=2, sticky="nsew",
                            padx=5, pady=3)
            else:
                button.grid(row=i // 2, column=i % 2, sticky="nsew", padx=5, pady=3)

        history = self.db_manager.get_calibration_history(3)
        note = t("Last calibration: {}").format(
            f"{history[0]['timestamp']} · {history[0]['sensor']}") if history else \
            t("No calibration has been saved yet.")
        note_row = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        note_row.pack(fill="x", padx=34, pady=(2, 0))
        ctk.CTkLabel(note_row, text=note, font=ctk.CTkFont(size=13),
                     text_color=TEXT_MUTED).pack(side="left")
        ctk.CTkButton(note_row, text=t("History"), width=90, height=30,
                      corner_radius=10, fg_color="transparent",
                      text_color="#007AFF", border_width=2, border_color="#007AFF",
                      hover_color="gray95", command=self.show_calibration_history_screen
                      ).pack(side="right")

        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=34, pady=(4, 6))
        ctk.CTkButton(footer, text=t("Validation"), font=ctk.CTkFont(size=15),
                      height=42, corner_radius=12, fg_color="transparent",
                      text_color="#007AFF", border_width=2, border_color="#007AFF",
                      hover_color="gray95", state="disabled" if sim else "normal",
                      command=self.show_validation_screen
                      ).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(footer, text=t("Check sensors"), font=ctk.CTkFont(size=15),
                      height=42, corner_radius=12, fg_color="transparent",
                      text_color="#007AFF", hover_color="gray90",
                      command=self.show_sensor_screen
                      ).pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkButton(footer, text=t("Done"), font=ctk.CTkFont(size=15),
                      height=42, corner_radius=12, fg_color="transparent",
                      text_color="#007AFF", hover_color="gray90",
                      command=self.show_welcome_screen
                      ).pack(side="left", fill="x", expand=True, padx=(8, 0))

        self._register_chrome(header)
        self._cancel_idle()

    # ---------------------------------------------------- calibration wizards

    WIZARD_HINTS = {
        'Weight': ("Zero the empty scale, then capture at least two certified masses "
                   "at least 5 kg apart (e.g. 20 kg and 60 kg). Keep each mass still."),
        'Height': ("Stand a person of known height under the sensor, enter their true "
                   "height, then capture. This trims HEIGHT_OFFSET; check "
                   "SENSOR_MOUNT_HEIGHT_CM (sensor to floor) first."),
        'Temperature': ("Choose 1-Point to calibrate offset against a single reference "
                        "thermometer, or 2-Point (≥ 5 °C apart) to fit gain and offset."),
        'Pulse/SpO2': ("Pair the kiosk ratio R with a reference oximeter at three or "
                       "more saturation levels. Spot-check only, not A_arms validation."),
    }

    def show_calibration_wizard(self, sensor):
        """Guided reference-point capture for one sensor."""
        self.clear_frame()
        self._back_action = self.show_calibration_screen
        self._rerender = lambda: self.show_calibration_wizard(sensor)
        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(4, 2), padx=34)
        ctk.CTkLabel(header, text=t(sensor),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text=t(self.WIZARD_HINTS[sensor]),
                     font=ctk.CTkFont(size=14), text_color=TEXT_MUTED,
                     wraplength=820, justify="left").pack(anchor="w", pady=(2, 0))

        body = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=34, pady=(2, 0))
        status = ctk.CTkLabel(body, text=t("—"), font=ctk.CTkFont(size=14),
                              text_color=TEXT_MUTED, wraplength=820,
                              justify="left", anchor="w")
        status.pack(fill="x", pady=(2, 0))

        if sensor == 'Weight':
            self._wizard_weight(body, status)
        elif sensor == 'Height':
            self._wizard_height(body, status)
        elif sensor == 'Temperature':
            self._wizard_temperature(body, status)
        else:
            self._wizard_pulse(body, status)

        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=34, pady=(2, 2))
        ctk.CTkButton(footer, text=t("Back"), font=ctk.CTkFont(size=14),
                      height=36, corner_radius=10, fg_color="transparent",
                      text_color=TEXT_MUTED, hover_color="gray90",
                      command=self.show_calibration_screen
                      ).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(footer, text=t("Done"), font=ctk.CTkFont(size=14),
                      height=36, corner_radius=10, fg_color="transparent",
                      text_color="#007AFF", hover_color="gray90",
                      command=self.show_welcome_screen
                      ).pack(side="left", fill="x", expand=True, padx=(8, 0))

        self._register_chrome(header)
        self._cancel_idle()
        self._kbd_show(self._wizard_entry)
        self.main_frame.pack_configure(pady=(10, 4))

    def _calib_entry(self, parent, placeholder):
        entry = ctk.CTkEntry(parent, placeholder_text=t(placeholder), height=46,
                             font=ctk.CTkFont(size=16), corner_radius=12)
        self.keyboard.attach(entry, "decimal")
        self._wizard_entry = entry
        return entry

    def _calib_async(self, work, done, progress=None):
        """Run a slow sensor read off the UI thread, with optional live progress, then call done on the UI thread."""
        box = queue.Queue()
        prog_box = queue.Queue() if progress else None

        def runner():
            try:
                if progress:
                    def post_prog(*args):
                        prog_box.put(args)
                    res = work(post_prog)
                else:
                    res = work()
                box.put((res, None))
            except Exception as exc:  # surface the failure, never freeze
                box.put((None, exc))

        threading.Thread(target=runner, daemon=True).start()

        def poll():
            if prog_box:
                while not prog_box.empty():
                    try:
                        args = prog_box.get_nowait()
                        progress(*args)
                    except queue.Empty:
                        break
            try:
                result, exc = box.get_nowait()
            except queue.Empty:
                self.after(60, poll)
                return
            done(result, exc)

        self.after(60, poll)

    @staticmethod
    def _points_text(points, unit_a, unit_b):
        return "\n".join(f"  {a:g} {unit_a} → {b:.2f} {unit_b}" for a, b in points)

    def _wizard_weight(self, body, status):
        entry = self._calib_entry(body, "Known mass (kg)")
        entry.pack(fill="x", pady=(0, 4))
        points = []
        buttons = ctk.CTkFrame(body, fg_color="transparent")
        buttons.pack(fill="x")
        ctk.CTkButton(buttons, text=t("Zero scale"), height=46, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF",
                      border_width=2, border_color="#007AFF", hover_color="gray95",
                      command=self._zero_scale).pack(side="left", fill="x", expand=True)
        fit = ctk.CTkButton(buttons, text=t("Fit & save"), height=46, corner_radius=12,
                            state="disabled")
        fit.pack(side="left", fill="x", expand=True, padx=(8, 0))
        listed = ctk.CTkLabel(body, text="", font=ctk.CTkFont(size=13),
                              text_color=TEXT_MUTED, justify="left", anchor="w")
        listed.pack(fill="x", pady=(4, 0))

        def refresh():
            listed.configure(text=self._points_text(points, "kg", "counts"))
            fit.configure(state="normal" if len(points) >= 2 else "disabled")

        def on_weight_progress(info):
            if not status.winfo_exists():
                return
            st = info.get('status')
            spread = info.get('spread_counts', 0.0)
            if st == 'stable':
                status.configure(text=t("🟢 Platform stable! Locking measurement..."),
                                 text_color=SUCCESS)
            else:
                status.configure(
                    text=t("🟡 Settling (±{:.0f} counts)... keep mass still").format(spread),
                    text_color="#FF9500")

        def captured(result, exc):
            if not status.winfo_exists():
                return
            err_reason = None
            if isinstance(result, tuple):
                counts, err_reason = result
            else:
                counts = result

            if exc or counts is None:
                msg = err_reason or t("Failed - keep the mass still and try again")
                status.configure(text=msg, text_color=DANGER)
                return
            try:
                kg = float(entry.get())
            except ValueError:
                status.configure(text=t("Enter the known mass first"), text_color=DANGER)
                return

            tare_counts = Config.HX711_TARE_COUNTS
            if abs(counts - tare_counts) < 2000.0:
                status.configure(
                    text=t("Empty platform detected. Place the mass on the scale first."),
                    text_color=DANGER)
                return

            points.append((kg, counts))
            refresh()
            entry.delete(0, "end")
            status.configure(text=t("Point saved ({} counts). Put the next mass on the scale.").format(int(counts)),
                             text_color=SUCCESS)

        def capture():
            try:
                kg = float(entry.get())
            except ValueError:
                status.configure(text=t("Enter the known mass first"), text_color=DANGER)
                return
            if not 1.0 <= kg <= 300.0:
                status.configure(text=t("Mass must be 1-300 kg"), text_color=DANGER)
                return
            if Config.HX711_TARE_COUNTS == 0.0:
                status.configure(text=t("Notice: Platform is not zeroed. Click 'Zero scale' first."),
                                 text_color="#FF9500")
            status.configure(text=t("Stabilizing... keep the mass still"),
                             text_color=TEXT_MUTED)
            self._calib_async(
                lambda p: self.sensor_manager.capture_weight_counts_stable(progress_cb=p),
                captured,
                progress=on_weight_progress)

        ctk.CTkButton(body, text=t("Capture point"), height=46, corner_radius=12,
                      command=capture).pack(fill="x", pady=(0, 2))

        def save():
            result = self.sensor_manager.calibrate_weight_points(points)
            if result is None:
                status.configure(
                    text=t("Fit rejected - use two masses at least 5 kg apart, both steady"),
                    text_color=DANGER)
                return
            self.db_manager.save_calibration('Weight', 'linear_fit', result,
                                             len(points))
            self._run_sensor_checks()  # weight is usable now without a reboot
            points.clear()
            refresh()
            r2_str = f" (R² = {result['r_squared']:.4f}, max err: {result['residual_kg']:.3f} kg)" if 'r_squared' in result else ""
            status.configure(text=t("Weight calibrated. Slope {} counts/kg{}.").format(
                result['slope'], r2_str), text_color=SUCCESS)

        fit.configure(command=save)
        refresh()

    def _wizard_height(self, body, status):
        entry = self._calib_entry(body, "Known height (cm)")
        entry.pack(fill="x", pady=(0, 4))

        def on_height_progress(info):
            if not status.winfo_exists():
                return
            st = info.get('status')
            spread = info.get('spread', 0.0)
            if st == 'stable':
                status.configure(text=t("🟢 Stable echo captured! Calculating offset..."),
                                 text_color=SUCCESS)
            else:
                status.configure(
                    text=t("🟡 Measuring... echo spread ±{:.2f} cm (keep still)").format(spread),
                    text_color="#FF9500")

        def captured(result, exc):
            if not status.winfo_exists():
                return
            if exc or result is None:
                status.configure(
                    text=t("Calibration failed - stand still under the sensor and retry"),
                    text_color=DANGER)
                return
            self.db_manager.save_calibration('Height', 'height_offset',
                                             {'offset': result}, 1)
            entry.delete(0, "end")
            status.configure(text=t("Height calibrated. Offset {} cm.").format(result),
                             text_color=SUCCESS)

        def capture():
            try:
                known_cm = float(entry.get())
            except ValueError:
                status.configure(text=t("Enter the known height first"), text_color=DANGER)
                return
            if not 50.0 <= known_cm <= 250.0:
                status.configure(text=t("Height must be 50-250 cm"), text_color=DANGER)
                return
            status.configure(text=t("Measuring... stand still"), text_color=TEXT_MUTED)
            self._calib_async(
                lambda p: self.sensor_manager.calibrate_height(known_cm, progress_cb=p),
                captured,
                progress=on_height_progress)

        ctk.CTkButton(body, text=t("Capture & save"), height=46, corner_radius=12,
                      command=capture).pack(fill="x", pady=(0, 2))

    def _wizard_temperature(self, body, status):
        mode_seg = ctk.CTkSegmentedButton(body, values=[t("1-Point (Offset)"), t("2-Point (Gain + Offset)")],
                                          height=32, font=ctk.CTkFont(size=14, weight="bold"))
        mode_seg.set(t("1-Point (Offset)"))
        mode_seg.pack(fill="x", pady=(0, 2))

        hint_lbl = ctk.CTkLabel(body, text=t("Single reference: trims offset (gain = 1.0)"),
                                font=ctk.CTkFont(size=12), text_color=TEXT_MUTED,
                                justify="left", anchor="w")
        hint_lbl.pack(fill="x", pady=(0, 2))

        entry = self._calib_entry(body, "Reference temperature (°C)")
        entry.configure(height=40)
        entry.pack(fill="x", pady=(0, 2))
        points = []
        listed = ctk.CTkLabel(body, text="", font=ctk.CTkFont(size=12),
                              text_color=TEXT_MUTED, justify="left", anchor="w")
        listed.pack(fill="x")
        
        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.pack(fill="x", pady=(2, 0))

        capture_btn = ctk.CTkButton(btn_row, text=t("Capture temperature"), height=42, corner_radius=12,
                                    command=lambda: capture())
        capture_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))

        fit = ctk.CTkButton(btn_row, text=t("Fit & save"), height=42, corner_radius=12,
                            state="disabled")
        fit.pack(side="left", fill="x", expand=True, padx=(4, 0))

        def refresh():
            listed.configure(text=self._points_text(
                [(raw, true) for raw, true in points], "°C raw", "°C ref"))
            is_1pt = ("1-Point" in str(mode_seg.get()))
            min_pts = 1 if is_1pt else 2
            fit.configure(state="normal" if len(points) >= min_pts else "disabled")

        def on_mode_change(choice):
            points.clear()
            entry.delete(0, "end")
            status.configure(text=t("—"), text_color=TEXT_MUTED)
            if "1-Point" in str(choice):
                hint_lbl.configure(text=t("Single reference: trims offset (gain = 1.0)"))
            else:
                hint_lbl.configure(text=t("Two references ≥ 5 °C apart: fits gain + offset"))
            refresh()

        mode_seg.configure(command=on_mode_change)

        def on_temp_progress(info):
            if not status.winfo_exists():
                return
            st = info.get('status')
            spread = info.get('spread', 0.0)
            if st == 'stable':
                status.configure(text=t("🟢 Stable thermal reading locked!"),
                                 text_color=SUCCESS)
            else:
                status.configure(
                    text=t("🟡 Reading temp... spread ±{:.2f} °C").format(spread),
                    text_color="#FF9500")

        def captured(result, exc):
            if not status.winfo_exists():
                return
            if exc or result is None:
                status.configure(text=t("Sensor did not settle - aim again and retry"),
                                 text_color=DANGER)
                return
            try:
                true_c = float(entry.get())
            except ValueError:
                status.configure(text=t("Enter the reference temperature first"),
                                 text_color=DANGER)
                return
            if not 20.0 <= true_c <= 45.0:
                status.configure(text=t("Reference must be 20-45 °C"), text_color=DANGER)
                return
            is_1pt = ("1-Point" in str(mode_seg.get()))
            if is_1pt:
                points.clear()
            points.append((round(result, 2), true_c))
            refresh()
            entry.delete(0, "end")
            if is_1pt:
                status.configure(
                    text=t("Point saved. Tap 'Fit & save' to apply, or switch to 2-Point."),
                    text_color=SUCCESS)
            else:
                if len(points) == 1:
                    status.configure(text=t("Point saved. Move to the second reference."),
                                     text_color=SUCCESS)
                else:
                    status.configure(text=t("Points captured. Tap 'Fit & save' to apply."),
                                     text_color=SUCCESS)

        def capture():
            try:
                float(entry.get())
            except ValueError:
                status.configure(text=t("Enter the reference temperature first"),
                                 text_color=DANGER)
                return
            status.configure(text=t("Reading..."), text_color=TEXT_MUTED)
            self._calib_async(
                lambda p: self.sensor_manager.capture_temperature_raw_stable(progress_cb=p),
                captured,
                progress=on_temp_progress)

        def save():
            is_1pt = ("1-Point" in str(mode_seg.get()))
            result = self.sensor_manager.calibrate_temperature_points(points)
            if result is None:
                if is_1pt:
                    status.configure(
                        text=t("Fit rejected - reference must be 20-45 °C"),
                        text_color=DANGER)
                else:
                    status.configure(
                        text=t("Fit rejected - use two references at least 5 °C apart"),
                        text_color=DANGER)
                return
            kind = 'temp_offset' if is_1pt else 'gain_offset'
            self.db_manager.save_calibration('Temperature', kind, result, len(points))
            points.clear()
            refresh()
            if is_1pt:
                status.configure(
                    text=t("Temperature calibrated (1-point). Offset {:+.2f} °C.").format(
                        result['offset']), text_color=SUCCESS)
            else:
                r2_str = f" (R² = {result['r_squared']:.4f}, max err: {result['residual_c']:.2f} °C)" if 'r_squared' in result else ""
                status.configure(text=t("Temperature calibrated. Gain {}{}.").format(
                    result['gain'], r2_str), text_color=SUCCESS)

        fit.configure(command=save)
        refresh()

    def _wizard_pulse(self, body, status):
        led_options = {24: "4.8 mA", 36: "7.2 mA", 63: "12.6 mA", 127: "25.4 mA"}
        current = Config.MAX30102_LED_CURRENT if Config.MAX30102_LED_CURRENT in led_options else 36
        last_ratio = [None]

        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x")
        led = ctk.CTkOptionMenu(top, values=list(led_options.values()),
                                width=120, height=40, font=ctk.CTkFont(size=15))
        led.set(led_options[current])
        led.pack(side="left")
        test = ctk.CTkButton(top, text=t("Test signal"), height=40, corner_radius=12)
        test.pack(side="left", fill="x", expand=True, padx=(8, 0))

        def on_led(choice):
            value = next(k for k, v in led_options.items() if v == choice)
            if self.sensor_manager.set_pulse_led_current(value) is None:
                status.configure(text=t("Not connected"), text_color=DANGER)

        led.configure(command=on_led)

        def tested(result, exc):
            if not status.winfo_exists():
                return
            test.configure(state="normal")
            if exc or result is None:
                status.configure(text=t("Not connected"), text_color=DANGER)
                return
            pulse, spo2, reason = result
            if reason:
                status.configure(text=t(PULSE_REASONS.get(reason, "No reading")),
                                 text_color=DANGER)
            else:
                status.configure(text=f"{pulse} bpm · {spo2}% SpO2 · "
                                      f"R {last_ratio[0]}",
                                 text_color=SUCCESS)

        def run_test():
            test.configure(state="disabled")
            status.configure(text=t("Reading 15 s... keep the finger still"),
                             text_color=TEXT_MUTED)

            def work():
                m = self.sensor_manager.read_pulse_metrics()
                last_ratio[0] = m.get('ratio')
                return (m['pulse'], m['spo2'], m['reason'])

            self._calib_async(work, tested)

        test.configure(command=run_test)

        ref = self._calib_entry(body, "Reference SpO2 (%)")
        ref.pack(fill="x", pady=(4, 0))
        points = []
        fit = ctk.CTkButton(body, text=t("Fit SpO2 curve"), height=40, corner_radius=12,
                            state="disabled")
        fit.pack(fill="x", pady=(2, 0))

        def refresh():
            fit.configure(state="normal" if len(points) >= 3 else "disabled")

        def captured(result, exc):
            if not status.winfo_exists():
                return
            if exc or result is None or result[0] is None:
                status.configure(text=t("Signal failed - adjust the finger or LED current"),
                                 text_color=DANGER)
                return
            try:
                reference = float(ref.get())
            except ValueError:
                status.configure(text=t("Enter the reference SpO2 first"), text_color=DANGER)
                return
            if not 70.0 <= reference <= 100.0:
                status.configure(text=t("Reference SpO2 must be 70-100%"), text_color=DANGER)
                return
            points.append((result[0], reference))
            refresh()
            ref.delete(0, "end")
            listing = ", ".join(f"R {r:.3f}→{s:g}%" for r, s in points)
            status.configure(text=t("Point saved ({} of 3 minimum).").format(len(points))
                             + " " + listing, text_color=SUCCESS)

        def capture():
            try:
                float(ref.get())
            except ValueError:
                status.configure(text=t("Enter the reference SpO2 first"), text_color=DANGER)
                return
            status.configure(text=t("Reading 15 s... keep the finger still"),
                             text_color=TEXT_MUTED)
            self._calib_async(self.sensor_manager.capture_spo2_point, captured)

        ctk.CTkButton(body, text=t("Capture paired point"), height=40, corner_radius=12,
                      command=capture).pack(fill="x", pady=(2, 0))

        def save():
            result = self.sensor_manager.fit_spo2_curve(points)
            if result is None:
                status.configure(
                    text=t("Fit rejected - use three points across different SpO2 levels"),
                    text_color=DANGER)
                return
            self.db_manager.save_calibration('SpO2', 'quadratic_fit', result,
                                             len(points))
            points.clear()
            refresh()
            r2_str = f" (R² = {result['r_squared']:.4f})" if 'r_squared' in result else ""
            status.configure(text=t("SpO2 curve saved. Residual {}%{}.").format(
                result['residual'], r2_str), text_color=SUCCESS)

        fit.configure(command=save)
        refresh()

    def _zero_scale(self):
        """Tare the empty scale before putting the calibration masses on."""
        if self.sensor_manager.tare_weight() is None:
            self.show_message("Scale not ready",
                              "Empty the scale, check the HX711 wiring and try again.")
            return
        self.show_message("Scale zeroed",
                          "Keep the scale empty. Next, put the first known mass on "
                          "and tap Capture point in the Weight wizard.")

    def show_calibration_history_screen(self):
        """Saved fits, newest first, with a one-tap restore."""
        self.clear_frame()
        self._back_action = self.show_calibration_screen
        self._rerender = self.show_calibration_history_screen
        self._kbd_hide()
        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(6, 2), padx=34)
        ctk.CTkLabel(header, text=t("Calibration history"),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header,
                     text=t("Restore puts a previous fit back into .env. "
                            "Use it after a bad recalibration."),
                     font=ctk.CTkFont(size=14), text_color=TEXT_MUTED,
                     wraplength=820, justify="left").pack(anchor="w", pady=(2, 0))

        rows = ctk.CTkScrollableFrame(self.main_frame, fg_color="transparent")
        rows.pack(fill="both", expand=True, padx=30, pady=(4, 0))
        records = self.db_manager.get_calibration_history(50)
        restore_kinds = {'linear_fit', 'distance_fit', 'height_offset',
                         'gain_offset', 'temp_offset', 'temperature_offset',
                         'quadratic_fit'}
        if not records:
            ctk.CTkLabel(rows, text=t("No calibration has been saved yet."),
                         font=ctk.CTkFont(size=15), text_color=TEXT_MUTED).pack(pady=20)

        for rec in records:
            row = ctk.CTkFrame(rows, fg_color="gray95", corner_radius=12)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=f"{rec['timestamp'][:19]}  ·  {rec['sensor']}"
                                   f"  ·  {rec['kind']}  ·  {rec['points']} points",
                         font=ctk.CTkFont(size=13), anchor="w"
                         ).pack(side="left", padx=10, pady=8)
            can_restore = (not self.sensor_manager.simulate
                           and rec['kind'] in restore_kinds and rec['params'])
            ctk.CTkButton(row, text=t("Restore"), width=90, height=34,
                          corner_radius=10, state="normal" if can_restore else "disabled",
                          command=lambda r=rec: self._restore_calibration(r)
                          ).pack(side="right", padx=8, pady=5)

        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=34, pady=(4, 8))
        ctk.CTkButton(footer, text=t("Back"), height=44, corner_radius=12,
                      fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color="gray90",
                      command=self.show_calibration_screen
                      ).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(footer, text=t("Done"), height=44, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF",
                      hover_color="gray90", command=self.show_welcome_screen
                      ).pack(side="left", fill="x", expand=True, padx=(8, 0))

        self._register_chrome(header)
        self._cancel_idle()

    def _restore_calibration(self, record):
        try:
            params = json.loads(record['params'] or 'null')
        except (TypeError, ValueError):
            params = None
        result = self.sensor_manager.restore_calibration(
            record['sensor'], record['kind'], params or {})
        if result is None:
            self.show_message("Restore failed",
                              "This saved fit is incomplete or no longer valid.")
            return
        self.db_manager.save_calibration(
            record['sensor'], record['kind'] + '_restore', result, points=0,
            note=f"restored #{record['id']}")
        self._run_sensor_checks()  # a restored fit is usable without a reboot
        self.show_message(
            "Calibration restored",
            f"{record['sensor']} fit from {record['timestamp'][:19]} is active.",
            on_close=self.show_calibration_history_screen)

    # --------------------------------------------------------- validation

    VALIDATION_METRICS = {
        'Weight': ('weight', 'kg', 0.5),
        'Height': ('height', 'cm', 1.0),
        'Temperature': ('temperature', '°C', 0.3),
        'Pulse': ('pulse_rate', 'bpm', 5.0),
        'SpO2': ('spo2', '%', 3.5),
        'Systolic BP': ('systolic_bp', 'mmHg', 5.0),
        'Diastolic BP': ('diastolic_bp', 'mmHg', 5.0),
        'BMI': ('bmi', 'kg/m²', 0.5),
    }

    def _validation_reading(self, metric):
        sm = self.sensor_manager
        if metric == 'Weight':
            return sm.read_weight_stable()[0]
        if metric == 'Height':
            return sm.read_height()
        if metric == 'Temperature':
            res = sm.read_temperature_stable()
            return res[0] if isinstance(res, tuple) else res
        if metric in ('Systolic BP', 'Diastolic BP'):
            bp = self.ocr_processor.read_bp(start=sm.press_bp_start)
            if isinstance(bp, dict):
                return bp.get('systolic' if metric == 'Systolic BP' else 'diastolic')
            return None
        if metric == 'BMI':
            w = sm.read_weight_stable()[0]
            h = sm.read_height()
            if w and h and h > 0:
                return round(w / ((h / 100.0) ** 2), 1)
            return None
        pulse, spo2, _ = sm.read_pulse_quality()
        return pulse if metric == 'Pulse' else spo2

    def show_validation_screen(self):
        """Paired reference/kiosk trials, ranked against thresholds.md."""
        self.clear_frame()
        self._back_action = self.show_calibration_screen
        self._rerender = self.show_validation_screen
        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(4, 2), padx=34)
        ctk.CTkLabel(header, text=t("Validation"),
                     font=ctk.CTkFont(size=28, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header,
                     text=t("Take a reference reading, then let the kiosk read the same "
                            "thing. Trials stay on this kiosk and export to CSV."),
                     font=ctk.CTkFont(size=14), text_color=TEXT_MUTED,
                     wraplength=820, justify="left").pack(anchor="w", pady=(2, 0))

        body = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=34, pady=(2, 0))
        metric_var = ctk.StringVar(value='Weight')
        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x")
        menu = ctk.CTkOptionMenu(top, values=list(self.VALIDATION_METRICS),
                                 variable=metric_var, width=150, height=44,
                                 font=ctk.CTkFont(size=15))
        menu.pack(side="left")
        entry = self._calib_entry(top, "Reference value")
        entry.pack(side="left", fill="x", expand=True, padx=(8, 6))
        add = ctk.CTkButton(top, text=t("Add trial"), height=44, corner_radius=12,
                            width=110)
        add.pack(side="left")
        status = ctk.CTkLabel(body, text=t("—"), font=ctk.CTkFont(size=14),
                              text_color=TEXT_MUTED, wraplength=820, justify="left",
                              anchor="w")
        status.pack(fill="x", pady=(4, 0))
        stats = ctk.CTkLabel(body, text="", font=ctk.CTkFont(size=13),
                             text_color="#2b2b2b", justify="left", anchor="w")
        stats.pack(fill="x", pady=(4, 0))
        recent = ctk.CTkLabel(body, text="", font=ctk.CTkFont(size=12),
                              text_color=TEXT_MUTED, justify="left", anchor="w")
        recent.pack(fill="x")

        def render():
            metric = metric_var.get()
            target = self.VALIDATION_METRICS[metric][2]
            trials = self.db_manager.get_validation_trials(metric, limit=500)
            st = validation_stats([r['error'] for r in trials], target)
            if st['n']:
                stats.configure(text=(
                    "n={}   bias={:+.3f}   SD={:.3f}   MAE={:.3f}   "
                    "RMSE={:.3f}   max={:.3f}   within ±{}: {:.0f}%").format(
                        st['n'], st['bias'], st['sd'], st['mae'], st['rmse'],
                        st['max'], target, st['pass_rate'] * 100))
            else:
                stats.configure(text=t("No trials for {} yet.").format(metric))
            lines = [f"{r['timestamp'][:19]}  ref {r['reference']:g}  "
                     f"kiosk {r['kiosk']:g}  error {r['error']:+.3f}"
                     for r in trials[:5]]
            recent.configure(text="\n".join(lines))
            add.configure(state="normal")

        def selected(_=None):
            status.configure(text=t("—"), text_color=TEXT_MUTED)
            render()

        menu.configure(command=selected)

        def added(result, exc):
            if not status.winfo_exists():
                return
            if exc or result is None:
                status.configure(text=t("No kiosk reading - check the sensor"),
                                 text_color=DANGER)
                add.configure(state="normal")
                return
            try:
                reference = float(entry.get())
            except ValueError:
                status.configure(text=t("Enter the reference value first"),
                                 text_color=DANGER)
                add.configure(state="normal")
                return
            metric = metric_var.get()
            self.db_manager.save_validation_trial(metric, reference, result)
            entry.delete(0, "end")
            status.configure(text=t("Trial saved."), text_color=SUCCESS)
            render()

        def add_trial():
            try:
                float(entry.get())
            except ValueError:
                status.configure(text=t("Enter the reference value first"),
                                 text_color=DANGER)
                return
            metric = metric_var.get()
            add.configure(state="disabled")
            status.configure(text=t("Taking the kiosk reading..."),
                             text_color=TEXT_MUTED)
            self._calib_async(lambda: self._validation_reading(metric), added)

        add.configure(command=add_trial)

        def export():
            rows = self.db_manager.get_validation_trials()
            if not rows:
                status.configure(text=t("No trials to export."), text_color=DANGER)
                return
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                f"validation_{datetime.now():%Y%m%d_%H%M%S}.csv")
            try:
                with open(path, 'w', newline='') as handle:
                    writer = csv.writer(handle)
                    writer.writerow(['timestamp', 'metric', 'reference', 'kiosk', 'error'])
                    for r in rows:
                        writer.writerow([r['timestamp'], r['metric'], r['reference'],
                                         r['kiosk'], r['error']])
            except OSError as exc:
                status.configure(text=t("Could not write the CSV: {}").format(exc),
                                 text_color=DANGER)
                return
            status.configure(text=t("Exported {} trials to {}").format(len(rows), path),
                             text_color=SUCCESS)

        def clear():
            self.db_manager.clear_validation_trials(metric_var.get())
            status.configure(text=t("Trials cleared."), text_color=TEXT_MUTED)
            render()

        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=34, pady=(2, 4))
        ctk.CTkButton(footer, text=t("Export CSV"), height=44, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF",
                      border_width=2, border_color="#007AFF", hover_color="gray95",
                      command=export).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(footer, text=t("Clear"), height=44, corner_radius=12,
                      fg_color="transparent", text_color=DANGER,
                      border_width=2, border_color=DANGER, hover_color="gray95",
                      command=lambda: self._confirm(
                          "Clear trials?",
                          "Delete the stored {} trials?".format(metric_var.get()),
                          clear, accept="Delete")
                      ).pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkButton(footer, text=t("Back"), height=44, corner_radius=12,
                      fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color="gray90",
                      command=self.show_calibration_screen
                      ).pack(side="left", fill="x", expand=True, padx=(8, 0))

        render()
        self._kbd_show(entry)
        self._register_chrome(header)
        self._cancel_idle()

    # --------------------------------------------------- data gathering mode

    RESEARCH_METRICS = [
        ('Weight', 'weight', 'kg', 0.5, '{:.1f}', 'OIML R 76-1 (±0.1–0.5 kg)'),
        ('Height', 'height', 'cm', 1.0, '{:.1f}', 'WHO TR 854 (±1.0–1.5 cm)'),
        ('BMI', 'bmi', 'kg/m²', 0.5, '{:.1f}', 'WHO TR 894 (±0.5 kg/m²)'),
        ('Temperature', 'temperature', '°C', 0.3, '{:.1f}', 'ASTM E1965-98 (±0.3–0.5 °C)'),
        ('Pulse', 'pulse_rate', 'bpm', 5.0, '{:d}', 'ANSI/AAMI EC13 (±5 bpm / ±5%)'),
        ('SpO2', 'spo2', '%', 3.5, '{:d}', 'ISO 80601-2-61 (Arms ≤ 3.0–4.0%)'),
        ('Systolic BP', 'systolic_bp', 'mmHg', 5.0, '{:d}', 'ISO 81060-2 (MAE ≤ 5, SD ≤ 8)'),
        ('Diastolic BP', 'diastolic_bp', 'mmHg', 5.0, '{:d}', 'ISO 81060-2 (MAE ≤ 5, SD ≤ 8)'),
    ]

    def open_data_gathering(self):
        """PIN gate for dedicated Data Gathering & Reference Comparison mode."""
        dialog = ctk.CTkToplevel(self)
        dialog.title(t("Data Gathering"))
        dialog.geometry(self._dialog_geometry(420, 450))
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text=t("Enter PIN for Data Gathering"),
                     font=ctk.CTkFont(size=18)).pack(pady=(22, 10))
        entry = ctk.CTkEntry(dialog, show="•", font=ctk.CTkFont(size=18), height=48,
                             justify="center", corner_radius=12, width=240)
        entry.pack(padx=30)
        entry.focus_set()

        def backspace():
            position = entry.index("insert")
            if position:
                entry.delete(position - 1)

        def clear():
            entry.delete(0, "end")

        def type_digit(ch):
            entry.insert("end", ch)

        pad = ctk.CTkFrame(dialog, fg_color="transparent")
        pad.pack(pady=(12, 0))
        for r, labels in enumerate((("1", "2", "3"), ("4", "5", "6"),
                                    ("7", "8", "9"), ("⌫", "0", "Clear"))):
            for c, label in enumerate(labels):
                if label == "⌫":
                    command = backspace
                elif label == "Clear":
                    command = clear
                else:
                    command = lambda ch=label: type_digit(ch)
                ctk.CTkButton(pad, text=label, width=96, height=52,
                              corner_radius=10, font=ctk.CTkFont(size=20),
                              command=command
                              ).grid(row=r, column=c, padx=4, pady=4)

        def submit(_=None):
            if entry.get().strip() == str(Config.CALIBRATION_PIN):
                dialog.destroy()
                self.show_data_gathering_screen()
            else:
                entry.delete(0, "end")

        def cancel():
            dialog.destroy()

        entry.bind("<Return>", submit)
        row = ctk.CTkFrame(dialog, fg_color="transparent")
        row.pack(pady=14)
        ctk.CTkButton(row, text=t("Cancel"), height=48, width=150, corner_radius=12,
                      font=ctk.CTkFont(size=16), fg_color="transparent",
                      text_color="#007AFF", border_width=2, border_color="#007AFF",
                      command=cancel).pack(side="left", padx=6)
        ctk.CTkButton(row, text=t("Unlock"), height=48, width=150, corner_radius=12,
                      font=ctk.CTkFont(size=16, weight="bold"),
                      command=submit).pack(side="left", padx=6)

    def show_data_gathering_screen(self):
        """Dedicated research screen for data gathering and reference comparison."""
        self.clear_frame()
        self._back_action = self.show_welcome_screen
        self._rerender = self.show_data_gathering_screen
        self._kbd_hide()

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(6, 2), padx=24)
        ctk.CTkLabel(header, text="🔬 " + t("Data Gathering"),
                     font=ctk.CTkFont(size=22, weight="bold")).pack(side="left", anchor="w")
        ctk.CTkButton(header, text="🌡️ " + t("Calibrate Temp"), font=ctk.CTkFont(size=13, weight="bold"),
                      width=130, height=34, corner_radius=10, fg_color="#e8f0fe", hover_color="#d6e4fc",
                      text_color="#0b57d0",
                      command=lambda: self.show_calibration_wizard('Temperature')).pack(side="left", padx=(16, 0))
        ctk.CTkButton(header, text=t("← Back"), font=ctk.CTkFont(size=14), width=90,
                      height=34, corner_radius=10, fg_color="transparent",
                      text_color="#007AFF", hover_color="gray90",
                      command=self.show_welcome_screen).pack(side="right")

        sub_bar = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        sub_bar.pack(fill="x", padx=24, pady=(2, 4))

        ctk.CTkLabel(sub_bar, text=t("Subject ID:"), font=ctk.CTkFont(size=14, weight="bold")).pack(side="left", padx=(0, 6))
        subj_var = ctk.StringVar(value=self.db_manager.get_next_subject_id())
        subj_entry = ctk.CTkEntry(sub_bar, textvariable=subj_var, width=120, height=36, font=ctk.CTkFont(size=14))
        subj_entry.pack(side="left", padx=(0, 16))
        self.keyboard.attach(subj_entry, "full")

        ctk.CTkLabel(sub_bar, text=t("Notes:"), font=ctk.CTkFont(size=14)).pack(side="left", padx=(0, 6))
        notes_var = ctk.StringVar(value="")
        notes_entry = ctk.CTkEntry(sub_bar, textvariable=notes_var, width=240, height=36, font=ctk.CTkFont(size=13),
                                   placeholder_text="Reference brand / arm / condition...")
        notes_entry.pack(side="left", padx=(0, 16))
        self.keyboard.attach(notes_entry, "full")

        status_lbl = ctk.CTkLabel(sub_bar, text=t("Ready for trial."), font=ctk.CTkFont(size=13), text_color=TEXT_MUTED)
        status_lbl.pack(side="left", fill="x", expand=True)

        # Table container
        table_frame = ctk.CTkScrollableFrame(self.main_frame, height=330, corner_radius=10)
        table_frame.pack(fill="both", expand=True, padx=24, pady=(0, 4))

        # Grid Headers (Reference input and error columns removed to record on paper/excel)
        headers = [t("Metric"), t("Kiosk Reading"), t("Action")]
        weights = [260, 240, 140]
        for c_idx, (h_text, w) in enumerate(zip(headers, weights)):
            table_frame.columnconfigure(c_idx, weight=1, minsize=w)
            ctk.CTkLabel(table_frame, text=h_text, font=ctk.CTkFont(size=14, weight="bold"),
                         text_color=TEXT_MUTED).grid(row=0, column=c_idx, padx=12, pady=(4, 6), sticky="w")

        # Metric state dictionaries
        kiosk_vals = {}
        kiosk_labels = {}
        measure_btns = {}

        for r_idx, (label, key, unit, tol, fmt, standard) in enumerate(self.RESEARCH_METRICS, start=1):
            title_cell = ctk.CTkFrame(table_frame, fg_color="transparent")
            title_cell.grid(row=r_idx, column=0, padx=12, pady=4, sticky="w")
            ctk.CTkLabel(title_cell, text=f"{label} ({unit})", font=ctk.CTkFont(size=14, weight="bold")
                         ).pack(anchor="w")
            ctk.CTkLabel(title_cell, text=standard, font=ctk.CTkFont(size=11),
                         text_color=TEXT_MUTED).pack(anchor="w")

            k_lbl = ctk.CTkLabel(table_frame, text="—", font=ctk.CTkFont(size=16, weight="bold"),
                                 text_color="#007AFF")
            k_lbl.grid(row=r_idx, column=1, padx=12, pady=4, sticky="w")
            kiosk_labels[label] = k_lbl

            if label == 'BMI':
                auto_lbl = ctk.CTkLabel(table_frame, text=t("Auto from W & H"),
                                        font=ctk.CTkFont(size=12, slant="italic"), text_color=TEXT_MUTED)
                auto_lbl.grid(row=r_idx, column=2, padx=12, pady=4, sticky="w")
            else:
                m_btn = ctk.CTkButton(table_frame, text=t("Measure"), width=110, height=34, corner_radius=10,
                                      font=ctk.CTkFont(size=13))
                m_btn.grid(row=r_idx, column=2, padx=12, pady=4, sticky="w")
                measure_btns[label] = m_btn

            def make_measure_cmd(m_name=label, k=key, f_str=fmt, u=unit):
                def _do_measure():
                    if m_name in measure_btns:
                        measure_btns[m_name].configure(state="disabled")
                    status_lbl.configure(text=f"Measuring {m_name}...", text_color="#007AFF")

                    def _run():
                        sm = self.sensor_manager
                        if m_name == 'Weight':
                            return sm.read_weight_stable()[0]
                        if m_name == 'Height':
                            return sm.read_height()
                        if m_name == 'Temperature':
                            res = sm.read_temperature_stable()
                            return res[0] if isinstance(res, tuple) else res
                        if m_name in ('Pulse', 'SpO2'):
                            return sm.read_pulse_stable()
                        if m_name in ('Systolic BP', 'Diastolic BP'):
                            return self.ocr_processor.read_bp(start=sm.press_bp_start)
                        return None

                    def _done(result, exc):
                        if m_name in measure_btns:
                            measure_btns[m_name].configure(state="normal")
                        if exc or result is None:
                            status_lbl.configure(text=f"Error reading {m_name}.", text_color=DANGER)
                            return
                        if m_name in ('Pulse', 'SpO2'):
                            p_val, s_val, _ = result
                            if p_val is not None:
                                kiosk_vals['Pulse'] = p_val
                                kiosk_labels['Pulse'].configure(text=f"{int(p_val)} bpm")
                            if s_val is not None:
                                kiosk_vals['SpO2'] = s_val
                                kiosk_labels['SpO2'].configure(text=f"{int(s_val)} %")
                            status_lbl.configure(text="Pulse & SpO2 measured.", text_color=SUCCESS)
                        elif m_name in ('Systolic BP', 'Diastolic BP'):
                            if isinstance(result, dict) and result.get('systolic') is not None:
                                sys_v = result['systolic']
                                dia_v = result['diastolic']
                                kiosk_vals['Systolic BP'] = sys_v
                                kiosk_labels['Systolic BP'].configure(text=f"{int(sys_v)} mmHg")
                                kiosk_vals['Diastolic BP'] = dia_v
                                kiosk_labels['Diastolic BP'].configure(text=f"{int(dia_v)} mmHg")
                                if result.get('pulse') and kiosk_vals.get('Pulse') is None:
                                    kiosk_vals['Pulse'] = result['pulse']
                                    kiosk_labels['Pulse'].configure(text=f"{int(result['pulse'])} bpm")
                                status_lbl.configure(text="Blood pressure measured.", text_color=SUCCESS)
                            else:
                                status_lbl.configure(text="Could not read BP.", text_color=DANGER)
                        else:
                            kiosk_vals[m_name] = result
                            kiosk_labels[m_name].configure(text=f"{f_str.format(result)} {u}")
                            status_lbl.configure(text=f"{m_name} measured: {result}", text_color=SUCCESS)

                        # Auto-calculate BMI whenever Weight and Height are both measured
                        if kiosk_vals.get('Weight') and kiosk_vals.get('Height'):
                            try:
                                w_v = float(kiosk_vals['Weight'])
                                h_m = float(kiosk_vals['Height']) / 100.0
                                if h_m > 0:
                                    bmi_v = round(w_v / (h_m * h_m), 1)
                                    kiosk_vals['BMI'] = bmi_v
                                    if 'BMI' in kiosk_labels:
                                        kiosk_labels['BMI'].configure(text=f"{bmi_v:.1f} kg/m²")
                            except Exception:
                                pass

                    self._calib_async(_run, _done)
                return _do_measure

            if label != 'BMI':
                m_btn.configure(command=make_measure_cmd())

        # Footer Actions
        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=24, pady=(4, 6))

        def save_and_next():
            subj_id = subj_var.get().strip() or "SUBJ-001"
            notes_str = notes_var.get().strip()
            saved_count = 0

            csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "research_trials.csv")
            csv_exists = os.path.exists(csv_path)

            for m_name, k_val in kiosk_vals.items():
                if k_val is not None:
                    try:
                        self.db_manager.save_research_trial(subj_id, m_name, k_val, reference_value=None, notes=notes_str)
                        saved_count += 1
                        with open(csv_path, 'a', newline='') as f:
                            w = csv.writer(f)
                            if not csv_exists:
                                w.writerow(['Timestamp', 'Subject_ID', 'Metric', 'Kiosk_Value', 'Reference_Value', 'Error', 'Notes'])
                                csv_exists = True
                            w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), subj_id, m_name, k_val, "", "", notes_str])
                    except Exception:
                        pass

            if saved_count == 0:
                status_lbl.configure(text=t("Nothing to save — measure at least one metric first."), text_color=DANGER)
                return

            next_id = self.db_manager.get_next_subject_id()
            subj_var.set(next_id)
            notes_var.set("")
            kiosk_vals.clear()
            for lbl in kiosk_labels.values():
                lbl.configure(text="—")

            status_lbl.configure(text=f"✓ Saved {saved_count} readings for {subj_id}! Ready for {next_id}.", text_color=SUCCESS)

        def export_csv():
            rows = self.db_manager.get_research_trials()
            if not rows:
                status_lbl.configure(text=t("No trials in database to export."), text_color=DANGER)
                return
            fn = f"research_trials_{datetime.now():%Y%m%d_%H%M%S}.csv"
            exp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), fn)
            with open(exp_path, 'w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['ID', 'Timestamp', 'Subject_ID', 'Metric', 'Kiosk_Value', 'Reference_Value', 'Error', 'Notes'])
                for r in rows:
                    w.writerow([r['id'], r['timestamp'], r['subject_id'], r['metric'], r['kiosk_value'], r['reference_value'], r['error'], r.get('notes', '')])
            status_lbl.configure(text=f"Exported {len(rows)} trials to {fn}", text_color=SUCCESS)

        ctk.CTkButton(footer, text=t("Save Trial & Next Subject"), height=42, corner_radius=12,
                      font=ctk.CTkFont(size=15, weight="bold"), fg_color="#007AFF", hover_color="#0051D5",
                      command=save_and_next).pack(side="left", fill="x", expand=True)

        ctk.CTkButton(footer, text=t("Export CSV"), height=42, width=130, corner_radius=12,
                      font=ctk.CTkFont(size=14), fg_color="transparent", text_color="#007AFF",
                      border_width=2, border_color="#007AFF", hover_color="gray95",
                      command=export_csv).pack(side="left", padx=(10, 0))

        def clear_inputs():
            kiosk_vals.clear()
            for lbl in kiosk_labels.values():
                lbl.configure(text="—")
            status_lbl.configure(text=t("Cleared."), text_color=TEXT_MUTED)

        ctk.CTkButton(footer, text=t("Clear"), height=42, width=90, corner_radius=12,
                      font=ctk.CTkFont(size=14), fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color="gray90", command=clear_inputs).pack(side="left", padx=(10, 0))

        self._register_chrome(header)
        self._cancel_idle()

    # ------------------------------------------------------- BP / OCR check

    OCR_ROWS = (('systolic', 'SYS'), ('diastolic', 'DIA'), ('pulse', 'PUL'))
    OCR_REASONS = {'ok': "ok", 'no row': "no row",
                   'low confidence': "low confidence",
                   'value rejected': "value rejected",
                   'ready': "ready"}

    def show_camera_check_screen(self):
        """Technician view: alignment plus what the OCR read had to work with."""
        self.clear_frame()
        self._back_action = self.show_calibration_screen
        self._rerender = self.show_camera_check_screen
        self._kbd_hide()

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(10, 2), padx=40)
        ctk.CTkLabel(header, text=t("BP / OCR diagnostics"),
                     font=ctk.CTkFont(size=30, weight="bold")
                     ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(header,
                     text=t("Box all three rows first, then read the panel to see "
                            "why a digit is rejected."),
                     font=ctk.CTkFont(size=15), text_color=TEXT_MUTED,
                     wraplength=900, justify="left"
                     ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        body = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=40, pady=(6, 0))
        body.columnconfigure(1, weight=1)

        left = ctk.CTkFrame(body, fg_color="transparent")
        left.grid(row=0, column=0, sticky="n")
        self._cam_image_label = ctk.CTkLabel(left, text="", width=326, height=245)
        self._cam_image_label.pack()
        self._cam_status = ctk.CTkLabel(left, text="", font=ctk.CTkFont(size=15),
                                        wraplength=326, justify="left")
        self._cam_status.pack(pady=(6, 0))

        panel = ctk.CTkFrame(body, fg_color="#f2f4f7", corner_radius=12)
        panel.grid(row=0, column=1, sticky="nsew", padx=(14, 0))
        ctk.CTkLabel(panel, text=t("Current frame"),
                     font=ctk.CTkFont(size=15, weight="bold"), anchor="w"
                     ).pack(fill="x", padx=14, pady=(10, 2))
        self._cam_diag_text = ctk.CTkLabel(
            panel, text=t("No frame yet."),
            font=ctk.CTkFont(family="DejaVu Sans Mono", size=13),
            justify="left", anchor="nw", wraplength=560)
        self._cam_diag_text.pack(fill="x", padx=14, pady=(0, 4))
        self._cam_repeat_text = ctk.CTkLabel(
            panel, text="", font=ctk.CTkFont(size=13), text_color=TEXT_MUTED,
            justify="left", anchor="w", wraplength=560)
        self._cam_repeat_text.pack(fill="x", padx=14, pady=(0, 10))

        footer = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        footer.pack(fill="x", padx=40, pady=(8, 0))
        self._cam_btns = {}
        entries = [
            ("adjust", "Adjust", lambda: self._set_cam_mode(False)),
            ("read", "Read", lambda: self._set_cam_mode(True)),
            ("capture", "Capture", self._take_shot),
            ("extract", "Extract BP", self._test_bp_extraction),
            ("repeat", "Repeat x5", self._repeat_reads),
        ]
        for name, label, command in entries:
            button = ctk.CTkButton(footer, text=t(label),
                                   font=ctk.CTkFont(size=15), height=46,
                                   corner_radius=12, border_width=2,
                                   border_color="#007AFF", command=command)
            button.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self._cam_btns[name] = button
        ctk.CTkButton(footer, text=t("Back"), font=ctk.CTkFont(size=15),
                      height=46, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF", hover_color="gray90",
                      command=self.show_calibration_screen
                      ).pack(side="left", fill="x", expand=True)

        if self.sensor_manager.simulate:
            for button in self._cam_btns.values():
                button.configure(state="disabled")
            self._cam_image_label.configure(text=t("Simulated"))
            self._cam_status.configure(text=t("Simulated"), text_color=DANGER)
        else:
            self._set_cam_mode(False)  # video first: that is the aiming mode
            self.ocr_processor.reopen()  # pick up a camera plugged in since boot
            self._cam_stop = threading.Event()
            threading.Thread(target=self._camera_worker, args=(self._cam_stop,),
                             daemon=True).start()
            self._camera_pump()

        self._register_chrome(header)
        self._cancel_idle()

    @staticmethod
    def _quality_hint(q):
        """Plain-language fix for a frame that no amount of OCR can save."""
        if q['sharpness'] < 80:
            return "Blurry - steady the camera and clean the lens"
        if q['brightness'] < 60:
            return "Too dark - add light on the display"
        if q['brightness'] > 200:
            return "Too bright - reduce glare on the display"
        return None

    def _diag_lines(self, diag):
        """The panel: frame quality first, then one line per expected row."""
        q = diag['quality']
        lines = ["Frame {}x{}  sharp {:.0f}  light {:.0f}  contrast {:.0f}".format(
            q['width'], q['height'], q['sharpness'], q['brightness'], q['contrast'])]
        hint = self._quality_hint(q)
        if hint:
            lines.append(t(hint))
        names = dict(self.OCR_ROWS)
        for row in diag['rows']:
            value = row['value'] if row['value'] is not None else '--'
            lines.append("{:<3} {:>3}  conf {:>3.0f}  {}".format(
                names[row['key']], value, row['confidence'],
                t(self.OCR_REASONS[row['reason']])))
        found = sum(1 for r in diag['rows'] if r['reason'] != 'no row')
        lines.append("{} {}/3  OCR {:.0f} ms".format(t("Rows"), found, diag['ocr_ms']))
        verdict = self.OCR_REASONS[diag['verdict']]
        lines.append("{}: {}".format(t("Verdict"), t(verdict)))
        return lines

    def _render_diag(self, diag):
        if not self._cam_diag_text.winfo_exists():
            return
        if diag is None:
            self._cam_diag_text.configure(text=t("Video only - tap Read for OCR metrics."))
        elif 'error' in diag:
            self._cam_diag_text.configure(text=t(diag['error']))
        else:
            self._cam_diag_text.configure(text="\n".join(self._diag_lines(diag)))

    @staticmethod
    def _repeat_text(summary):
        if not summary['n']:
            return t("No frame captured.")
        text = t("Repeat: {}/{} complete, {}/{} identical").format(
            summary['complete'], summary['n'], summary['stable'],
            summary['complete'])
        for key, name in (('systolic', 'SYS'), ('diastolic', 'DIA'),
                          ('pulse', 'PUL')):
            span = summary['spans'][key]
            if span:
                text += "  ·  {} {}-{}".format(name, span[0], span[1])
        return text

    def _set_cam_mode(self, ocr):
        """Video-only for aiming (~15 fps), OCR when the digits must be read."""
        self._cam_snap.clear()
        self._cam_hold.clear()  # leaving a held still resumes the live view
        if ocr:
            self._cam_ocr.set()
        else:
            self._cam_ocr.clear()
        for name, button in self._cam_btns.items():
            active = name == ("read" if ocr else "adjust")
            button.configure(
                fg_color="#007AFF" if active else "transparent",
                text_color="white" if active else "#007AFF",
                hover_color="#0051D5" if active else "gray90",
                border_width=0 if active else 2)
        if hasattr(self, "_cam_repeat_text") and self._cam_repeat_text.winfo_exists():
            self._cam_repeat_text.configure(text="")
        if hasattr(self, "_cam_status") and self._cam_status.winfo_exists():
            self._cam_status.configure(
                text=t("Reading digits...") if ocr else t("Video only - fastest for aiming"),
                text_color=TEXT_MUTED)

    def _take_shot(self):
        """One sharp still, deep-read once: check the angle, then the digits."""
        self._cam_hold.clear()
        self._cam_snap.set()
        if hasattr(self, "_cam_status") and self._cam_status.winfo_exists():
            self._cam_status.configure(text=t("Reading digits..."), text_color=TEXT_MUTED)

    def _test_bp_extraction(self):
        """Test extraction via Gemini 1.5 Flash Vision on the live capture or sample image."""
        if hasattr(self, "_cam_status") and self._cam_status.winfo_exists():
            self._cam_status.configure(text=t("Extracting with Gemini..."), text_color="#007AFF")
        if hasattr(self, "_cam_diag_text") and self._cam_diag_text.winfo_exists():
            self._cam_diag_text.configure(text=t("Sending frame to Gemini 1.5 Flash Vision..."))
        if hasattr(self, "_cam_repeat_text") and self._cam_repeat_text.winfo_exists():
            self._cam_repeat_text.configure(text="")

        if "extract" in self._cam_btns and self._cam_btns["extract"].winfo_exists():
            self._cam_btns["extract"].configure(state="disabled")

        def worker():
            t0 = time.time()
            try:
                frame = self._best_frame() if hasattr(self, "_best_frame") else None
                if frame is None and hasattr(self, "ocr_processor"):
                    frame = self.ocr_processor.capture_image()

                image_to_test = frame
                if image_to_test is None:
                    for candidate in ("debug/ocr_annotated.jpg", "debug/sample_bp.jpg"):
                        if os.path.exists(candidate):
                            image_to_test = candidate
                            break

                if image_to_test is None:
                    result = {"status": "failed", "reason": "No camera frame or sample image available"}
                else:
                    from bp_gemini import extract_bp
                    result = extract_bp(image_to_test)

            except Exception as exc:
                result = {"status": "failed", "reason": str(exc)}
            elapsed = time.time() - t0

            def on_done():
                if "extract" in self._cam_btns and self._cam_btns["extract"].winfo_exists():
                    self._cam_btns["extract"].configure(state="normal")
                if not hasattr(self, "_cam_diag_text") or not self._cam_diag_text.winfo_exists():
                    return

                if result.get("status") == "success":
                    sys_v = result.get("systolic")
                    dia_v = result.get("diastolic")
                    pul_v = result.get("pulse")
                    lines = [
                        "=== Gemini Vision Extraction ===",
                        "Status:  SUCCESS",
                        f"SYS:     {sys_v} mmHg",
                        f"DIA:     {dia_v} mmHg",
                        f"PULSE:   {pul_v} bpm",
                        f"Latency: {elapsed:.2f}s (Optimized in-memory)",
                        "Validation: Passed (adult medical bounds)",
                    ]
                    self._cam_diag_text.configure(text="\n".join(lines))
                    if hasattr(self, "_cam_status") and self._cam_status.winfo_exists():
                        self._cam_status.configure(
                            text=f"Gemini ({elapsed:.1f}s): {sys_v} / {dia_v} - pulse {pul_v}",
                            text_color=SUCCESS
                        )
                else:
                    reason = result.get("reason", "Unknown error")
                    lines = [
                        "=== Gemini Vision Extraction ===",
                        "Status:  FAILED",
                        f"Reason:  {reason}",
                        f"Latency: {elapsed:.2f}s",
                    ]
                    self._cam_diag_text.configure(text="\n".join(lines))
                    if hasattr(self, "_cam_status") and self._cam_status.winfo_exists():
                        self._cam_status.configure(
                            text=f"Gemini Failed ({elapsed:.1f}s): {reason[:30]}",
                            text_color=DANGER
                        )

            self.after(0, on_done)

        threading.Thread(target=worker, daemon=True).start()

    def _repeat_reads(self):
        """Five deep reads of the same scene: is the recognition repeatable?"""
        self._cam_repeat.set()
        if hasattr(self, "_cam_status") and self._cam_status.winfo_exists():
            self._cam_status.configure(text=t("Reading 5 frames..."), text_color=TEXT_MUTED)

    def _camera_worker(self, stop):
        """Grab preview frames; OCR only in Read mode, Capture or Repeat."""
        size = (int(326 * self.scale), int(245 * self.scale))

        def deep(frame):
            """Deep read + boxes drawn with the key each box actually holds."""
            diag = self.ocr_processor.diagnose(frame)
            for box, (key, name) in zip(diag['boxes'], self.OCR_ROWS):
                if box is None:
                    continue
                x, y, w, h = box
                hit = diag['values'].get(key) is not None
                color = (0, 160, 0) if hit else (0, 0, 220)
                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
                cv2.putText(frame, f"{name} {diag['values'][key]}" if hit else name,
                            (x, max(14, y - 6)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            return diag

        while not stop.is_set():
            if self._cam_repeat.is_set():
                self._cam_repeat.clear()
                diags, shot = [], None
                for _ in range(OCR_REPEAT_READS):
                    frame = self.ocr_processor.capture_image()
                    if frame is not None:
                        shot = frame
                        try:
                            diags.append(deep(frame))
                        except Exception:
                            traceback.print_exc()
                    stop.wait(0.2)
                if shot is None:
                    self._cam_post((None, None, None))
                else:
                    diag = diags[-1] if diags else None
                    summary = repeat_summary([d['values'] for d in diags])
                    self._cam_post((cv2.resize(shot, size, interpolation=cv2.INTER_AREA),
                                    diag, summary))
                self._cam_hold.set()  # keep the last still up until the next tap
                continue
            if self._cam_snap.is_set():
                self._cam_snap.clear()
                shot = self._best_frame()
                if shot is None:
                    self._cam_post((None, None, None))
                else:
                    try:
                        diag = deep(shot)
                    except Exception:
                        traceback.print_exc()
                        diag = {'error': self.OCR_UNAVAILABLE}
                    self._cam_post((cv2.resize(shot, size, interpolation=cv2.INTER_AREA),
                                    diag, None))
                self._cam_hold.set()  # keep the still up until the next tap
                continue
            if self._cam_hold.is_set():
                stop.wait(0.1)
                continue
            try:
                frame = self.ocr_processor.capture_image()
            except Exception:
                traceback.print_exc()
                frame = None
            if frame is None:
                self._cam_post((None, None, None))
                stop.wait(0.6)
                continue
            if not self._cam_ocr.is_set():
                # Aiming stream: no tesseract, so it stays fast on the Pi.
                self._cam_post((cv2.resize(frame, size, interpolation=cv2.INTER_AREA),
                                None, None))
                stop.wait(0.05)
                continue
            try:
                diag = deep(frame)
            except Exception:
                traceback.print_exc()
                diag = {'error': self.OCR_UNAVAILABLE}
            # OCR reads the full frame; only the picture sent to Tk is shared,
            # so the boxes stay on the pixels they came from.
            self._cam_post((cv2.resize(frame, size, interpolation=cv2.INTER_AREA),
                            diag, None))
            stop.wait(0.6)  # ~1 recognised frame/s is all Read mode needs

    OCR_UNAVAILABLE = "OCR unavailable - install tesseract on this kiosk"

    def _best_frame(self):
        """Three grabs 100 ms apart; the sharpest one wins."""
        best, score = None, -1.0
        for _ in range(3):
            frame = self.ocr_processor.capture_image()
            if frame is not None:
                sharp = cv2.Laplacian(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                                      cv2.CV_64F).var()
                if sharp > score:
                    best, score = frame, sharp
            time.sleep(0.1)
        return best

    def _cam_post(self, item):
        """Hand over the newest frame only: the queue never grows on 2GB RAM."""
        try:
            self._cam_queue.put_nowait(item)
        except queue.Full:
            try:
                self._cam_queue.get_nowait()
            except queue.Empty:
                pass
            self._cam_queue.put_nowait(item)

    def _camera_pump(self):
        """Move the newest preview frame and its diagnostics into the screen."""
        self._cam_job = None
        label = self._cam_image_label
        if not label.winfo_exists():
            return  # screen is gone
        latest = None
        while True:
            try:
                latest = self._cam_queue.get_nowait()
            except queue.Empty:
                break
        if latest is not None:
            frame, diag, summary = latest
            if frame is None:
                message = t("No frame from camera {}").format(Config.CAMERA_INDEX)
                label.configure(image=None, text=message)
                self._cam_status.configure(text=message, text_color=DANGER)
            else:
                label.configure(
                    image=ctk.CTkImage(
                        Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)),
                        size=(326, 245)),
                    text="")
                self._render_diag(diag)
                if summary is not None:
                    self._cam_repeat_text.configure(text=self._repeat_text(summary))
                if diag is not None and 'error' in diag:
                    text, color = t(diag['error']), DANGER
                elif diag is None:
                    text, color = t("Video only - fastest for aiming"), TEXT_MUTED
                elif diag['values'].get('systolic') and diag['values'].get('diastolic'):
                    text = t("Read {} / {} - pulse {}").format(
                        diag['values']['systolic'], diag['values']['diastolic'],
                        diag['values'].get('pulse') or '?')
                    color = SUCCESS
                else:
                    rows = sum(1 for r in diag['rows'] if r['reason'] != 'no row')
                    text, ok = camera_hint(rows)
                    color = SUCCESS if ok else DANGER
                self._cam_status.configure(text=text, text_color=color)
        # Aiming wants smooth video; Read only changes once a second.
        self._cam_job = self.after(60 if not self._cam_ocr.is_set() else 120,
                                   self._camera_pump)

    def show_sensor_screen(self):
        """Technician view: what the kiosk can read right now, and why not."""
        self.clear_frame()
        self._rerender = self.show_sensor_screen
        self._kbd_hide()
        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(14, 2), padx=40)
        ctk.CTkLabel(header, text=t("Sensor status"),
                     font=ctk.CTkFont(size=30, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text=t("What this kiosk can read right now"),
                     font=ctk.CTkFont(size=16), text_color=TEXT_MUTED
                     ).pack(anchor="w", pady=(2, 0))

        rows = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        rows.pack(fill="both", expand=True, padx=40, pady=(6, 0))
        rows.columnconfigure(2, weight=1)

        def draw(checks):
            for child in rows.winfo_children():
                child.destroy()
            for i, (name, ok, detail) in enumerate(checks):
                has_warn = "warning" in detail.lower() or "jitter" in detail.lower() or "jumps" in detail.lower()
                if not ok:
                    tag_text = "FAIL"
                    tag_color = "#FF3B30"
                elif has_warn:
                    tag_text = "WARN"
                    tag_color = "#FF9500"
                else:
                    tag_text = t("OK")
                    tag_color = SUCCESS

                ctk.CTkLabel(rows, text=tag_text, width=64,
                             font=ctk.CTkFont(size=14, weight="bold"),
                             text_color=tag_color
                             ).grid(row=i, column=0, sticky="w", pady=3)
                ctk.CTkLabel(rows, text=t(name), width=110, anchor="w",
                             font=ctk.CTkFont(size=15, weight="bold")
                             ).grid(row=i, column=1, sticky="w", padx=(8, 0))
                ctk.CTkLabel(rows, text=detail, anchor="w", justify="left",
                             wraplength=520, font=ctk.CTkFont(size=13),
                             text_color=TEXT_MUTED
                             ).grid(row=i, column=2, sticky="w", padx=(8, 0))

        def draw_audit(audit):
            for child in rows.winfo_children():
                child.destroy()
            for i, (name, data) in enumerate(audit.items()):
                st = data.get('status', 'UNKNOWN')
                ok = data.get('ok', False)
                u = data.get('unit', '')
                spread = data.get('spread', 0.0)
                max_j = data.get('max_jump', 0.0)
                detail = data.get('detail', '')

                if st == 'STABLE':
                    tag_color = SUCCESS
                    tag_text = t("STEADY")
                elif st == 'JUMPING':
                    tag_color = "#FF9500"
                    tag_text = t("JITTER")
                else:
                    tag_color = TEXT_MUTED
                    tag_text = st

                ctk.CTkLabel(rows, text=tag_text, width=64,
                             font=ctk.CTkFont(size=13, weight="bold"),
                             text_color=tag_color
                             ).grid(row=i, column=0, sticky="w", pady=4)
                ctk.CTkLabel(rows, text=t(name), width=110, anchor="w",
                             font=ctk.CTkFont(size=14, weight="bold")
                             ).grid(row=i, column=1, sticky="w", padx=(8, 0))
                
                det_text = f"Spread ±{spread:.2f} {u} (max jump: {max_j:.2f} {u}) · {detail}"
                ctk.CTkLabel(rows, text=det_text, anchor="w", justify="left",
                             wraplength=520, font=ctk.CTkFont(size=13),
                             text_color=TEXT_MUTED
                             ).grid(row=i, column=2, sticky="w", padx=(8, 0))

        draw(self._run_sensor_checks())

        btns = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        btns.pack(fill="x", padx=40, pady=(6, 0))

        recheck_btn = ctk.CTkButton(btns, text=t("Re-check"), font=ctk.CTkFont(size=15),
                                    height=46, corner_radius=12, fg_color="#007AFF",
                                    hover_color="#0051D5",
                                    command=lambda: draw(self._run_sensor_checks()))
        recheck_btn.pack(side="left", fill="x", expand=True)

        def run_jitter_test():
            jitter_btn.configure(state="disabled")
            recheck_btn.configure(state="disabled")
            for child in rows.winfo_children():
                child.destroy()
            ctk.CTkLabel(rows, text=t("Auditing sensor signal stability..."),
                         font=ctk.CTkFont(size=15), text_color="#007AFF"
                         ).pack(pady=20)
            
            def done(audit_res, exc):
                jitter_btn.configure(state="normal")
                recheck_btn.configure(state="normal")
                if exc or not audit_res:
                    draw(self._run_sensor_checks())
                    return
                draw_audit(audit_res)

            self._calib_async(lambda: self.sensor_manager.check_sensor_stability_audit(sample_duration=2.0), done)

        jitter_btn = ctk.CTkButton(btns, text=t("Test Signal Jitter & Jumps"), font=ctk.CTkFont(size=15),
                                   height=46, corner_radius=12, fg_color="#5856D6", hover_color="#3634A3",
                                   command=run_jitter_test)
        jitter_btn.pack(side="left", fill="x", expand=True, padx=(8, 0))

        ctk.CTkButton(btns, text=t("Back"), font=ctk.CTkFont(size=15),
                      height=46, corner_radius=12, fg_color="transparent",
                      text_color="#007AFF", hover_color="gray90",
                      command=self.show_calibration_screen
                      ).pack(side="left", fill="x", expand=True, padx=(8, 0))

        self._register_chrome(header)
        self._cancel_idle()

    def show_results_screen(self):
        """Display measurement results (never leave a broken screen up)."""
        self.clear_frame()
        self._rerender = self.show_results_screen
        self._kbd_hide()
        try:
            self._build_results()
        except Exception:
            traceback.print_exc()
            self.show_message("Results unavailable",
                              "A reading could not be displayed. Please measure again.",
                              on_close=self.logout)
        else:
            self._arm_idle()

    def _build_results(self):
        self._saving = False
        m = self.current_measurements
        all_steps = self._measure_steps(include_unavailable=True)
        available = [s for s in all_steps if s['available']]
        taken = sum(1 for s in available if all(m.get(k) for k in s['keys']))
        who = (t("SIMULATION - readings are not real") if Config.SIMULATE_SENSORS
               else f"{self.current_user['full_name'] if self.current_user else t('Guest')}")
        if all_steps and taken < len(all_steps):
            who += " · " + t("{} of {} readings").format(taken, len(all_steps))

        header = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(8, 2), padx=40)
        ctk.CTkLabel(header, text=t("Your Results"),
                     font=ctk.CTkFont(size=30, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(header, text=who,
                     font=ctk.CTkFont(size=16),
                     text_color=DANGER if Config.SIMULATE_SENSORS else TEXT_MUTED
                     ).pack(anchor="w", pady=(2, 0))

        assessment = assess_health(m)
        on_color = text_on(assessment['color'])

        banner = ctk.CTkFrame(self.main_frame, corner_radius=14, fg_color=assessment['color'])
        banner.pack(fill="x", padx=40, pady=(6, 10))
        ctk.CTkLabel(banner, text=t(assessment['status']),
                     font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=on_color).pack(pady=(8, 2))
        worst = assessment.get('worst')
        advice = (t(worst[0]) + ": " + t(worst[1].note)) if worst else t(assessment['advice'])
        ctk.CTkLabel(banner, text=advice,
                     font=ctk.CTkFont(size=14), text_color=on_color,
                     wraplength=600).pack(pady=(0, 8))

        bp_text = format_bp(m.get('systolic_bp'), m.get('diastolic_bp'))
        if bp_text != "No reading":
            bp_text += " mmHg"
        else:
            bp_text = t(bp_text)
        # A sensor missing from this kiosk says so, instead of a bare "No reading".
        unavailable_keys = {k for s in all_steps if not s['available']
                            for k in s['keys']}
        unavailable_tiles = {
            "Height": ('height',), "Weight": ('weight',),
            "Temp (IR)": ('temperature',), "Heart Rate": ('pulse_rate',),
            "SpO₂": ('spo2',), "Blood Pressure": ('systolic_bp', 'diastolic_bp'),
        }
        metrics = [
            ("Height", format_value(m.get('height'), "cm"), "📏", None),
            ("Weight", format_value(m.get('weight'), "kg"), "⚖️", None),
            ("BMI", format_value(m.get('bmi')), "📊", classify_bmi(m.get('bmi'))),
            ("Temp (IR)", format_value(m.get('temperature'), "°C"), "🌡️",
             classify_temperature(m.get('temperature'))),
            ("Heart Rate", format_value(m.get('pulse_rate'), "bpm", 0), "❤️",
             classify_pulse(m.get('pulse_rate'))),
            ("SpO₂", format_value(m.get('spo2'), "%", 0), "💨",
             classify_spo2(m.get('spo2'))),
            ("Blood Pressure", bp_text, "💬",
             classify_bp(m.get('systolic_bp'), m.get('diastolic_bp'))),
        ]

        # ponytail: 7 tiles in a single row. Two rows of 4 cost 340px of a
        # 540px panel; every card label sits at customtkinter's 35px floor, so
        # only the row count actually moves the needle.
        w = Config.SCREEN_WIDTH
        cols = 7 if w > 900 else (4 if w > 600 else 2)

        grid = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=12, pady=(0, 4))
        grid.columnconfigure(tuple(range(cols)), weight=1, uniform="m")

        for i, (label, value_text, icon, ind) in enumerate(metrics):
            card = ctk.CTkFrame(grid, corner_radius=12, fg_color="gray95")
            card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=4, pady=6)
            status = t(ind.status) if ind else ""
            if any(k in unavailable_keys for k in unavailable_tiles.get(label, ())):
                value_text, status, ind = "—", t("Not available"), None
            ctk.CTkLabel(card, text=icon, font=ctk.CTkFont(size=20)).pack(pady=(6, 0))
            ctk.CTkLabel(card, text=t(label), font=ctk.CTkFont(size=12),
                         text_color=TEXT_MUTED).pack(pady=(2, 0))
            # Tiles are 122px wide; "120/80 mmHg" overflows at 16pt.
            vsize = 16 if len(value_text) <= 10 else 13
            ctk.CTkLabel(card, text=t(value_text), font=ctk.CTkFont(size=vsize, weight="bold"),
                         text_color=ind.color if ind else TEXT_MUTED).pack(pady=(0, 2))
            ctk.CTkLabel(card, text=status, font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=ind.color if ind else TEXT_MUTED).pack(pady=(0, 4))

        if self.guest_mode:
            # One line: the two optional selectors plus their explanation.
            meta = ctk.CTkFrame(self.main_frame, fg_color="transparent")
            meta.pack(fill="x", padx=40, pady=(0, 2))
            ctk.CTkLabel(meta, text=t("Age"), font=ctk.CTkFont(size=15),
                         text_color=TEXT_MUTED).pack(side="left")
            self.guest_age_group = ctk.CTkOptionMenu(
                meta,
                values=[t(v) for v in ("Prefer not to say", "under 18", "18-30",
                                       "31-45", "46-60", "60+")],
                width=170, height=48, font=ctk.CTkFont(size=15),
                dropdown_font=ctk.CTkFont(size=16))
            self.guest_age_group.pack(side="left", padx=(8, 14))
            ctk.CTkLabel(meta, text=t("Gender"), font=ctk.CTkFont(size=15),
                         text_color=TEXT_MUTED).pack(side="left")
            self.guest_gender = ctk.CTkOptionMenu(
                meta,
                values=[t(v) for v in ("Prefer not to say", "male", "female", "other")],
                width=140, height=48, font=ctk.CTkFont(size=15),
                dropdown_font=ctk.CTkFont(size=16))
            self.guest_gender.pack(side="left", padx=(8, 14))
            ctk.CTkLabel(meta, text=t("optional, kept anonymous"),
                         font=ctk.CTkFont(size=14), text_color=TEXT_MUTED
                         ).pack(side="left")

        if not self.guest_mode and self.current_user:
            consent_frame = ctk.CTkFrame(self.main_frame, corner_radius=12, fg_color="#F0F4F9")
            consent_frame.pack(fill="x", padx=40, pady=(2, 6))

            is_granted = self.db_manager.get_consent(self.current_user['id'])

            top_row = ctk.CTkFrame(consent_frame, fg_color="transparent")
            top_row.pack(fill="x", padx=14, pady=(8, 2))

            ctk.CTkLabel(
                top_row,
                text="🛡️  " + t("Barangay Health Worker (BHW) Access"),
                font=ctk.CTkFont(size=15, weight="bold"),
                text_color="#1F2937"
            ).pack(side="left")

            badge_text = t("Access Granted") + " ✓" if is_granted else t("Access Not Granted") + " 🔒"
            badge_fg = "#E6F4EA" if is_granted else "#FEE2E2"
            badge_tc = "#137333" if is_granted else "#C5221F"
            ctk.CTkLabel(
                top_row,
                text=badge_text,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color=badge_fg,
                text_color=badge_tc,
                corner_radius=8,
                padx=8,
                pady=2
            ).pack(side="right")

            bot_row = ctk.CTkFrame(consent_frame, fg_color="transparent")
            bot_row.pack(fill="x", padx=14, pady=(0, 8))

            desc_text = (
                t("Allow Barangay Health Workers to view these records on the portal for health monitoring and care.")
                if is_granted else
                t("Your records are private. Barangay health workers cannot view your records until you grant access.")
            )
            ctk.CTkLabel(
                bot_row,
                text=desc_text,
                font=ctk.CTkFont(size=13),
                text_color=TEXT_MUTED,
                wraplength=620,
                justify="left"
            ).pack(side="left", fill="x", expand=True)

            btn_text = t("Revoke Access") if is_granted else t("Grant Access to BHW")
            btn_fg = "transparent" if is_granted else "#007AFF"
            btn_tc = "#007AFF" if is_granted else "#FFFFFF"
            btn_border = 2 if is_granted else 0

            def toggle_consent():
                new_state = not self.db_manager.get_consent(self.current_user['id'])
                cid = self.db_manager.set_consent(self.current_user['id'], new_state)
                def _sync_c(u_name=self.current_user['username'], granted=new_state, consent_id=cid):
                    if self.api_client.set_citizen_consent(u_name, granted=granted):
                        self.db_manager.mark_consent_synced(consent_id)
                threading.Thread(target=_sync_c, daemon=True).start()
                self.show_results_screen()

            ctk.CTkButton(
                bot_row,
                text=btn_text,
                font=ctk.CTkFont(size=14, weight="bold"),
                height=38,
                width=170,
                corner_radius=10,
                fg_color=btn_fg,
                text_color=btn_tc,
                border_width=btn_border,
                border_color="#007AFF",
                hover_color="#0051D5" if not is_granted else "gray90",
                command=toggle_consent
            ).pack(side="right", padx=(10, 0))

        failed = self._failed_steps()
        btn_row = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        btn_row.pack(fill="x", padx=40, pady=(0, 6))
        ctk.CTkButton(btn_row, text=t("New Measurement"), font=ctk.CTkFont(size=16),
                      height=52, width=210, corner_radius=12,
                      fg_color="transparent", text_color="#007AFF",
                      border_width=2, border_color="#007AFF", hover_color="gray95",
                      command=self.confirm_new_measurement).pack(side="right")
        ctk.CTkButton(btn_row, text=t("Done"), font=ctk.CTkFont(size=16),
                      height=52, width=90, corner_radius=12,
                      fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color="gray95",
                      command=self.confirm_finish).pack(side="right", padx=(0, 10))
        if failed:
            ctk.CTkButton(btn_row, text=t("Retry {} Missing").format(len(failed)),
                          font=ctk.CTkFont(size=15), height=52, width=180,
                          corner_radius=12, fg_color="transparent",
                          text_color="#007AFF", border_width=2,
                          border_color="#007AFF", hover_color="gray95",
                          command=lambda: self.show_measurement_screen(steps=failed)
                          ).pack(side="left", padx=(10, 0))
        ctk.CTkButton(btn_row, text=t("Save Results"), font=ctk.CTkFont(size=18, weight="bold"),
                      height=52, corner_radius=12, fg_color="#007AFF", hover_color="#0051D5",
                      command=self.save_measurements).pack(side="left", fill="x", expand=True)

    def confirm_new_measurement(self):
        self._confirm("Start over?",
                      "These results will be discarded without saving.",
                      self.show_assessment_mode_screen, accept="Discard")

    def confirm_finish(self):
        self._confirm("Finish?", "Leave without saving these results?",
                      self.logout, accept="Leave")

    # ---------------------------------------------------------- measurement

    def _measure_steps(self, include_unavailable=False):
        """Each reading: card text, reader, mapper, required keys, formatter.

        Steps whose sensor failed the boot check are flagged, so a user is
        never asked to wait for a device that is known to be missing. They are
        kept when include_unavailable=True so the menus can show what this
        kiosk can and cannot read.
        """
        steps = [
            {'icon': '❤️', 'title': 'Heart rate and oxygen',
             'how': 'Put your finger fully into the hole, palm down, and stay still',
             'fix': 'Push your fingertip fully into the hole and keep still',
             'check': ('Pulse/SpO2',),
             'live': True,
             'ready_label': 'Start Reading',
             'reader': lambda progress=None: self.sensor_manager.read_pulse_stable(
                 progress, self._measure_cancel, allow_fallback=True),
             'live_text': self._live_pulse,
             'mapper': lambda r: {'pulse_rate': r[0], 'spo2': r[1]},
             'reason': lambda r: r[2],
             'keys': ('pulse_rate', 'spo2'),
             'show': lambda g: (f"{format_value(g.get('pulse_rate'), 'bpm', 0)}"
                                f" · {format_value(g.get('spo2'), '% SpO2', 0)}")},
            {'icon': '🌡️', 'title': 'Temperature',
             'how': 'Face the sensor, forehead about 5 cm away, and stay still',
             'fix': 'Forehead at the infrared sensor, 5 cm away, hair and glasses clear',
             'check': ('Temperature',),
             'live': True,
             'ready_label': 'Start Reading',
             'reader': lambda progress=None: self.sensor_manager.read_temperature_stable(
                 progress, self._measure_cancel, allow_fallback=True),
             'live_text': self._live_temperature,
             'mapper': lambda r: {'temperature': r[0] if isinstance(r, tuple) else r},
             'reason': lambda r: r[1] if isinstance(r, tuple) else None,
             'reasons': TEMPERATURE_REASONS,
             'keys': ('temperature',),
             'show': lambda g: format_value(g.get('temperature'), '°C')},
            {'icon': '⚖️', 'title': 'Weight',
             'how': 'Step on the scale with both feet and stand still',
             'fix': 'Both feet on the scale, stand still and do not hold on',
             'check': ('Weight',),
             'live': True,
             'ready_label': 'Start Reading',
             'reader': lambda progress=None: self.sensor_manager.read_weight_stable(
                 progress, allow_fallback=True),
             'live_text': self._live_weight,
             'mapper': lambda r: {'weight': r[0]},
             'reason': lambda r: r[1],
             'reasons': WEIGHT_REASONS,
             'keys': ('weight',),
             'show': lambda g: format_value(g.get('weight'), 'kg')},
            {'icon': '📏', 'title': 'Height',
             'how': 'Stand straight under the sensor, look ahead, feet together',
             'fix': 'Stand under the sensor, look straight ahead, do not tiptoe',
             'check': ('Height',),
             'reader': lambda: self.sensor_manager.read_height(allow_fallback=True),
             'mapper': lambda r: {'height': r},
             'keys': ('height',),
             'show': lambda g: format_value(g.get('height'), 'cm')},
            {'icon': '💬', 'title': 'Blood pressure',
             'how': 'Cuff on your arm, monitor screen facing the camera. '
                    'Tap Start BP and hold still',
             'fix': 'Keep the monitor steady, screen facing the camera, until the reading appears',
             'check': ('BP camera', 'BP relay'),
             'ready_label': 'Start BP',
             'countdown': 5,   # cuff needs longer than a fingertip
             'wear_seconds': Config.BP_WEAR_SECONDS,  # time to fit the cuff
             'confirm': True,  # photo + numbers, so a person checks the read
             'reader': lambda: self.ocr_processor.read_bp(
                 start=self.sensor_manager.press_bp_start,
                 cancel=self._measure_cancel,
                 on_frame=self._bp_preview_frame),
             'mapper': lambda r: {'systolic_bp': r.get('systolic'),
                                  'diastolic_bp': r.get('diastolic')},
             'keys': ('systolic_bp', 'diastolic_bp'),
             'show': lambda g: (format_bp(g.get('systolic_bp'),
                                          g.get('diastolic_bp')) + " mmHg")},
        ]
        failed = {name for name, ok, _ in self.sensor_checks if not ok}
        for s in steps:
            s['available'] = not set(s['check']) & failed
        if include_unavailable:
            return steps
        return [s for s in steps if s['available']]

    def _failed_steps(self):
        """Steps whose keys have no usable value yet (0/None)."""
        m = self.current_measurements
        return [s for s in self._measure_steps()
                if any(not m.get(k) for k in s['keys'])]

    def start_measurement(self, steps=None, base=None):
        """Run the readings on a worker thread; updates come back through a
        queue because Tk widgets may only be touched on the UI thread."""
        if self._measuring:
            return
        steps = steps or self._measure_steps()
        if not steps:
            # A sensor can fail between the boot check and now: show the menus
            # (with the status of each reading) instead of a dead-end dialog.
            self.show_reading_menu()
            return
        self._measuring = True
        self._cancel_idle()
        self._lang_btn.configure(state="disabled")
        self._measure_cancel = threading.Event()
        self._ready = threading.Event()
        self._measure_queue = queue.Queue()
        self.measure_btn.configure(state="disabled", text=t("Starting..."))
        self.exit_btn.pack_forget()
        self.cancel_btn.configure(state="normal")
        self.cancel_btn.pack(fill="x")
        threading.Thread(target=self.perform_measurements,
                         args=(steps, dict(base or {}),
                               3.0 if self._auto_mode else 1.5),
                         daemon=True).start()
        self.after(100, self._poll_measurements)

    def cancel_measurement(self):
        """Stop after the reading in progress (a sensor read can't be cut off)."""
        if not self._measuring:
            return
        self._cancel_auto()
        self._current_step = None
        self._measure_cancel.set()
        self._ready.set()  # release the worker if it is waiting for a tap
        self.cancel_btn.configure(state="disabled")
        self._stop_ticker()
        self.card_result.configure(text=t("Finishing this reading..."), text_color=TEXT_MUTED)

    def perform_measurements(self, steps, base, hold=1.5):
        """Worker thread. Touches no widgets: only queue messages."""
        measurements = dict(base)
        total = len(steps)
        try:
            for i, step in enumerate(steps, start=1):
                if self._measure_cancel.is_set():
                    break
                # The card goes up first; nothing is read until the tap.
                self._measure_queue.put(("prepare", (i, total, step)))
                if not self._ready.wait(IDLE_TIMEOUT_MS / 1000):
                    break  # nobody came to the kiosk
                self._ready.clear()
                if self._measure_cancel.is_set():
                    break
                got = {}
                attempt = 0
                while True:
                    try:
                        if step.get('live'):
                            reading = step['reader'](
                                lambda payload: self._measure_queue.put(
                                    ("live", (step, payload))))
                        else:
                            reading = step['reader']()
                        got = step['mapper'](reading) or {}
                        reason = step['reason'](reading) if step.get('reason') else None
                        if reason:
                            # Name the actual failure instead of one generic fix.
                            step['fix'] = step.get('reasons', PULSE_REASONS).get(
                                reason, step['fix'])
                    except Exception:
                        traceback.print_exc()  # the user only sees the fix hint
                        got = {}
                    bad = bad_readings(got)
                    for key in bad:
                        got.pop(key, None)
                    if (not step.get('confirm') or bad or attempt
                            or self._measure_cancel.is_set()
                            or not all(got.get(k) for k in step['keys'])):
                        break
                    if self._confirm_reading(step, got):
                        break
                    attempt += 1   # one retake, then the next read stands
                measurements.update(got)
                self._measure_queue.put(("result", (step, got, bad)))
                self._measure_queue.put(("progress", i / total))
                if i < total:  # last reading goes straight to the results
                    time.sleep(hold)  # let the user read the value
        finally:
            self._measure_queue.put(("done", measurements))

    def _poll_measurements(self):
        if not self._measuring:
            return
        # Live preview: the BP reader hands over the frames it is looking at.
        frame = None
        while True:
            try:
                frame, _, _ = self._cam_queue.get_nowait()
            except queue.Empty:
                break
        if frame is not None and self.card_icon.winfo_exists():
            self.card_icon.configure(
                image=ctk.CTkImage(
                    Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)),
                    size=(80, 60)),
                text="")
        try:
            while True:
                kind, payload = self._measure_queue.get_nowait()
                if kind == "prepare":
                    i, total, step = payload
                    self._current_step = step
                    self._show_step_card(i, total, step)
                    self.progress_var.set((i - 1) / total)
                    if step.get('live') and self._auto_mode:
                        self._begin_reading()  # no countdown: read live at once
                    elif self._auto_mode:
                        self._start_auto(step)
                    else:
                        self.measure_btn.configure(state="normal",
                                                   text=step.get('ready_label', "I'm ready"),
                                                   command=self._send_ready)
                elif kind == "progress":
                    self.progress_var.set(payload)
                elif kind == "live":
                    step, live = payload
                    if self.card_result.winfo_exists():
                        text, color = step['live_text'](live)
                        self.card_result.configure(text=text, text_color=color)
                elif kind == "confirm":
                    step, got, still = payload
                    self._cancel_auto()
                    self._stop_ticker()
                    self.measure_btn.configure(state="disabled", text=t("Check the reading"))
                    self._show_confirm_dialog(step, got, still)
                elif kind == "result":
                    step, got, bad = payload
                    self._cancel_auto()
                    self._stop_ticker()
                    self.measure_btn.configure(state="disabled", text=t("Next step..."))
                    good = got and not bad and all(got.get(k) for k in step['keys'])
                    if good:
                        self.card_result.configure(text=t("✓ ") + step['show'](got),
                                                   text_color=SUCCESS)
                    else:
                        self.card_result.configure(text=t(step['fix']),
                                                   text_color=DANGER)
                elif kind == "done":
                    self._finish_measurement(payload)
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll_measurements)

    def _confirm_timeout(self):
        """Seconds before a confirm dialog accepts on its own."""
        return 20 if self._auto_mode else 30

    def _confirm_reading(self, step, got):
        """Worker thread: show the photo, wait for the tap, then accept/retake."""
        self._confirm_event.clear()
        self._confirm_ok = False
        self._measure_queue.put(("confirm", (step, got, self.ocr_processor.last_frame)))
        if not self._confirm_event.wait(self._confirm_timeout()):
            return True  # nobody tapped: the read already passed every OCR check
        return self._confirm_ok

    def _show_confirm_dialog(self, step, got, frame):
        """Photo + extracted numbers, so a person can catch a plausible misread."""
        dialog = ctk.CTkToplevel(self)
        self._confirm_dialog = dialog
        dialog.title(t("Is this your reading?"))
        dialog.geometry(self._dialog_geometry(400, 430))
        dialog.transient(self)
        dialog.grab_set()
        ctk.CTkLabel(dialog, text=t("Is this your reading?"),
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(14, 6))
        if frame is not None:
            ctk.CTkLabel(dialog, text="",
                         image=ctk.CTkImage(
                             Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)),
                             size=(320, 240))).pack()
        ctk.CTkLabel(dialog, text=step['show'](got),
                     font=ctk.CTkFont(size=20, weight="bold"),
                     text_color="#007AFF").pack(pady=(8, 10))
        row = ctk.CTkFrame(dialog, fg_color="transparent")
        row.pack(pady=(0, 12))
        ctk.CTkButton(row, text=t("Retake"), font=ctk.CTkFont(size=17),
                      height=48, width=150, corner_radius=12,
                      fg_color="transparent", text_color=DANGER,
                      border_width=2, border_color=DANGER,
                      command=lambda: self._answer_confirm(False)
                      ).pack(side="left", padx=8)
        ctk.CTkButton(row, text=t("Looks right"), font=ctk.CTkFont(size=17, weight="bold"),
                      height=48, width=150, corner_radius=12,
                      command=lambda: self._answer_confirm(True)
                      ).pack(side="left", padx=8)
        dialog.after(self._confirm_timeout() * 1000,
                     lambda: self._answer_confirm(True)
                     if self._confirm_dialog is dialog else None)

    def _answer_confirm(self, ok):
        if self._confirm_dialog is not None:
            self._confirm_dialog.destroy()
            self._confirm_dialog = None
        self._confirm_ok = ok
        self._confirm_event.set()

    def _bp_preview_frame(self, frame):
        """Worker thread: small preview copy for the blood-pressure card."""
        size = (int(80 * self.scale), int(60 * self.scale))
        self._cam_post((cv2.resize(frame, size, interpolation=cv2.INTER_AREA),
                        None, None))

    def _finish_measurement(self, measurements):
        self._measuring = False
        self._lang_btn.configure(state="normal")
        self._measure_cancel = None
        self._current_step = None
        self._cancel_auto()
        self._stop_ticker()
        if not measurements:  # cancelled before the first reading landed
            if self._pick_mode:
                self.show_reading_menu()
            elif self._auto_mode:
                self.show_assessment_mode_screen()
            else:
                self._reset_measurement_screen()
            return
        measurements['bmi'] = self.calculate_bmi(measurements.get('weight'),
                                                 measurements.get('height'))
        self.current_measurements = measurements
        if self._pick_mode:
            self.show_reading_menu()
        else:
            self.show_results_screen()

    def _reset_measurement_screen(self):
        self._arm_idle()
        if not self.measure_btn.winfo_exists():
            return
        self.measure_btn.configure(state="normal", text=t("Start Measurement"),
                                   command=self._start_from_screen)
        self.cancel_btn.pack_forget()
        self.exit_btn.pack(fill="x")
        self.card_icon.configure(text=t("❤️"))
        self.card_step.configure(text="")
        self.card_how.configure(text=t("Tap Start when you are in position"))
        self.card_result.configure(text=t("Nothing was saved - tap Start to try again"),
                                   text_color=TEXT_MUTED)
        self.progress_var.set(0)


    def save_measurements(self):
        """Persist locally (offline-first), then try a cloud sync."""
        if self._saving:
            return
        if not any(self.current_measurements.get(k) is not None
                   for k in READING_RANGES):
            # An empty row would pollute the patient history and the aggregates.
            self.show_message("Nothing to save",
                              "No readings were captured. Please measure again.",
                              on_close=self.logout)
            return
        simulated = Config.SIMULATE_SENSORS
        self._saving = True
        try:
            if self.guest_mode:
                # Anonymous: no user row, no sync. Optional age band/gender feed
                # community aggregates only.
                age = (untranslate(self.guest_age_group.get())
                       if self.guest_age_group else None)
                gender = (untranslate(self.guest_gender.get())
                          if self.guest_gender else None)
                self.db_manager.save_guest_measurement(
                    self.current_measurements,
                    age_group=None if age == "Prefer not to say" else age,
                    gender=None if gender == "Prefer not to say" else gender)

                # Simulated numbers never reach the cloud; they stay local so
                # the UI can still be exercised on a dev box.
                if not simulated:
                    def sync_guest():
                        self.api_client.sync_guest_data(self.db_manager)
                    threading.Thread(target=sync_guest, daemon=True).start()

                message = ("Simulated result saved locally (not synced)." if simulated
                           else "Anonymous result saved for community statistics!")
            elif self.current_user:
                self.db_manager.save_health_log(user_id=self.current_user['id'],
                                                **self.current_measurements)
                if self.current_session_id:
                    self.db_manager.end_session(self.current_session_id, 1)
                    self.current_session_id = None

                # Best-effort cloud sync in background; offline syncs later.
                if not simulated:
                    def sync():
                        self.api_client.sync_pending_data(self.db_manager)
                    threading.Thread(target=sync, daemon=True).start()

                message = ("Simulated result saved locally (not synced)." if simulated
                           else "Your health data has been saved!")
            else:
                self._saving = False
                return
        except Exception:
            traceback.print_exc()
            self._saving = False
            self.show_message("Save failed",
                              "Could not save your results. Please ask the health worker.")
            return

        # Log out only once the user has read the confirmation.
        self.show_message("Saved", message, on_close=self.logout)

    def logout(self):
        """End the session and return to welcome."""
        if self.current_session_id:
            self.db_manager.end_session(self.current_session_id, 0)
        self.current_user = None
        self.current_session_id = None
        self.current_measurements = {}
        self.guest_mode = False
        self.guest_age_group = None
        self.guest_gender = None
        self.assessment_mode = None
        self._auto_mode = False
        self._pick_mode = False
        self._cancel_auto()
        self._saving = False
        self._cancel_idle()
        self._kbd_hide()
        self.show_welcome_screen()

    def on_close(self):
        self._measuring = False   # stop the ticker and the poll loop
        self._cancel_auto()
        self._stop_ticker()
        self.ocr_processor.close()
        self.sensor_manager.cleanup()
        self.destroy()


if __name__ == '__main__':
    app = KioskApp()
    app.protocol("WM_DELETE_WINDOW", app.on_close)
    app.mainloop()
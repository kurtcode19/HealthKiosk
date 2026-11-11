"""End-to-end flow smoke test: guest measuring -> results -> save -> logout.

Runs on the kiosk display; skips politely when headless. All sensors are in
simulation mode, and the BP camera read is stubbed so no webcam is needed.
Covers the hands-free countdown, choosing single readings, and the tap-per-step
retry, exactly like a real user.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['SIMULATE_SENSORS'] = '1'  # the GUI test must not touch hardware

if not os.environ.get('DISPLAY'):
    print('test_flow SKIP (no DISPLAY, headless environment)')
    sys.exit(0)

try:
    import customtkinter as ctk
except ImportError:
    print('test_flow SKIP (customtkinter not installed)')
    sys.exit(0)

from main import KioskApp

TAPS = []


def pump(app, seconds=60.0, auto=False):
    """Pump the event loop, tapping the step button for every reading.

    auto=True skips the visible countdown after seeing it, so the suite does
    not spend 30 real seconds waiting; the flow itself is unchanged.
    """
    started = app._measuring   # the run may finish before the first update
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        if app._confirm_dialog is not None:
            app._answer_confirm(True)  # accept the BP photo, as a user would
        if app._measuring:
            started = True
        elif started:
            return True
        if not app._measuring:
            time.sleep(0.05)
            continue
        text = app.measure_btn.cget("text")
        if auto and text.startswith("Starting in"):
            app._send_ready()
        elif text == "Start now":
            app._begin_reading()  # skip the 30 s cuff countdown
        elif text in ("I'm ready", "Start BP", "Start Reading"):
            TAPS.append(text)
            app._send_ready()
        time.sleep(0.05)
    return False


def find_label(widget, text):
    """First label whose text contains this string."""
    stack = [widget]
    while stack:
        w = stack.pop()
        if isinstance(w, ctk.CTkLabel) and text in w.cget("text"):
            return w
        stack.extend(w.winfo_children())
    return None


def find_button(widget, text):
    """First button with this label, anywhere under `widget`."""
    stack = [widget]
    while stack:
        w = stack.pop()
        if isinstance(w, ctk.CTkButton) and w.cget("text") == text:
            return w
        stack.extend(w.winfo_children())
    return None


def find_button_containing(widget, text):
    """First button whose label contains this text."""
    stack = [widget]
    while stack:
        w = stack.pop()
        if isinstance(w, ctk.CTkButton) and text in w.cget("text"):
            return w
        stack.extend(w.winfo_children())
    return None


app = KioskApp()
app.update_idletasks()
app.update()
if getattr(app, "_kbd_proc", None):
    app._kbd_proc.terminate()
    app._kbd_proc = None

# Stub the two slow readers; the rest use sensor_manager's simulation mode.
app.ocr_processor.read_bp = lambda *a, **k: {'systolic': 128, 'diastolic': 84,
                                             'pulse': 72}
app.sensor_manager.read_height = lambda *a, **k: 170.0

# ---- the card reports the value that actually came back
app.guest_mode = True
app.show_measurement_screen()
app.start_measurement()
for _ in range(600):
    app.update()
    if app._measuring and app.measure_btn.cget("text") in (
            "I'm ready", "Start BP", "Start Reading"):
        app._send_ready()
    if str(app.card_result.cget("text")).startswith("✓"):
        break
    time.sleep(0.02)
else:
    raise AssertionError("the card never showed a reading")
assert "bpm" in app.card_result.cget("text"), app.card_result.cget("text")
app.cancel_measurement()
assert pump(app, seconds=10), "cancel after the first reading never finished"

# ---- BP waits for the cuff, and Start now skips the countdown
app.current_measurements = {}
bp = next(s for s in app._measure_steps(include_unavailable=True)
          if s['title'] == 'Blood pressure')
app.show_measurement_screen(steps=[bp], pick=True)
app._start_from_screen()
for _ in range(200):
    app.update()
    if app._measuring and app.measure_btn.cget("text") == "Start BP":
        break
    time.sleep(0.02)
assert app.measure_btn.cget("text") == "Start BP"
app._send_ready()
app.update()
assert app.measure_btn.cget("text") == "Start now"
assert "Cuff on in" in str(app.card_result.cget("text")), app.card_result.cget("text")
app._begin_reading()
assert pump(app, seconds=10), "BP never finished after skipping the cuff countdown"
assert app.current_measurements.get('systolic_bp') == 128

# ---- guest sees the mode choice, then a hands-free run lands on results
app.start_guest()
assert app.guest_mode and app.current_user is None
assert app.assessment_mode is None and app.current_measurements == {}
assert find_button_containing(app, "Automatic Check") is not None
assert find_button_containing(app, "Choose Readings") is not None

# ---- optional flow: tap one card, take only that reading, return to the menu
find_button_containing(app, "Choose Readings").cget("command")()
assert app._pick_mode and app.assessment_mode == 'pick'
card = find_button_containing(app, "Heart rate and oxygen")
assert card is not None, "reading menu has no heart-rate card"
card.cget("command")()
assert app._pick_mode, "single reading left pick mode"
TAPS.clear()
app._start_from_screen()
assert pump(app), "chosen reading never finished"
assert app.current_measurements.get('pulse_rate'), "chosen reading was not kept"
assert app.current_measurements.get('weight') is None, "pick mode took extra readings"
assert find_button(app, "See Results") is not None, "did not return to the card menu"
app.show_assessment_mode_screen()
assert app.current_measurements == {}, "new assessment kept the old readings"

TAPS.clear()
app.show_measurement_screen(auto=True)
assert app.measure_btn.cget("state") == "disabled", "auto mode waited for a tap"
assert pump(app, auto=True), "automatic measurement thread never finished"
assert len(TAPS) == 0, f"auto mode asked for {len(TAPS)} taps"
assert not app._measuring
m = app.current_measurements
assert m['bmi'] == round(m['weight'] / 1.7 ** 2, 1), m
assert m['systolic_bp'] == 128
expected_bmi = m['bmi']
assert app.guest_age_group is not None, "results screen did not build"

# ---- an impossible reading is discarded and offered for a retry
app.sensor_manager.read_weight = lambda *a, **k: 999.0  # not a human weight
app.show_measurement_screen()
app.start_measurement()
assert pump(app), "bad-value run never finished"
assert 'weight' not in app.current_measurements, app.current_measurements
assert app.current_measurements['bmi'] is None, "BMI computed from a bad weight"
failed = app._failed_steps()
assert [s['keys'] for s in failed] == [('weight',)], failed

# ---- the retry re-runs only the failed step and keeps the other readings
app.sensor_manager.read_weight = lambda *a, **k: 63.0
app.current_measurements = {'height': 170.0, 'weight': 0.0, 'bmi': None,
                            'temperature': 36.6, 'pulse_rate': 72, 'spo2': 98,
                            'systolic_bp': 128, 'diastolic_bp': 84}
app.guest_mode = True
failed = app._failed_steps()
assert [s['keys'] for s in failed] == [('weight',)], failed
TAPS.clear()
app.show_measurement_screen(steps=failed)
app._start_from_screen()
assert pump(app), "retry never finished"
assert len(TAPS) == 1, f"retry asked for {len(TAPS)} taps, expected 1"
assert app.current_measurements['weight'] == 63.0
assert app.current_measurements['bmi'] == round(63.0 / 1.7 ** 2, 1)
assert app.current_measurements['systolic_bp'] == 128, "retry wiped other readings"

# ---- save persists once, then returns to welcome after the confirmation
app.guest_age_group.set("18-30")
app.guest_gender.set("female")
app.save_measurements()
assert app._saving is True, "double-tap guard did not latch"
app.update()
dialogs = [w for w in app.winfo_children() if isinstance(w, ctk.CTkToplevel)]
assert len(dialogs) == 1, "no save confirmation shown"
ok = next(c for c in dialogs[0].winfo_children()
          if isinstance(c, ctk.CTkButton))
ok.cget("command")()  # tap OK
app.update()
assert app.current_measurements == {}, "logout did not clear the session"
assert app.guest_mode is False
assert app._idle_job is not None, "welcome screen did not arm the idle timer"

# ---- idle timeout returns to welcome from a form screen
app.show_login_screen()
assert app._idle_job is not None
assert app._chrome, "login screen did not register its header"
app._on_idle()
assert not app._chrome, "idle on a form did not fall back to welcome"
assert app._idle_job is not None, "welcome did not re-arm the timer"

# ---- idle must not interrupt an active measurement
app.show_login_screen()
app._measuring = True
app._chrome = list(app._chrome)
app._on_idle()
assert app._chrome, "idle fired while measuring"
app._measuring = False

# ---- cancel while a step is waiting for its tap must release the worker
app.show_measurement_screen()
app.start_measurement()
app.update()
assert app._measuring
app.cancel_measurement()
assert pump(app, seconds=5), "cancel left the worker waiting for a tap"
assert app.measure_btn.cget("text") == "Start Measurement"

# ---- the login screen keeps the keyboard docked for the whole form
app.show_login_screen()
assert app.keyboard._visible, "login did not dock the keyboard up front"
assert app._chrome and not app._chrome[0][0].winfo_manager(), \
    "login header was not compacted for the keyboard"

# ---- no account needed: the welcome screen starts an anonymous check
app.show_welcome_screen()
guest_btn = find_button(app, "Start Health Check")
assert guest_btn is not None, "welcome screen has no guest option"
guest_btn.cget("command")()  # tap it
app.update()
assert app.guest_mode is True
assert app.current_user is None and app.current_session_id is None
assert app.assessment_mode is None
assert not app.keyboard._visible, "guest mode left the keyboard on screen"
assert find_button_containing(app, "Automatic Check") is not None, \
    "guest tap did not reach the mode screen"

# ---- missing sensors: show the parameters and their status, never a popup
app.sensor_checks = [(name, False, 'not fitted')
                     for name, _, _ in app.sensor_checks]
app.show_assessment_mode_screen()
app.update()
assert not any(isinstance(w, ctk.CTkToplevel) for w in app.winfo_children()), \
    "missing sensors blocked the flow with a dialog"
assert find_label(app, "Not available: Heart rate and oxygen") is not None
assert find_label(app, "0 of 5 readings available") is not None
assert find_button_containing(app, "Automatic Check").cget("state") == "disabled"
find_button_containing(app, "Choose Readings").cget("command")()
app.update()
assert find_label(app, "cannot take a reading right now") is not None
assert find_button(app, "See Results").cget("state") == "disabled"
for title in ("Heart rate and oxygen", "Temperature", "Weight", "Height",
              "Blood pressure"):
    card = find_button_containing(app, title)
    assert card is not None, f"reading menu is missing {title}"
    assert card.cget("state") == "disabled", f"{title} card is still tappable"
    assert "Not available" in card.cget("text"), card.cget("text")

# ---- partial sensors: working cards stay tappable, results flag the missing one
app.sensor_checks = [(name, name != 'Weight', 'not fitted')
                     for name, _, _ in app.sensor_checks]
app.guest_mode = True
app.current_measurements = {'height': 170.0, 'temperature': 36.6,
                            'systolic_bp': 128, 'diastolic_bp': 84, 'bmi': None}
app.show_reading_menu()
weight_card = find_button_containing(app, "Weight")
assert weight_card.cget("state") == "disabled"
weight_card.cget("command")()  # a grey card must not open a reading
assert app._pick_mode and not app._measuring
assert find_button_containing(app, "Temperature").cget("state") == "normal"
app.show_results_screen()
app.update()
assert find_label(app, "Not available") is not None, \
    "results did not mark the missing weight sensor"

app.destroy()
print('test_flow OK')

"""GUI smoke test - skips politely when there's no display (headless CI)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if not os.environ.get('DISPLAY'):
    print('test_gui SKIP (no DISPLAY, headless environment)')
    sys.exit(0)

try:
    import customtkinter
except ImportError:
    print('test_gui SKIP (customtkinter not installed)')
    sys.exit(0)

os.environ['SIMULATE_SENSORS'] = '1'   # never tare/read real hardware from a test
from main import KioskApp

app = KioskApp()
app.update_idletasks()
assert app.title() == 'Smart Barangay Health Kiosk'
assert callable(app._confirm), 'the BP gate Event must not shadow the dialog method'
assert app.top_btn.cget('text') == '✕', 'homepage top button must be ✕ to exit'

# Docked keyboard: letters on forms, numbers on numeric fields, gone elsewhere.
keyboard = app.keyboard
assert not keyboard.winfo_ismapped(), 'keyboard must stay hidden on welcome'

app.show_login_screen()
app.update()
assert keyboard.winfo_ismapped(), 'login must dock the keyboard'
assert keyboard._mode == 'text'
assert app.top_btn.cget('text') == '←', 'sub-screens must show ← back button'


labels = []
def collect(widget):
    for child in widget.winfo_children():
        try:
            labels.append(child.cget('text'))
        except Exception:
            pass
        collect(child)
collect(app.main_frame)
assert '← Back' in labels, 'login needs a top-left Back'
assert 'Continue without an account' not in labels, 'login keeps only the Back escape hatch'

keyboard._press('a'); keyboard._press('b')
assert keyboard._target.get() == 'ab'
keyboard._press('⌫')
assert keyboard._target.get() == 'a'
keyboard._press('?123')
assert keyboard._page == 'sym'
keyboard._press('ABC')
assert keyboard._page == 'abc'

app.show_calibration_screen()
app.update()
assert not keyboard.winfo_ismapped(), 'the calibration hub is a menu, not a form'

labels.clear()
collect(app.main_frame)
for name in ('Weight', 'Height', 'Temperature', 'Pulse/SpO2', 'BP / OCR',
             'Validation'):
    assert any(name in str(label) for label in labels if label), f'calibration hub needs {name}'

app.show_calibration_wizard('Temperature')
app.update()
assert keyboard._mode == 'decimal', 'calibration fields need the number pad'
assert keyboard.winfo_ismapped(), 'the temperature wizard docks the number pad'
labels.clear()
collect(app.main_frame)
assert 'Fit & save' in labels and 'Capture temperature' in labels
assert any('1-Point' in str(label) for label in labels), 'temperature wizard needs 1-Point option'
assert any('2-Point' in str(label) for label in labels), 'temperature wizard needs 2-Point option'

app.show_calibration_screen()
app.update()
assert not keyboard.winfo_ismapped(), 'the hub hides the keyboard again'

app.show_welcome_screen()
app.update()
assert not keyboard.winfo_ismapped(), 'keyboard must hide off forms'
assert app.top_btn.cget('text') == '✕', 'homepage top button must be ✕'

# Data Gathering screen: no Reference Input column, Calibrate Temp button present
app.show_data_gathering_screen()
app.update()
assert app.top_btn.cget('text') == '←', 'data gathering top button must be ←'
labels.clear()
collect(app.main_frame)
assert any('Calibrate Temp' in str(l) for l in labels), 'data gathering must have Calibrate Temp button'
assert any('Kiosk Reading' in str(l) for l in labels), 'data gathering must have Kiosk Reading header'
assert not any('Reference Input' in str(l) for l in labels), 'data gathering must not have Reference Input column'

app._nav_back()
app.update()
assert app.top_btn.cget('text') == '✕', 'nav back to home restores ✕'

app.destroy()
print('test_gui OK')

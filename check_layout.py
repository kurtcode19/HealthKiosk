"""Assert every screen fits the panel. Run on the kiosk:

    DISPLAY=:0 ./venv/bin/python check_layout.py
    DISPLAY=:0 ./venv/bin/python check_layout.py --keyboard   # dock the keyboard

Exits non-zero, naming any screen whose content needs more height than the
main frame actually has (or has less than MARGIN pixels of slack). The
--keyboard mode opens the form screens with the docked keyboard packed, so
the space measured is the space the user actually gets above it.
"""
import os
import sys

os.environ['SIMULATE_SENSORS'] = '1'  # layout check needs all steps visible

from config import Config
from main import KioskApp

MARGIN = 20


def main():
    keyboard = "--keyboard" in sys.argv[1:]
    app = KioskApp()
    on_panel = (app.winfo_screenwidth() == Config.SCREEN_WIDTH
                and app.winfo_screenheight() == Config.SCREEN_HEIGHT)
    if not on_panel:
        # Bigger dev display: ask for a window the physical size of the panel
        # (geometry is scaled). On the real panel stay fullscreen: the window
        # manager there clamps a 600px window to ~334px, which would measure
        # a screen size the kiosk never uses.
        app.attributes("-fullscreen", False)
        app.geometry(f"{int(Config.SCREEN_WIDTH / app.scale)}"
                     f"x{int(Config.SCREEN_HEIGHT / app.scale)}+0+0")
    app.update_idletasks()
    app.update()

    # show_results_screen reads these; nothing else in a screen touches state.
    app.current_user = {"full_name": "Test User"}
    full = {
        "height": 170.0, "weight": 65.0, "bmi": 22.5, "temperature": 36.6,
        "pulse_rate": 72, "spo2": 98, "systolic_bp": 120, "diastolic_bp": 80,
    }
    app.current_measurements = dict(full)
    app.guest_mode = False

    def show_full_results():
        app.guest_mode = False
        app.current_measurements = dict(full)
        app.show_results_screen()

    screens = [
        ("welcome", app.show_welcome_screen),
        ("login", app.show_login_screen),
        ("register step 1", app._show_register_step_1),
        ("register step 2", app._show_register_step_2),
        ("register step 3", app._show_register_step_3),
        ("mode choice", app.show_assessment_mode_screen),
        ("reading menu", app.show_reading_menu),
        ("measurement", app.show_measurement_screen),
        ("calibration", app.show_calibration_screen),
        ("calibration weight", lambda: app.show_calibration_wizard('Weight')),
        ("calibration height", lambda: app.show_calibration_wizard('Height')),
        ("calibration temp", lambda: app.show_calibration_wizard('Temperature')),
        ("calibration pulse", lambda: app.show_calibration_wizard('Pulse/SpO2')),
        ("validation", app.show_validation_screen),
        ("calibration history", app.show_calibration_history_screen),
        ("camera check", app.show_camera_check_screen),
        ("sensor status", app.show_sensor_screen),
        ("results", show_full_results),
    ]

    # Guest results carries extra optional age/gender selectors.
    def show_guest_results():
        app.guest_mode = True
        app.current_measurements = dict(full)
        app.show_results_screen()

    screens.append(("results (guest)", show_guest_results))

    # Worst case: guest meta plus the partial-readings note.
    def show_guest_partial_results():
        app.guest_mode = True
        app.current_measurements = {"pulse_rate": 72, "spo2": 98, "bmi": None}
        app.show_results_screen()

    screens.append(("results (guest p)", show_guest_partial_results))

    # Tallest measurement state: a step card showing a two-line fix hint.
    def show_measurement_step():
        app.show_measurement_screen()
        step = app._measure_steps()[4]  # blood pressure: longest texts
        app._show_step_card(5, 5, step, result=step['fix'], color="#c62828")
        app.measure_btn.configure(text=step.get('ready_label', "I'm ready"))

    screens.insert(5, ("measurement (step)", show_measurement_step))

    # Only screens with text fields can raise the keyboard.
    field_screens = {"login", "register step 1", "register step 2",
                     "register step 3", "calibration weight",
                     "calibration height", "calibration temp",
                     "calibration pulse", "validation"}
    if keyboard:
        screens = [s for s in screens if s[0] in field_screens]

    print(f"panel {Config.SCREEN_WIDTH}x{Config.SCREEN_HEIGHT}  "
          f"main_frame {app.main_frame.winfo_width()}  margin {MARGIN}px"
          f"{'  (keyboard docked)' if keyboard else ''}")

    failures = []
    for name, build in screens:
        build()
        app.update_idletasks()
        app.update()
        have = app.main_frame.winfo_height()
        need = app.main_frame.winfo_reqheight()
        slack = have - need
        mark = "ok" if slack >= MARGIN else ("TIGHT" if slack >= 0 else "OVERFLOW")
        print(f"  {mark:8s} {name:18s} need={need:4d} have={have:4d} slack={slack:+4d}")
        if slack < MARGIN:
            failures.append(name)

    app.destroy()

    if failures:
        print("\nFAIL: " + ", ".join(failures))
        return 1
    print("\nall screens fit")
    return 0


if __name__ == '__main__':
    sys.exit(main())

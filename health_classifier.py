"""Health result classifications for the kiosk.

Each classify_* function returns an Indication(status, color, note).
Colors are hex values usable as CTk text_color. Missing/zero values
return an "Unknown" grey indication instead of crashing.
"""
from dataclasses import dataclass
from typing import Optional

GREEN = "#2e7d32"
YELLOW = "#b26a00"   # dark amber: white text on it stays readable
RED = "#c62828"
GREY = "#5f5f5f"


@dataclass(frozen=True)
class Indication:
    status: str
    color: str
    note: str


def _unknown() -> Indication:
    return Indication("Unknown", GREY, "No reading available.")


def format_value(value, unit="", digits=1):
    """Display-safe value text: a missing reading says so instead of 'None'."""
    if value is None or value == 0:
        return "No reading"
    text = f"{value:.{digits}f}" if isinstance(value, float) else str(value)
    return f"{text} {unit}".strip()


def format_bp(systolic, diastolic):
    """'120/80' for a real pair, else 'No reading'."""
    if not systolic or not diastolic:
        return "No reading"
    return f"{systolic}/{diastolic}"


# ------------------------------------------------------------------ BMI

def classify_bmi(bmi: Optional[float]) -> Indication:
    """WHO BMI classes."""
    if bmi is None or bmi <= 0:
        return _unknown()
    if bmi < 18.5:
        return Indication("Underweight", YELLOW, "Consider a balanced diet with more calories.")
    if bmi < 25.0:
        return Indication("Normal", GREEN, "Great job! Keep a balanced diet and stay active.")
    if bmi < 30.0:
        return Indication("Overweight", YELLOW, "Try regular exercise and smaller portions.")
    if bmi < 35.0:
        return Indication("Obese Class I", RED, "A healthy diet and daily activity are advised.")
    if bmi < 40.0:
        return Indication("Obese Class II", RED, "Please consult a health worker for guidance.")
    return Indication("Obese Class III", RED, "Please see a doctor as soon as possible.")


# ------------------------------------------------------------ blood pressure

def classify_bp(systolic: Optional[float], diastolic: Optional[float]) -> Indication:
    """Philippine Heart Association / JNC 8 BP classes."""
    if systolic is None or diastolic is None or systolic <= 0 or diastolic <= 0:
        return _unknown()
    if systolic > 180 or diastolic > 120:
        return Indication("Hypertensive Crisis", RED, "Seek medical attention immediately.")
    if systolic >= 140 or diastolic >= 90:
        return Indication("Stage 2 Hypertension", RED, "See a doctor and monitor daily.")
    if systolic >= 130 or diastolic >= 80:
        return Indication("Stage 1 Hypertension", YELLOW, "Reduce salt, exercise, and monitor.")
    if systolic >= 120:
        return Indication("Elevated", YELLOW, "Keep an eye on it; stay active and eat well.")
    return Indication("Normal", GREEN, "Great job! Keep up healthy habits.")


# -------------------------------------------------------------- temperature

def classify_temperature(temp: Optional[float]) -> Indication:
    """Body temperature classes (forehead reading)."""
    if temp is None or temp <= 0:
        return _unknown()
    if temp < 35.0:
        return Indication("Hypothermia", RED, "Keep warm and seek medical attention.")
    if temp < 36.5:
        return Indication("Below Normal", YELLOW, "Keep warm and rest.")
    if temp <= 37.5:
        return Indication("Normal", GREEN, "Temperature is normal.")
    if temp <= 38.0:
        return Indication("Fever (Low)", YELLOW, "Rest and drink plenty of fluids.")
    if temp <= 39.0:
        return Indication("Fever (Moderate)", RED, "Rest, hydrate, and take fever relief.")
    return Indication("Fever (High)", RED, "Seek medical attention promptly.")


# ------------------------------------------------------------------- pulse

def classify_pulse(bpm: Optional[float]) -> Indication:
    """Resting heart rate classes."""
    if bpm is None or bpm <= 0:
        return _unknown()
    if bpm < 60:
        return Indication("Bradycardia", YELLOW, "Slow heart rate; monitor and consult if dizzy.")
    if bpm <= 100:
        return Indication("Normal", GREEN, "Heart rate is normal.")
    return Indication("Tachycardia", RED, "Fast heart rate; rest and consult a health worker.")


# ------------------------------------------------------------------- spo2

def classify_spo2(spo2: Optional[float]) -> Indication:
    """Blood oxygen classes."""
    if spo2 is None or spo2 <= 0:
        return _unknown()
    if spo2 >= 95:
        return Indication("Normal", GREEN, "Oxygen level is normal.")
    if spo2 >= 90:
        return Indication("Low (Mild)", YELLOW, "Breathe deeply and re-test shortly.")
    if spo2 >= 80:
        return Indication("Low (Moderate)", RED, "Consult a health worker soon.")
    return Indication("Low (Severe)", RED, "Seek medical help immediately.")


# ---------------------------------------------------------- overall assessment

def assess_health(measurements: dict) -> dict:
    """Combine indicators into an overall assessment.

    Returns dict: status, color, abnormal_findings (count),
    concerns (list of (metric, status)), advice (one-line tip for the
    most urgent finding).
    """
    m = measurements
    indicators = [
        ("BMI", classify_bmi(m.get('bmi'))),
        ("Blood Pressure",
         classify_bp(m.get('systolic_bp'), m.get('diastolic_bp'))),
        ("Temperature", classify_temperature(m.get('temperature'))),
        ("Heart Rate", classify_pulse(m.get('pulse_rate'))),
        ("SpO\u2082", classify_spo2(m.get('spo2'))),
    ]
    known = [(name, ind) for name, ind in indicators if ind.status != "Unknown"]
    if not known:
        return {
            "status": "No readings", "color": GREY, "abnormal_findings": 0,
            "concerns": [], "advice": "No readings were captured. Please try again.",
        }
    concerns = [(name, ind) for name, ind in known if ind.status != "Normal"]
    if not concerns:
        return {
            "status": "Good", "color": GREEN, "abnormal_findings": 0,
            "concerns": [], "advice": "All readings look great. Keep it up!",
        }
    worst = max(concerns, key=lambda c: c[1].color == RED)
    if any(c[1].color == RED for c in concerns):
        status = "Needs Attention"
    else:
        status = "Fair"
    return {
        "status": status,
        "color": worst[1].color,
        "abnormal_findings": len(concerns),
        "concerns": concerns,
        "advice": f"{worst[0]}: {worst[1].note}",
    }


def format_results(measurements: dict) -> str:
    """Formatted summary of all values, classifications, and advice."""
    assessment = assess_health(measurements)
    lines = [f"Overall: {assessment['status']} "
             f"({assessment['abnormal_findings']} abnormal finding(s))"]
    for name, ind, value in [
        ("BMI", classify_bmi(measurements.get('bmi')), format_value(measurements.get('bmi'))),
        ("BP", classify_bp(measurements.get('systolic_bp'), measurements.get('diastolic_bp')),
         format_bp(measurements.get('systolic_bp'), measurements.get('diastolic_bp'))),
        ("Temp", classify_temperature(measurements.get('temperature')),
         format_value(measurements.get('temperature'), "\u00b0C")),
        ("Heart Rate", classify_pulse(measurements.get('pulse_rate')),
         format_value(measurements.get('pulse_rate'), "bpm", 0)),
        ("SpO\u2082", classify_spo2(measurements.get('spo2')),
         format_value(measurements.get('spo2'), "%", 0)),
    ]:
        lines.append(f"{name}: {value} - {ind.status}")
    for name, ind in assessment["concerns"]:
        lines.append(f"  * {name}: {ind.note}")
    lines.append(f"Advice: {assessment['advice']}")
    return "\n".join(lines)


if __name__ == '__main__':
    assert classify_bmi(22.0).status == "Normal"
    assert classify_bmi(31.0).status == "Obese Class I"
    assert classify_bp(125, 75).status == "Elevated"
    assert classify_bp(150, 95).status == "Stage 2 Hypertension"
    assert classify_temperature(38.5).status == "Fever (Moderate)"
    assert classify_pulse(55).status == "Bradycardia"
    assert classify_spo2(93).status == "Low (Mild)"
    assert classify_bmi(None).status == "Unknown"
    assert format_value(None, "cm") == "No reading"
    assert format_value(0, "cm") == "No reading"
    assert format_value(36.6, "\u00b0C") == "36.6 \u00b0C"
    assert format_value(72, "bpm", 0) == "72 bpm"
    assert format_bp(None, 80) == "No reading"
    assert format_bp(120, 80) == "120/80"
    assert assess_health({})['status'] == "No readings"

    good = assess_health({'bmi': 22.0, 'systolic_bp': 115, 'diastolic_bp': 75,
                          'temperature': 36.8, 'pulse_rate': 75, 'spo2': 98})
    assert good['status'] == "Good" and good['abnormal_findings'] == 0

    bad_measurements = {'bmi': 41.0, 'systolic_bp': 185, 'diastolic_bp': 125,
                        'temperature': 39.5, 'pulse_rate': 110, 'spo2': 82}
    bad = assess_health(bad_measurements)
    assert bad['status'] == "Needs Attention" and bad['abnormal_findings'] == 5
    print(format_results(bad_measurements))
    print("health_classifier self-check OK")

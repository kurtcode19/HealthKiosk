import time
import random
from config import Config

# ponytail: hardware libs are Pi-only. Import lazily so the app still runs
# (simulation mode) on dev machines and CI.

try:
    import RPi.GPIO as GPIO
    import board
    import adafruit_mlx90614
    _HAS_HARDWARE = True
except Exception:
    GPIO, board, adafruit_mlx90614 = None, None, None
    _HAS_HARDWARE = False


# ---------------------------------------------------------------- HX711 Driver

class HX711Driver:
    """Pure-Python RPi.GPIO synchronous 24-bit ADC driver for HX711."""

    def __init__(self, dout=5, pd_sck=6, gain=128):
        self.dout = dout
        self.pd_sck = pd_sck
        self.gain = gain
        self.offset = 0.0
        self.reference_unit = 1.0  # raw counts per kg
        if GPIO:
            GPIO.setup(self.pd_sck, GPIO.OUT)
            GPIO.setup(self.dout, GPIO.IN)
            GPIO.output(self.pd_sck, False)

    def is_ready(self):
        if not GPIO:
            return False
        return GPIO.input(self.dout) == 0

    def read_raw(self, timeout=1.0):
        if not GPIO:
            return None
        start = time.time()
        while not self.is_ready():
            if time.time() - start > timeout:
                return None
            time.sleep(0.001)

        raw = 0
        for _ in range(24):
            GPIO.output(self.pd_sck, True)
            raw = (raw << 1) | GPIO.input(self.dout)
            GPIO.output(self.pd_sck, False)

        # Pulse 25 sets Channel A, Gain 128 for next reading
        pulses = 1 if self.gain == 128 else (2 if self.gain == 32 else 3)
        for _ in range(pulses):
            GPIO.output(self.pd_sck, True)
            GPIO.output(self.pd_sck, False)

        if raw & 0x800000:
            raw -= 0x1000000
        return raw

    def read_average(self, times=5):
        vals = []
        for _ in range(times):
            v = self.read_raw()
            if v is not None:
                vals.append(v)
        return (sum(vals) / len(vals)) if vals else None

    def read_median(self, times=6):
        """Median of N counts: one foot-shifting spike never lands in a reading.

        Samples arrive as fast as the HX711 converts - 10/s on most boards
        (~0.6 s for 6). Set the chip's RATE pin for 80/s to cut that 8x;
        read_raw blocks until the next conversion, so no sleep is needed.
        """
        vals = []
        for _ in range(times):
            v = self.read_raw()
            if v is not None:
                vals.append(v)
        if not vals:
            return None
        vals.sort()
        return vals[len(vals) // 2]

    def read_trimmed(self, times=12, trim=0.2):
        """Mean of the middle samples: a spike cannot land, but noise still averages out.

        Median rejects spikes too, but throws away most of the samples and is
        noisier; a trimmed mean keeps ~60 % of them. Samples arrive 10/s on
        stock boards, so 12 samples is ~1.2 s.
        """
        vals = []
        for _ in range(times):
            v = self.read_raw()
            if v is None:
                break  # chip stopped answering: don't wait out the rest
            vals.append(v)
        if not vals:
            return None
        vals.sort()
        cut = int(len(vals) * trim)
        core = vals[cut:len(vals) - cut] if cut else vals
        return sum(core) / len(core)

    def tare(self, times=12):
        val = self.read_trimmed(times)
        if val is None:
            return None  # no sample: keep the old offset, let the caller retry
        self.offset = val
        return self.offset

    def read_units(self, times=12):
        val = self.read_trimmed(times)
        if val is None or not self.reference_unit:
            return None  # not calibrated: no kg to report
        return (val - self.offset) / self.reference_unit


# ------------------------------------------------------------ MAX30102

MAX30102_ADDRESS = 0x57
MAX30102_RATE_HZ = 100
# 18-bit ADC: samples near full scale mean the LED current is too high.
MAX30102_CLIP_COUNTS = 260000
# Ambient light through an uncovered sensor measured ~7k counts on this build;
# a fingertip sits far above this floor.
NO_FINGER_DC_IR = 20000
# Pulsatile amplitude as a percentage of DC. Below this the finger is loose.
PERFUSION_MIN_PERCENT = 0.1

# Agreement gates: engineering defaults, to be reviewed with real trials.
HEIGHT_PINGS = 9                 # pings per read
HEIGHT_MIN_PINGS = 7             # valid pings needed before a height is trusted
HEIGHT_AGREEMENT_CM = 1.0        # spread across the pings of one read
HEIGHT_CAL_AGREEMENT_CM = 1.0    # spread across the three calibration reads
TEMPERATURE_READS = 9            # one read = 9 object-temperature samples
TEMPERATURE_AGREEMENT_C = 0.2    # cluster width around the median
WEIGHT_READS = 18                # hard cap on windows (~28 s observed on the Pi)
WEIGHT_WINDOW_SAMPLES = 8        # samples per window (~1.5 s observed on the Pi)
WEIGHT_MAX_SPREAD_KG = 0.3       # largest agreeing cluster, not every window
WEIGHT_STEADY_WINDOWS = 8        # recent windows considered for the early exit
WEIGHT_STEADY_MIN = 6            # of those 8, this many must agree (~9 s)
WEIGHT_MIN_WINDOWS = 13          # fallback: 13 of 18 windows must agree
WEIGHT_MIN_KG = 20.0             # below this, nobody is fully on the scale
WEIGHT_EMPTY_WINDOWS = 4         # empty platform gives up after ~6 s
HX711_MIN_COUNTS = 1000          # a live bridge never sits this close to zero
PULSE_CAPTURE_SECONDS = 15.0     # longest wait for a stable pulse + SpO2
PULSE_CHUNK_SECONDS = 1.0        # live evaluation period
PULSE_WINDOW_SECONDS = 6.0       # rolling window handed to pulse_metrics
PULSE_STABLE_READS = 3           # consecutive agreeing evaluations to capture
PULSE_STABLE_BPM = 3             # pulse spread across those evaluations
PULSE_STABLE_SPO2 = 2            # SpO2 spread across those evaluations
HEIGHT_SOUND_SPEED_20C = 343.0   # m/s, the HC-SR04 datasheet reference

_REG_INTR_ENABLE_1 = 0x02
_REG_INTR_ENABLE_2 = 0x03
_REG_FIFO_WR_PTR = 0x04
_REG_OVF_COUNTER = 0x05
_REG_FIFO_RD_PTR = 0x06
_REG_FIFO_DATA = 0x07
_REG_FIFO_CONFIG = 0x08
_REG_MODE_CONFIG = 0x09
_REG_SPO2_CONFIG = 0x0A
_REG_LED1_PA = 0x0C
_REG_LED2_PA = 0x0D
_REG_PART_ID = 0xFF


class MAX30102Driver:
    """Polled MAX30102 driver: 100 Hz red/IR FIFO samples over I2C.

    The INT pin is not wired on this build, so the FIFO pointers are polled
    instead of waiting for an interrupt.
    """

    def __init__(self, address=MAX30102_ADDRESS, bus=1, led_current=None):
        from smbus2 import SMBus  # lazy: not installed on dev boxes
        self.address = address
        self.bus = SMBus(bus)
        self._write(_REG_MODE_CONFIG, 0x40)  # reset
        time.sleep(0.1)
        if self.part_id() != 0x15:
            raise OSError('not a MAX30102')
        self._write(_REG_INTR_ENABLE_1, 0x00)  # polling, no interrupt pin
        self._write(_REG_INTR_ENABLE_2, 0x00)
        self._write(_REG_FIFO_WR_PTR, 0x00)
        self._write(_REG_OVF_COUNTER, 0x00)
        self._write(_REG_FIFO_RD_PTR, 0x00)
        self._write(_REG_FIFO_CONFIG, 0x10)  # no averaging, rollover on
        self._write(_REG_MODE_CONFIG, 0x03)  # SpO2: red + IR
        self._write(_REG_SPO2_CONFIG, 0x27)  # 4096 nA, 100 Hz, 411 us
        current = led_current if led_current is not None else Config.MAX30102_LED_CURRENT
        self.set_led_current(current)

    def _write(self, reg, value):
        self.bus.write_byte_data(self.address, reg, value)

    def part_id(self):
        """Live chip ID read: a cached object is not proof the sensor is there."""
        return self.bus.read_byte_data(self.address, _REG_PART_ID)

    def set_led_current(self, value):
        """LED drive in 0.2 mA steps (36 = 7.2 mA), clamped to the register."""
        value = max(0, min(255, int(value)))
        self._write(_REG_LED1_PA, value)
        self._write(_REG_LED2_PA, value)
        return value

    def drain(self):
        """Throw away whatever the FIFO already holds, so a read starts clean."""
        for _ in range(3):
            try:
                if not self._read_fifo():
                    return
            except Exception:
                return

    def _read_fifo(self):
        """New (red, ir) samples since the last read, oldest first."""
        write_ptr = self.bus.read_byte_data(self.address, _REG_FIFO_WR_PTR) & 0x1F
        read_ptr = self.bus.read_byte_data(self.address, _REG_FIFO_RD_PTR) & 0x1F
        count = (write_ptr - read_ptr) & 0x1F
        if not count:
            return []
        data = []
        for start in range(0, count, 5):  # SMBus block reads cap at 32 bytes
            take = min(5, count - start)
            data.extend(self.bus.read_i2c_block_data(
                self.address, _REG_FIFO_DATA, take * 6))
        samples = []
        for i in range(count):
            chunk = data[i * 6:i * 6 + 6]
            red = (chunk[0] << 16 | chunk[1] << 8 | chunk[2]) & 0x03FFFF
            ir = (chunk[3] << 16 | chunk[4] << 8 | chunk[5]) & 0x03FFFF
            samples.append((red, ir))
        self._write(_REG_FIFO_RD_PTR, write_ptr)
        return samples

    def collect(self, seconds=6.0, drain=True):
        """Raw samples for `seconds`; None when the sensor stops answering.

        drain=False keeps the FIFO stream running between chunks, for a live
        read that reuses the samples it already has.
        """
        if drain:
            self.drain()  # stale FIFO samples must not leak into a new reading
        samples = []
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                samples.extend(self._read_fifo())
            except Exception:
                return None
            time.sleep(0.05)  # FIFO holds 32 samples; 5 arrive per poll
        return samples

    def shutdown(self):
        try:
            self._write(_REG_MODE_CONFIG, 0x80)  # low-power standby
        except Exception:
            pass
        self.bus.close()


def _detrend(values, window):
    """Subtract a centred moving average, leaving the pulsatile AC signal."""
    n = len(values)
    half = window // 2
    out = []
    for i, value in enumerate(values):
        lo, hi = max(0, i - half), min(n, i + half + 1)
        out.append(value - sum(values[lo:hi]) / (hi - lo))
    return out


def _peaks(signal, rate):
    """Beat positions: local maxima above 30% of the strongest, 0.3 s apart."""
    if not signal:
        return []
    threshold = max(signal) * 0.3
    gap = int(rate * 0.3)
    found = []
    for i in range(1, len(signal) - 1):
        if (signal[i] >= signal[i - 1] and signal[i] > signal[i + 1]
                and signal[i] > threshold
                and (not found or i - found[-1] >= gap)):
            found.append(i)
    return found


def agreeing_median(values, spread, minimum=3):
    """Median of the largest cluster no wider than `spread`, or None.

    A median alone accepts three noisy samples as a reading; this needs
    `minimum` of them to actually agree before one is trusted.
    """
    values = sorted(v for v in values if v is not None)
    best = []
    for value in values:
        near = [v for v in values if abs(v - value) <= spread]
        if len(near) > len(best):
            best = near
    if len(best) < minimum:
        return None
    return best[len(best) // 2]


def spo2_from_ratio(ratio):
    """SpO2 percentage from the ratio-of-ratios R with the configured curve."""
    return (Config.SPO2_CAL_A * ratio * ratio
            + Config.SPO2_CAL_B * ratio + Config.SPO2_CAL_C)


def pulse_metrics(red, ir, rate=MAX30102_RATE_HZ):
    """Dict with pulse, SpO2, raw ratio R and the reason it failed (or None).

    Standard ratio-of-ratios: AC/DC per wavelength, then the configured
    calibration curve. The raw R is kept so a technician can pair it with a
    reference oximeter.
    """
    out = {'pulse': None, 'spo2': None, 'ratio': None,
           'perfusion': None, 'reason': None}
    n = min(len(red), len(ir))
    if n < rate * 3:  # too short to see at least four beats
        out['reason'] = 'weak signal'
        return out
    red, ir = red[:n], ir[:n]
    if max(red) >= MAX30102_CLIP_COUNTS or max(ir) >= MAX30102_CLIP_COUNTS:
        out['reason'] = 'saturated'
        return out
    dc_red, dc_ir = sum(red) / n, sum(ir) / n
    if dc_ir < NO_FINGER_DC_IR:  # no finger over the LED
        out['reason'] = 'no finger'
        return out

    window = max(3, int(rate * 0.75))
    ac_ir = _detrend(ir, window)
    rms_ir = (sum(v * v for v in ac_ir) / n) ** 0.5
    perfusion = rms_ir / dc_ir * 100 if dc_ir else 0.0
    out['perfusion'] = round(perfusion, 3)
    if not rms_ir or perfusion < PERFUSION_MIN_PERCENT:
        out['reason'] = 'weak signal'
        return out

    beats = _peaks(ac_ir, rate)
    if len(beats) < 4:
        out['reason'] = 'weak signal'
        return out
    intervals = [b - a for a, b in zip(beats, beats[1:])]
    median = sorted(intervals)[len(intervals) // 2]
    if not median:
        out['reason'] = 'weak signal'
        return out
    bpm = 60.0 * rate / median
    if not 30 <= bpm <= 250:
        out['reason'] = 'motion'
        return out
    mad = sorted(abs(i - median) for i in intervals)[len(intervals) // 2]
    if mad > median * 0.25:  # irregular: motion, not a clean pulse
        out['reason'] = 'motion'
        return out

    ac_red = _detrend(red, window)
    rms_red = (sum(v * v for v in ac_red) / n) ** 0.5
    ratio = (rms_red / dc_red) / (rms_ir / dc_ir)
    out['ratio'] = round(ratio, 4)
    out['pulse'] = round(bpm)
    spo2 = spo2_from_ratio(ratio)
    out['spo2'] = round(spo2)
    if not 70 <= spo2 <= 100:
        out['reason'] = 'weak signal'
        out['pulse'] = None
        out['spo2'] = None
    return out


def pulse_quality(red, ir, rate=MAX30102_RATE_HZ):
    """(pulse, SpO2, reason) from raw red/IR; reason is None on success."""
    m = pulse_metrics(red, ir, rate)
    return (m['pulse'], m['spo2'], m['reason'])


def pulse_spo2(red, ir, rate=MAX30102_RATE_HZ):
    """(pulse, SpO2) or (None, None); see pulse_quality for the reason."""
    pulse, spo2, _ = pulse_quality(red, ir, rate)
    return pulse, spo2


def linear_fit(points):
    """Least-squares y = slope*x + intercept from [(x, y), ...].

    Returns (slope, intercept) or None when fewer than two points or x has no
    spread (a single mass/distance cannot separate gain from offset).
    """
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 2:
        return None
    mean_x = sum(x for x, _ in pts) / len(pts)
    mean_y = sum(y for _, y in pts) / len(pts)
    sxx = sum((x - mean_x) ** 2 for x, _ in pts)
    if sxx <= 1e-9:
        return None
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in pts)
    slope = sxy / sxx
    return slope, mean_y - slope * mean_x


def quadratic_fit(points):
    """Least-squares y = a*x^2 + b*x + c from [(x, y), ...], or None.

    Needs three points spanning at least two distinct x values; a degenerate
    system (all one ratio) would invent a curve from noise.
    """
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 3 or len({round(x, 6) for x, _ in pts}) < 3:
        return None
    # Normal equations for the 3x3 system, solved by Gaussian elimination.
    rows = [[sum(x ** (i + j) for x, _ in pts) for j in range(3)]
            + [sum((x ** i) * y for x, y in pts)] for i in range(3)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-12:
            return None
        rows[col], rows[pivot] = rows[pivot], rows[col]
        div = rows[col][col]
        rows[col] = [v / div for v in rows[col]]
        for r in range(3):
            if r != col and rows[r][col]:
                factor = rows[r][col]
                rows[r] = [a - factor * b for a, b in zip(rows[r], rows[col])]
    # Rows are in [c, b, a] order (power 0 first); return the usual a, b, c.
    return rows[2][3], rows[1][3], rows[0][3]


def validation_stats(errors, target):
    """Summary of signed errors against a target tolerance.

    Returns n, bias (mean error), SD, MAE, RMSE, max absolute error and the
    pass rate (fraction within +/- target).
    """
    values = [float(e) for e in errors]
    n = len(values)
    if not n:
        return {'n': 0, 'bias': None, 'sd': None, 'mae': None, 'rmse': None,
                'max': None, 'pass_rate': None, 'target': target}
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / n
    return {
        'n': n,
        'bias': round(mean, 4),
        'sd': round(var ** 0.5, 4),
        'mae': round(sum(abs(v) for v in values) / n, 4),
        'rmse': round((sum(v * v for v in values) / n) ** 0.5, 4),
        'max': round(max(abs(v) for v in values), 4),
        'pass_rate': round(sum(1 for v in values if abs(v) <= target) / n, 4),
        'target': target,
    }


def stable_weight(samples, minimum=WEIGHT_MIN_WINDOWS,
                  max_spread=WEIGHT_MAX_SPREAD_KG):
    """Mean kg of the largest agreeing cluster, or None when moving/empty.

    A foot shift produces a few plausible outlier windows; requiring every
    window to agree threw away an otherwise good reading. A moving person
    still fails because too few windows land in one cluster. Under 1 kg means
    nobody is on the scale.
    """
    values = [v for v in samples if v is not None]
    if len(values) < minimum:
        return None
    center = agreeing_median(values, max_spread, minimum=minimum)
    if center is None:
        return None
    core = [v for v in values if abs(v - center) <= max_spread]
    kg = sum(core) / len(core)
    return round(kg, 1) if kg >= 1.0 else None


class SensorManager:
    """Reads height/weight/temperature/pulse/spO2 from the kiosk sensors.

    Runs the real hardware when available, otherwise returns realistic
    simulated readings so the whole flow works on a dev box.
    """

    def __init__(self):
        # Simulation only when explicitly asked for: a missing library must
        # not silently turn real sensors into fake numbers.
        self.GPIO = GPIO
        self.simulate = bool(Config.SIMULATE_SENSORS)
        self._gpio_ready = False
        self._weight_ema = 0.0

        # HC-SR04 ultrasonic height sensor
        self.TRIG = 14
        self.ECHO = 15
        # HX711 load cells
        self.HX711_DT = 5
        self.HX711_SCK = 6
        # BP monitor Start button relay (momentary contact)
        self.RELAY_PIN = Config.RELAY_PIN
        self._relay_on = (GPIO.LOW if Config.RELAY_ACTIVE_LOW else GPIO.HIGH) if GPIO else None
        self._relay_off = (GPIO.HIGH if Config.RELAY_ACTIVE_LOW else GPIO.LOW) if GPIO else None
        self._relay_ready = False
        self.mlx = None

        if not self.simulate and GPIO:
            try:
                GPIO.cleanup()
            except Exception:
                pass
            try:
                GPIO.setmode(GPIO.BCM)
                GPIO.setwarnings(False)
                GPIO.setup(self.TRIG, GPIO.OUT)
                GPIO.setup(self.ECHO, GPIO.IN)
                self._gpio_ready = True
            except Exception:
                self._gpio_ready = False
            if self._gpio_ready:
                try:
                    GPIO.setup(self.RELAY_PIN, GPIO.OUT, initial=self._relay_off)
                    self._relay_ready = True
                except Exception:
                    pass  # sensors still work; the BP step just gets no reading

        self._init_temperature()
        self._init_hx711()
        self._init_max30102()

    def _init_temperature(self):
        if self.simulate or not _HAS_HARDWARE:
            return
        try:
            self.i2c = board.I2C()
            self.mlx = adafruit_mlx90614.MLX90614(self.i2c)
        except Exception:
            self.mlx = None

    # ---------------------------------------------------------------- height

    def _ping_cm(self):
        """One temperature-compensated HC-SR04 echo in cm, or None.

        The speed of sound rises ~0.6 m/s per °C; a fixed 343 m/s is ~1.5 cm
        short at 60 cm when the room is 33 °C. The ambient sensor sits in the
        same housing as the HC-SR04, so its reading is the right correction.
        """
        GPIO.output(self.TRIG, False)
        time.sleep(0.06)          # let the previous echo die out
        GPIO.output(self.TRIG, True)
        time.sleep(0.00001)
        GPIO.output(self.TRIG, False)

        start = time.perf_counter()
        while GPIO.input(self.ECHO) == 0:
            if time.perf_counter() - start > 0.1:
                return None
        rise = time.perf_counter()
        while GPIO.input(self.ECHO) == 1:
            if time.perf_counter() - start > 0.1:
                return None
        seconds = time.perf_counter() - rise
        speed = HEIGHT_SOUND_SPEED_20C
        if Config.HEIGHT_TEMP_COMPENSATION:
            ambient = self.ambient_temperature()
            if ambient is not None and -10.0 <= ambient <= 60.0:
                speed = 331.3 + 0.606 * ambient
        return seconds * speed * 100.0 / 2.0

    def ambient_temperature(self):
        """MLX90614 ambient (°C), used for sound-speed compensation; None if absent."""
        if self.simulate or self.mlx is None:
            return None
        try:
            return float(self.mlx.ambient_temperature)
        except Exception:
            return None

    def _apply_distance_calibration(self, measured_cm):
        """Two-point sensor correction: true = scale * measured + offset."""
        return (Config.HEIGHT_DISTANCE_SCALE * measured_cm
                + Config.HEIGHT_DISTANCE_OFFSET)

    def _agreeing_distance(self):
        """Median ping distance (pre scale/offset), or None when the pings disagree."""
        if not self._gpio_ready:
            return None
        pings = [d for d in (self._ping_cm() for _ in range(HEIGHT_PINGS))
                 if d is not None and 10.0 < d < 400.0]
        if (len(pings) < HEIGHT_MIN_PINGS
                or max(pings) - min(pings) > HEIGHT_AGREEMENT_CM):
            return None
        return sorted(pings)[len(pings) // 2]

    def read_height(self):
        """Height in cm from the HC-SR04; None unless the pings agree.

        Nine pings, at least seven valid. A 1 cm spread means hair, a beam
        edge or an off-axis echo moved the result, so no height is returned
        and the user is asked to stand still again.
        """
        if self.simulate:
            return round(random.uniform(150.0, 180.0), 1) + Config.HEIGHT_OFFSET
        distance = self._agreeing_distance()
        if distance is None:
            return None
        distance = self._apply_distance_calibration(distance)
        height = Config.SENSOR_MOUNT_HEIGHT_CM - distance + Config.HEIGHT_OFFSET
        return round(height, 1) if height > 0 else None

    def capture_height_distance(self):
        """Median raw distance in cm for a calibration point, or None."""
        if self.simulate:
            return None
        return self._agreeing_distance()

    def calibrate_height(self, known_cm):
        """Tune HEIGHT_OFFSET against a person of known height (cm)."""
        if self.simulate or not self._gpio_ready:
            return None
        try:
            known_cm = float(known_cm)
        except (TypeError, ValueError):
            return None
        if not 50 <= known_cm <= 250:
            return None
        samples = [v for v in (self.read_height() for _ in range(3))
                   if v is not None]
        if len(samples) < 3 or max(samples) - min(samples) > HEIGHT_CAL_AGREEMENT_CM:
            return None
        current = sorted(samples)[len(samples) // 2]
        new_offset = Config.HEIGHT_OFFSET + (known_cm - current)
        return Config.set('HEIGHT_OFFSET', round(new_offset, 1))

    def calibrate_height_points(self, points):
        """Fit two or more (raw distance cm, true distance cm) points.

        A rigid target at two tape-measured distances separates scale from
        offset, which a single person-height offset cannot. Rejects a fit
        whose worst point is off by more than 0.5 cm. Separation is checked
        on the entered true distances: the uncalibrated sensor can compress
        the gap, which would reject a valid pair.
        """
        if self.simulate:
            return None
        try:
            pts = [(float(measured), float(true)) for measured, true in points]
        except (TypeError, ValueError):
            return None
        if len(pts) < 2 or max(y for _, y in pts) - min(y for _, y in pts) < 5.0:
            return None
        if any(not 20.0 <= true <= 250.0 for _, true in pts):
            return None
        fit = linear_fit(pts)
        if fit is None:
            return None
        scale, offset = fit
        if not 0.5 <= scale <= 1.5:
            return None
        residual = max(abs(scale * x + offset - y) for x, y in pts)
        if residual > 0.5:
            return None
        Config.set('HEIGHT_DISTANCE_SCALE', round(scale, 5))
        Config.set('HEIGHT_DISTANCE_OFFSET', round(offset, 3))
        Config.set('HEIGHT_TEMP_COMPENSATION', 1)
        return {'scale': round(scale, 5), 'offset': round(offset, 3),
                'residual_cm': round(residual, 3), 'points': len(pts)}


    # ---------------------------------------------------------------- weight

    def _init_hx711(self):
        self._hx711 = None
        if self.simulate or not _HAS_HARDWARE or not GPIO:
            return
        try:
            self._hx711 = HX711Driver(dout=self.HX711_DT, pd_sck=self.HX711_SCK)
            self._hx711.reference_unit = Config.HX711_REFERENCE_UNIT
            if Config.HX711_TARE_COUNTS != 0:
                # The technician's zero survives reboot; a blind boot tare would
                # swallow whatever happens to sit on the platform at power-up.
                self._hx711.offset = Config.HX711_TARE_COUNTS
            else:
                self._hx711.tare(times=5)  # first boot: assume empty platform
                Config.set('HX711_TARE_COUNTS', round(self._hx711.offset, 2))
        except Exception:
            self._hx711 = None

    def _read_serial_scale(self):
        """Weight in kg from a USB serial scale, only when its port is named.

        Not used on this build. An unnamed port must not be guessed: a UPS HAT
        or USB-serial adapter on ttyUSB would silently replace the HX711.
        """
        try:
            import serial
            port = getattr(Config, 'WEIGHT_SERIAL_PORT', '')
            if not port:
                return None
            ser = serial.Serial(port, 115200, timeout=1.5)
            ser.reset_input_buffer()
            ser.write(b'r')
            time.sleep(0.3)
            resp = ser.read(ser.in_waiting or 128).decode('utf-8', errors='ignore')
            ser.close()
            for line in resp.splitlines():
                if "Weight:" in line:
                    parts = line.split("Weight:")[1].strip().split()
                    if parts:
                        val = float(parts[0])
                        unit = parts[1] if len(parts) > 1 else 'g'
                        kg = (val / 1000.0) if unit == 'g' else val
                        return round(kg, 1)
        except Exception:
            return None
        return None

    def read_weight(self):
        """Weight in kg from a USB serial scale or HX711; None when neither answers."""
        if self.simulate:
            return round(random.uniform(45.0, 95.0), 1) * Config.WEIGHT_CALIBRATION

        serial_kg = self._read_serial_scale()
        if serial_kg is not None:
            return self._smooth_weight(serial_kg * Config.WEIGHT_CALIBRATION)

        if self._hx711 is not None:
            try:
                if not self._hx711.offset:  # never tared: counts are raw load mass
                    return None
                counts = self._hx711.read_trimmed()
                ref = self._hx711.reference_unit
                if counts is None or not ref:
                    return None
                kg = (counts - self._hx711.offset) / ref * Config.WEIGHT_CALIBRATION
                return self._smooth_weight(kg)
            except Exception:
                pass
        return None

    def _smooth_weight(self, kg):
        """Light EMA on the captured kg so one drifting sample never lands.

        Reading below 1 kg means nobody is on the scale: drop the previous
        value at once instead of easing toward zero. Display only - the
        measurement flow uses read_weight_stable().
        """
        if kg < 1.0:
            self._weight_ema = 0.0
            return 0.0
        self._weight_ema = kg if self._weight_ema < 1.0 else (
            0.4 * kg + 0.6 * self._weight_ema)
        return round(self._weight_ema, 1)

    def read_weight_stable(self, progress=None):
        """Final measurement weight in kg and why it failed, or (kg, None).

        Ends as soon as WEIGHT_STEADY_MIN of the last WEIGHT_STEADY_WINDOWS
        agree within 0.3 kg, so a few bad windows do not force the full cap.
        An empty platform gives up after WEIGHT_EMPTY_WINDOWS, and a platform
        that never settles falls back to the largest agreeing cluster over
        the 18-window cap. The EMA in read_weight() is display only.

        progress(kg, reason) is called after every window with the median of
        the last three windows, so the card can show the live weight. reason
        is 'no weight' until a body is on the platform.
        """
        if self.simulate:
            kg = self.read_weight()
            if progress is not None:
                progress((kg, None))
            return kg, None
        if self._hx711 is None:
            return None, 'not connected'
        try:
            if not self._hx711.offset:  # never tared: counts are raw load mass
                return None, 'not zeroed'
            ref = self._hx711.reference_unit
            if not ref:
                return None, 'not calibrated'
            kgs = []
            for _ in range(WEIGHT_READS):
                counts = self._hx711.read_trimmed(times=WEIGHT_WINDOW_SAMPLES)
                if counts is None:
                    continue  # one slow window must not discard the reading
                kgs.append((counts - self._hx711.offset) / ref
                           * Config.WEIGHT_CALIBRATION)
                if progress is not None:
                    recent = sorted(kgs[-3:])
                    shown = recent[len(recent) // 2]
                    progress((shown if shown >= WEIGHT_MIN_KG else None,
                              None if shown >= WEIGHT_MIN_KG else 'no weight'))
                if (len(kgs) >= WEIGHT_EMPTY_WINDOWS
                        and max(kgs) < WEIGHT_MIN_KG):
                    return None, 'no weight'  # empty platform: do not wait 18
                tail = kgs[-WEIGHT_STEADY_WINDOWS:]
                kg = stable_weight(tail, minimum=WEIGHT_STEADY_MIN,
                                   max_spread=WEIGHT_MAX_SPREAD_KG)
                if kg is not None and kg >= WEIGHT_MIN_KG:
                    return kg, None
        except Exception:
            return None, 'not connected'
        kg = stable_weight(kgs, minimum=WEIGHT_MIN_WINDOWS,
                           max_spread=WEIGHT_MAX_SPREAD_KG)
        if kg is not None and kg >= WEIGHT_MIN_KG:
            return kg, None
        if not kgs or max(kgs) < WEIGHT_MIN_KG:
            return None, 'no weight'
        return None, 'moving'

    def capture_weight_counts(self):
        """Stable raw HX711 counts for one calibration point, or None."""
        if self.simulate or self._hx711 is None:
            return None
        try:
            if not self._hx711.is_ready():
                return None
            first = self._hx711.read_trimmed(times=12)
            time.sleep(0.8)
            second = self._hx711.read_trimmed(times=12)
        except Exception:
            return None
        if first is None or second is None:
            return None
        # The same mass must give the same counts twice: otherwise it moved.
        if abs(first - second) > max(1000.0, abs(first) * 0.0005):
            return None
        return (first + second) / 2.0

    def calibrate_weight_points(self, points):
        """Fit counts = slope * kg + intercept from [(kg, counts), ...].

        Two or more masses spread over at least 5 kg separate gain from zero
        offset; a single mass cannot. Rejects a fit whose worst point is off
        by more than 0.15 kg, so a slipping weight never gets stored.
        """
        if self.simulate or self._hx711 is None:
            return None
        try:
            pts = [(float(kg), float(counts)) for kg, counts in points]
        except (TypeError, ValueError):
            return None
        if len(pts) < 2 or max(kg for kg, _ in pts) - min(kg for kg, _ in pts) < 5.0:
            return None
        if any(not 1.0 <= kg <= 300.0 for kg, _ in pts):
            return None
        fit = linear_fit(pts)
        if fit is None:
            return None
        slope, intercept = fit
        if not 50.0 <= abs(slope) <= 1_000_000.0:
            return None
        residual_kg = max(abs((slope * kg + intercept - counts) / slope)
                          for kg, counts in pts)
        if residual_kg > 0.15:
            return None
        self._hx711.reference_unit = slope
        self._hx711.offset = intercept
        Config.set('HX711_REFERENCE_UNIT', round(slope, 4))
        Config.set('HX711_TARE_COUNTS', round(intercept, 2))
        Config.set('WEIGHT_CALIBRATION', 1.0)
        return {'slope': round(slope, 4), 'offset': round(intercept, 2),
                'residual_kg': round(residual_kg, 3), 'points': len(pts)}


    def weight_ready(self):
        """True when the HX711 is answering; never blocks on a read."""
        if self.simulate or self._hx711 is None:
            return False
        try:
            return self._hx711.is_ready()
        except Exception:
            return False

    def tare_weight(self):
        """Zero the empty scale. Returns the new offset, or None if not ready."""
        if self.simulate or self._hx711 is None:
            return None
        try:
            if not self._hx711.is_ready():
                return None
            off = self._hx711.tare(times=10)
            if off is not None:
                Config.set('HX711_TARE_COUNTS', round(off, 2))
            return off
        except Exception:
            return None

    def calibrate_weight(self, known_kg):
        """Two-point HX711 calibration with a known mass on the scale.

        Zero the empty scale first (Zero scale button or boot tare), then put
        the known mass on and call this. The stored counts-per-kg survives a
        reboot, so the kiosk reports kilograms straight away next time.
        """
        if self.simulate or self._hx711 is None:
            return None
        try:
            known_kg = float(known_kg)
        except (TypeError, ValueError):
            return None
        if not 1.0 <= known_kg <= 300.0:
            return None
        try:
            first = self._hx711.read_trimmed(times=12)
            time.sleep(1.0)
            second = self._hx711.read_trimmed(times=12)
        except Exception:
            return None
        if first is None or second is None:
            return None
        counts_first = first - self._hx711.offset
        if abs(counts_first) < HX711_MIN_COUNTS:  # nothing on the scale
            return None
        # The same mass must give the same counts per kg twice in a row;
        # if it does not, the mass is moving and the calibration is noise.
        ref_first = counts_first / known_kg
        ref_second = (second - self._hx711.offset) / known_kg
        if abs(ref_first - ref_second) > 0.01 * abs(ref_first):
            return None
        reference_unit = (ref_first + ref_second) / 2
        if not 50.0 <= abs(reference_unit) <= 1000000.0:  # implausible cell/gain
            return None
        self._hx711.reference_unit = reference_unit
        Config.set('HX711_REFERENCE_UNIT', round(reference_unit, 4))
        Config.set('WEIGHT_CALIBRATION', 1.0)  # counts now convert to kg directly
        Config.set('HX711_TARE_COUNTS', round(self._hx711.offset, 2))
        return round(known_kg, 1)

    # ------------------------------------------------------------ temperature

    def _read_temperature_raw(self):
        """Stable raw object temperature (°C, no gain/offset), or None."""
        if self.mlx is None:
            return None
        try:
            temps = [self.mlx.object_temperature for _ in range(TEMPERATURE_READS)]
        except Exception:
            return None
        return agreeing_median(temps, TEMPERATURE_AGREEMENT_C)

    def read_temperature(self):
        """Object temperature in °C from the MLX90614; None when it does not answer."""
        if self.simulate:
            return round(random.uniform(36.0, 37.8), 1) + Config.TEMPERATURE_OFFSET
        raw = self._read_temperature_raw()
        if raw is None:  # distance/aim moved between reads: ask again
            return None
        return round(raw * Config.TEMPERATURE_GAIN + Config.TEMPERATURE_OFFSET, 1)

    def calibrate_temperature(self, known_c):
        """Tune TEMPERATURE_OFFSET against a reference thermometer (°C)."""
        if self.simulate or self.mlx is None:
            return None
        try:
            known_c = float(known_c)
        except (TypeError, ValueError):
            return None
        if not 20 <= known_c <= 45:
            return None
        samples = [v for v in (self._read_temperature_raw() for _ in range(3))
                   if v is not None]
        if len(samples) < 3:
            return None
        current = agreeing_median(samples, TEMPERATURE_AGREEMENT_C)
        if current is None:  # the three reads disagreed: no offset from noise
            return None
        new_offset = Config.TEMPERATURE_OFFSET + (
            known_c - current * Config.TEMPERATURE_GAIN)
        return Config.set('TEMPERATURE_OFFSET', round(new_offset, 2))

    def calibrate_temperature_points(self, points):
        """Fit true = gain * raw + offset from [(raw °C, reference °C), ...].

        Two points 5 °C apart separate gain from offset. Rejects a fit whose
        worst point is off by more than 0.15 °C.
        """
        if self.simulate or self.mlx is None:
            return None
        try:
            pts = [(float(raw), float(true)) for raw, true in points]
        except (TypeError, ValueError):
            return None
        if len(pts) < 2 or max(x for x, _ in pts) - min(x for x, _ in pts) < 5.0:
            return None
        if any(not 20.0 <= v <= 45.0 for pair in pts for v in pair):
            return None
        fit = linear_fit(pts)
        if fit is None:
            return None
        gain, offset = fit
        if not 0.5 <= gain <= 2.0:
            return None
        residual = max(abs(gain * x + offset - y) for x, y in pts)
        if residual > 0.15:
            return None
        Config.set('TEMPERATURE_GAIN', round(gain, 5))
        Config.set('TEMPERATURE_OFFSET', round(offset, 3))
        return {'gain': round(gain, 5), 'offset': round(offset, 3),
                'residual_c': round(residual, 3), 'points': len(pts)}


    # ---------------------------------------------------------------- pulse

    def _init_max30102(self):
        self._max30102 = None
        if self.simulate:
            return
        try:
            self._max30102 = MAX30102Driver()
        except Exception:
            pass  # missing smbus2 or board: the check reports the wiring fault

    def read_pulse_metrics(self):
        """Full pulse/SpO2 metrics dict from a ~15 s MAX30102 capture."""
        if self.simulate:
            return {'pulse': random.randint(60, 100),
                    'spo2': random.randint(95, 99), 'ratio': round(random.uniform(0.5, 0.8), 4),
                    'perfusion': round(random.uniform(1.0, 4.0), 3), 'reason': None}
        if self._max30102 is None:
            return {'pulse': None, 'spo2': None, 'ratio': None,
                    'perfusion': None, 'reason': 'not connected'}
        samples = self._max30102.collect(seconds=PULSE_CAPTURE_SECONDS)
        if samples is None:
            return {'pulse': None, 'spo2': None, 'ratio': None,
                    'perfusion': None, 'reason': 'not connected'}
        if not samples:
            return {'pulse': None, 'spo2': None, 'ratio': None,
                    'perfusion': None, 'reason': 'no finger'}
        return pulse_metrics([s[0] for s in samples], [s[1] for s in samples])

    def read_pulse_quality(self):
        """(pulse_rate, spo2, reason) from MAX30102; reason None on success."""
        m = self.read_pulse_metrics()
        return (m['pulse'], m['spo2'], m['reason'])

    def read_pulse_stable(self, progress=None, cancel=None):
        """(pulse, SpO2, reason) once the signal is genuinely stable.

        Streams the MAX30102 in PULSE_CHUNK_SECONDS chunks and re-evaluates a
        rolling PULSE_WINDOW_SECONDS window, instead of trusting one 15 s
        capture. Only PULSE_STABLE_READS evaluations in a row that agree on
        both pulse and SpO2 are captured. progress(pulse, spo2, reason) is
        called after each chunk so the card can show the live reading.
        """
        if self.simulate:
            pulse, spo2, reason = self.read_pulse_quality()
            if progress is not None:
                progress((pulse, spo2, reason))
            return pulse, spo2, reason
        if self._max30102 is None:
            return None, None, 'not connected'
        buffer = []
        stable = []
        last = None
        try:
            self._max30102.drain()
            deadline = time.monotonic() + PULSE_CAPTURE_SECONDS
            while time.monotonic() < deadline:
                if cancel is not None and cancel.is_set():
                    return None, None, 'cancelled'
                samples = self._max30102.collect(
                    seconds=PULSE_CHUNK_SECONDS, drain=False)
                if samples is None:
                    return None, None, 'not connected'
                buffer.extend(samples)
                buffer = buffer[-int(MAX30102_RATE_HZ * PULSE_WINDOW_SECONDS):]
                m = pulse_metrics([s[0] for s in buffer],
                                  [s[1] for s in buffer])
                last = m
                if progress is not None:
                    progress((m['pulse'], m['spo2'], m['reason']))
                if m['reason'] is None:
                    stable.append((m['pulse'], m['spo2']))
                    recent = stable[-PULSE_STABLE_READS:]
                    pulses = [p for p, _ in recent]
                    spo2s = [s for _, s in recent]
                    if (len(recent) == PULSE_STABLE_READS
                            and max(pulses) - min(pulses) <= PULSE_STABLE_BPM
                            and max(spo2s) - min(spo2s) <= PULSE_STABLE_SPO2):
                        return m['pulse'], m['spo2'], None
                else:
                    stable.clear()  # one bad chunk restarts the run
        except Exception:
            return None, None, 'not connected'
        if last is not None and last['reason'] is None:
            return None, None, 'unstable'  # good chunks, never three in a row
        return None, None, (last['reason'] if last else 'no finger')

    def restore_calibration(self, sensor, kind, params):
        """Re-apply a saved fit from calibration history.

        Simulation refuses: a dev box must never write a real kiosk's
        calibration. Validates the stored numbers again so a corrupted row
        cannot put an absurd gain on the scale.
        """
        if self.simulate:
            return None
        try:
            params = dict(params)
            if sensor == 'Weight' and kind == 'linear_fit':
                slope, offset = float(params['slope']), float(params['offset'])
                if not 50.0 <= abs(slope) <= 1_000_000.0:
                    return None
                if self._hx711 is not None:
                    self._hx711.reference_unit = slope
                    self._hx711.offset = offset
                Config.set('HX711_REFERENCE_UNIT', round(slope, 4))
                Config.set('HX711_TARE_COUNTS', round(offset, 2))
                Config.set('WEIGHT_CALIBRATION', 1.0)
                return params
            if sensor == 'Height' and kind == 'distance_fit':
                scale, offset = float(params['scale']), float(params['offset'])
                if not 0.5 <= scale <= 1.5:
                    return None
                Config.set('HEIGHT_DISTANCE_SCALE', round(scale, 5))
                Config.set('HEIGHT_DISTANCE_OFFSET', round(offset, 3))
                Config.set('HEIGHT_TEMP_COMPENSATION', 1)
                return params
            if sensor == 'Height' and kind == 'height_offset':
                offset = float(params['offset'])
                if not -100.0 <= offset <= 100.0:
                    return None
                Config.set('HEIGHT_OFFSET', round(offset, 1))
                return params
            if sensor == 'Temperature' and kind == 'gain_offset':
                gain, offset = float(params['gain']), float(params['offset'])
                if not 0.5 <= gain <= 2.0:
                    return None
                Config.set('TEMPERATURE_GAIN', round(gain, 5))
                Config.set('TEMPERATURE_OFFSET', round(offset, 3))
                return params
            if sensor == 'SpO2' and kind == 'quadratic_fit':
                a, b, c = float(params['a']), float(params['b']), float(params['c'])
                Config.set('SPO2_CAL_A', round(a, 5))
                Config.set('SPO2_CAL_B', round(b, 5))
                Config.set('SPO2_CAL_C', round(c, 5))
                return params
        except (TypeError, ValueError, KeyError):
            return None
        return None

    def capture_spo2_point(self):
        """(ratio R, pulse) from one capture; R is None when the signal failed."""
        m = self.read_pulse_metrics()
        return (m['ratio'], m['pulse'])

    def fit_spo2_curve(self, points):
        """Fit SpO2 = A*R^2 + B*R + C from [(R, reference SpO2), ...].

        Spot-check calibration only: three paired points from a reference
        oximeter. Rejects a fit whose worst point is off by more than 3.5
        percentage points or whose curve is flat/inverted at the data.
        """
        if self.simulate:
            return None
        try:
            pts = [(float(r), float(spo2)) for r, spo2 in points]
        except (TypeError, ValueError):
            return None
        if len(pts) < 3 or any(not 0.2 <= r <= 2.5 for r, _ in pts):
            return None
        if any(not 70.0 <= s <= 100.0 for _, s in pts):
            return None
        fit = quadratic_fit(pts)
        if fit is None:
            return None
        a, b, c = fit
        residual = max(abs(a * r * r + b * r + c - s) for r, s in pts)
        if residual > 3.5:
            return None
        Config.set('SPO2_CAL_A', round(a, 5))
        Config.set('SPO2_CAL_B', round(b, 5))
        Config.set('SPO2_CAL_C', round(c, 5))
        return {'a': round(a, 5), 'b': round(b, 5), 'c': round(c, 5),
                'residual': round(residual, 3), 'points': len(pts)}


    def read_pulse_oximeter(self):
        """(pulse_rate, spo2) from MAX30102; (None, None) when unavailable."""
        pulse, spo2, _ = self.read_pulse_quality()
        return (pulse, spo2)

    def set_pulse_led_current(self, value):
        """Apply and persist the MAX30102 LED drive; None when not connected."""
        if self.simulate or self._max30102 is None:
            return None
        try:
            value = self._max30102.set_led_current(value)
        except Exception:
            return None
        Config.set('MAX30102_LED_CURRENT', value)
        return value

    # ----------------------------------------------------------- self-check

    def check_sensors(self):
        """Probe every device the kiosk reads. Never raises.

        Returns [(name, ok, detail)]: ok means a reading is possible now, and
        detail is the one line a technician needs to fix it.
        """
        return [self._check_height(), self._check_weight(),
                self._check_temperature(), self._check_pulse(),
                self._check_relay()]

    def _check_height(self):
        if self.simulate:
            return ('Height', True, 'Simulated')
        if not self._gpio_ready:
            return ('Height', False, 'GPIO not initialised - is RPi.GPIO installed?')
        try:
            cm = self.read_height()
        except Exception:
            cm = None
        if cm is None:
            return ('Height', False,
                    'No echo - check TRIG GPIO14, ECHO GPIO15 and the 1k/2k divider')
        return ('Height', True, f'HC-SR04 responds ({cm:.1f} cm)')

    def _check_weight(self):
        if self.simulate:
            return ('Weight', True, 'Simulated')
        if self._hx711 is None:
            return ('Weight', False,
                    'HX711 not detected - check DT GPIO5, SCK GPIO6 and 3.3V')
        try:
            raw = self._hx711.read_trimmed(times=3)
        except Exception:
            raw = None
        if raw is None:
            return ('Weight', False, 'HX711 not ready - check the load cell wiring')
        if abs(raw) < HX711_MIN_COUNTS or abs(raw) >= 0x7FFFFF:
            return ('Weight', False,
                    f'HX711 reads no load-cell signal ({raw:.0f} counts) - '
                    'check the load cell wiring')
        if not self._hx711.reference_unit:
            return ('Weight', False,
                    'HX711 connected but not calibrated - open Calibration')
        return ('Weight', True, f'HX711 connected ({raw:.0f} counts)')

    def _check_temperature(self):
        if self.simulate:
            return ('Temperature', True, 'Simulated')
        if self.mlx is None:
            return ('Temperature', False,
                    'MLX90614 not found on I2C - check SDA GPIO2, SCL GPIO3 and 3.3V')
        try:
            ambient = float(self.mlx.ambient_temperature)
            object_c = float(self.mlx.object_temperature)
        except Exception:
            return ('Temperature', False, 'MLX90614 is not answering on I2C')
        if not (-40.0 <= ambient <= 125.0 and -70.0 <= object_c <= 380.0):
            return ('Temperature', False, 'MLX90614 readings are out of range')
        return ('Temperature', True,
                f'MLX90614 connected ({ambient:.1f} C ambient, {object_c:.1f} C object)')

    def _check_pulse(self):
        if self.simulate:
            return ('Pulse/SpO2', True, 'Simulated')
        if self._max30102 is None:
            return ('Pulse/SpO2', False,
                    'MAX30102 not found on I2C - check SDA GPIO2, SCL GPIO3 and 3.3V')
        try:
            part = self._max30102.part_id()
        except Exception:
            return ('Pulse/SpO2', False, 'MAX30102 is not answering on I2C')
        if part != 0x15:
            shown = f'0x{part:02X}' if isinstance(part, int) else repr(part)
            return ('Pulse/SpO2', False,
                    f'MAX30102 answered with ID {shown} - expected 0x15')
        return ('Pulse/SpO2', True, 'MAX30102 connected (ID 0x15)')

    def _check_relay(self):
        if self.simulate:
            return ('BP relay', True, 'Simulated')
        if not self._relay_ready:
            return ('BP relay', False,
                    f'GPIO {Config.RELAY_PIN} not configured - check BCM 23 / pin 16')
        polarity = 'low' if Config.RELAY_ACTIVE_LOW else 'high'
        return ('BP relay', True,
                f'Configured on BCM {Config.RELAY_PIN} (active {polarity}; run --relay to test)')

    # ------------------------------------------------------------- BP relay

    def press_bp_start(self):
        """Press the BP monitor's Start button through the relay.

        Same pulse as the bench sketch: active-low for RELAY_PULSE_SECONDS,
        then released even if the sleep is interrupted. Simulation keeps the
        flow but skips the 5s wait.
        """
        if not self._relay_ready or not self.GPIO:
            time.sleep(0.2)
            return False
        try:
            self.GPIO.output(self.RELAY_PIN, self._relay_on)
            time.sleep(Config.RELAY_PULSE_SECONDS)
        finally:
            self.GPIO.output(self.RELAY_PIN, self._relay_off)
        return True

    def cleanup(self):
        if self._max30102 is not None:
            try:
                self._max30102.shutdown()
            except Exception:
                pass
        if not self.simulate and self.GPIO:
            try:
                if self._relay_ready:
                    self.GPIO.output(self.RELAY_PIN, self._relay_off)
                self.GPIO.cleanup()
            except Exception:
                pass


def print_checks(rows):
    """One line per device, for the journal and the bench terminal."""
    for name, ok, detail in rows:
        print(f"  {'OK  ' if ok else 'FAIL'}  {name:<12} {detail}")


if __name__ == '__main__':
    import sys

    sm = SensorManager()
    if '--check' in sys.argv[1:]:
        rows = sm.check_sensors()
        try:
            from ocr_processor import OCRProcessor, camera_status
            rows.append(camera_status(OCRProcessor()))
        except Exception as exc:
            rows.append(('BP camera', False, f'check failed: {exc}'))
        print(f"Sensor check ({'simulation' if sm.simulate else 'hardware'}):")
        print_checks(rows)
        bad = [name for name, ok, _ in rows if not ok]
        print(f"{len(rows) - len(bad)}/{len(rows)} OK"
              + (f" - not ready: {', '.join(bad)}" if bad else ''))
        sm.cleanup()
        raise SystemExit(0)
    if '--relay' in sys.argv[1:]:
        fired = sm.press_bp_start()
        print('relay pin %d %s; active %s, %.1fs' % (
            Config.RELAY_PIN, 'pulsed' if fired else 'not configured (no GPIO)',
            'low' if Config.RELAY_ACTIVE_LOW else 'high', Config.RELAY_PULSE_SECONDS))
        sm.cleanup()
        raise SystemExit(0)
    if not sm.simulate:
        print("Hardware mode: run 'sensor_manager.py --check' for the sensor status.")
        sm.cleanup()
        raise SystemExit(0)
    checks = [
        ('height', 120.0, 210.0),
        ('weight', 20.0, 250.0),
        ('temperature', 34.0, 43.0),
        ('pulse_ox', 30, 220),
    ]
    for name, lo, hi in checks:
        if name == 'pulse_ox':
            pulse, spo2 = sm.read_pulse_oximeter()
            print('pulse_ox pulse=%d spo2=%d' % (pulse, spo2))
            assert lo <= pulse <= hi and 90 <= spo2 <= 100
        else:
            v = getattr(sm, 'read_' + name)()
            print(name, v)
            assert lo <= v <= hi
    sm.cleanup()
    print('SensorManager self-check OK')
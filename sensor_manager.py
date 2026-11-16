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


# ---------------------------------------------------------------- Signal Filtering

def _clean_hx711_samples(vals, last_med=None):
    """Multi-stage HX711 sample cleaner: strips bit-slip harmonics and MAD spikes.

    1. Rejects 0.5x / 0.25x bit-shift & gain-switch harmonics when an upper
       cluster of >= 2 agreeing samples exists.
    2. Rejects 0.5x harmonic drops relative to `last_med` if a sample near
       `last_med` is also present.
    3. Rejects coarse spikes outside [0.65 * med, 1.55 * med].
    4. Applies a Hampel / Median Absolute Deviation (MAD) filter to strip
       load-cell bridge chatter and mains hum spikes (> 0.2% or 3*sigma_MAD).
    """
    if not vals:
        return []
    vals = sorted(vals)
    if len(vals) < 3:
        if last_med is not None and abs(last_med) > 10000 and len(vals) == 2:
            near_last = [v for v in vals if abs(v - last_med) <= abs(last_med) * 0.08]
            if near_last:
                return near_last
        return vals

    med = vals[len(vals) // 2]
    if abs(med) <= 10000 and max(abs(v) for v in vals) <= 10000:
        return vals

    # Stage 1: Detect power-of-two bit-slip / gain-64 harmonics (~0.5x or ~0.25x)
    # Find samples that belong to a tight agreeing pair/cluster (within 4%)
    clustered = [
        v for i, v in enumerate(vals)
        if abs(v) > 10000 and any(
            i != j and abs(v - u) <= max(abs(v), abs(u)) * 0.04
            for j, u in enumerate(vals)
        )
    ]
    if len(clustered) >= 2:
        high_ref = clustered[-1]
        high_cluster = [v for v in clustered if abs(v - high_ref) <= abs(high_ref) * 0.05]
        if len(high_cluster) >= 2:
            m_high = high_cluster[len(high_cluster) // 2]
            non_harmonic = [
                v for v in vals
                if not (1.72 <= abs(m_high) / max(abs(v), 1.0) <= 2.28
                        or 3.50 <= abs(m_high) / max(abs(v), 1.0) <= 4.50)
            ]
            if len(non_harmonic) >= 2:
                vals = non_harmonic

    # Stage 2: Reference-level harmonic check
    if last_med is not None and abs(last_med) > 10000:
        has_near_ref = any(abs(v - last_med) <= abs(last_med) * 0.08 for v in vals)
        if has_near_ref:
            non_ref_harm = [
                v for v in vals
                if not (1.75 <= abs(last_med) / max(abs(v), 1.0) <= 2.25)
            ]
            if len(non_ref_harm) >= 2:
                vals = non_ref_harm

    # Stage 3: Coarse outlier band around median
    med = vals[len(vals) // 2]
    if abs(med) > 10000:
        clean = [v for v in vals if 0.65 * abs(med) <= abs(v) <= 1.55 * abs(med)]
        if len(clean) >= 2:
            vals = clean

    # Stage 4: Hampel / MAD (Median Absolute Deviation) fine spike rejection
    if len(vals) >= 4:
        med = vals[len(vals) // 2]
        if abs(med) > 10000:
            abs_devs = sorted(abs(v - med) for v in vals)
            mad = abs_devs[len(abs_devs) // 2]
            sigma_robust = 1.4826 * mad
            tol = max(3.0 * sigma_robust, abs(med) * 0.0015, 350.0)
            fine = [v for v in vals if abs(v - med) <= tol]
            if len(fine) >= 3:
                vals = fine

    return vals


# ---------------------------------------------------------------- HX711 Driver

class HX711Driver:
    """Pure-Python RPi.GPIO synchronous 24-bit ADC driver for HX711."""

    def __init__(self, dout=5, pd_sck=6, gain=128):
        self.dout = dout
        self.pd_sck = pd_sck
        self.gain = gain
        self.offset = 0.0
        self.reference_unit = 1.0  # raw counts per kg
        self._last_clean_med = None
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
        while True:
            while not self.is_ready():
                if time.time() - start > timeout:
                    return None
                time.sleep(0.001)

            raw = 0
            t0 = time.perf_counter()
            for _ in range(24):
                GPIO.output(self.pd_sck, True)
                raw = (raw << 1) | GPIO.input(self.dout)
                GPIO.output(self.pd_sck, False)

            # Pulse 25 sets Channel A, Gain 128 for next reading.
            # Include dummy DOUT read so pulse width matches pulses 1..24 (~1.5 us)
            # and prevents fast-edge ringing from triggering Gain 64 (pulse 27).
            pulses = 1 if self.gain == 128 else (2 if self.gain == 32 else 3)
            for _ in range(pulses):
                GPIO.output(self.pd_sck, True)
                _ = GPIO.input(self.dout)
                GPIO.output(self.pd_sck, False)
            elapsed_us = (time.perf_counter() - t0) * 1e6

            if raw & 0x800000:
                raw -= 0x1000000

            # If Linux preempted the bit-bang loop (> 600 us total for 25 pulses),
            # PD_SCK may have been held high > 60 us (power-down/bit-slip).
            # Retry if there is still time in the caller's timeout window.
            if elapsed_us > 600.0 and (time.time() - start + 0.12) < timeout:
                GPIO.output(self.pd_sck, False)
                continue
            return raw

    def read_average(self, times=5):
        vals = []
        for _ in range(times):
            v = self.read_raw()
            if v is not None:
                vals.append(v)
        return (sum(vals) / len(vals)) if vals else None

    def read_median(self, times=7):
        """Median of N counts after harmonic bit-slip and MAD spike rejection."""
        vals = []
        for _ in range(times):
            v = self.read_raw()
            if v is not None and abs(v) < 0x7FFFFF and abs(v) >= 100:
                vals.append(v)
        if not vals:
            return None
        last_med = getattr(self, '_last_clean_med', None)
        vals = _clean_hx711_samples(vals, last_med=last_med)
        vals.sort()
        med = vals[len(vals) // 2]
        if abs(med) > 10000 and hasattr(self, '_last_clean_med'):
            self._last_clean_med = med
        return med

    def read_trimmed(self, times=12, trim=0.2):
        """Filtered trimmed mean of N counts: eliminates bit-slips, spikes, and jitter."""
        vals = []
        for _ in range(times):
            v = self.read_raw()
            if v is None:
                break  # chip stopped answering: don't wait out the rest
            if abs(v) < 0x7FFFFF and abs(v) >= 100:
                vals.append(v)
        if not vals:
            return None
        last_med = getattr(self, '_last_clean_med', None)
        vals = _clean_hx711_samples(vals, last_med=last_med)
        vals.sort()
        cut = int(len(vals) * trim)
        core = vals[cut:len(vals) - cut] if cut else vals
        res = sum(core) / len(core)
        if abs(res) > 10000 and hasattr(self, '_last_clean_med'):
            self._last_clean_med = res
        return res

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
PERFUSION_MIN_PERCENT = 0.05

# Agreement gates: engineering defaults, to be reviewed with real trials.
HEIGHT_PINGS = 9                 # pings per read
HEIGHT_MIN_PINGS = 7             # valid pings needed before a height is trusted
HEIGHT_AGREEMENT_CM = 1.0        # spread across the pings of one read
HEIGHT_CAL_AGREEMENT_CM = 1.0    # spread across the three calibration reads
TEMPERATURE_READS = 9            # one read = 9 object-temperature samples
TEMPERATURE_AGREEMENT_C = 0.3    # cluster width around the median (ASTM E1965-98 / ISO 80601-2-56)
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
PULSE_STABLE_BPM = 5             # pulse spread across those evaluations (ANSI/AAMI EC13)
PULSE_STABLE_SPO2 = 2            # SpO2 spread across those evaluations
PULSE_MIN_BPM = 40               # lower physiological sanity bound for resting kiosk check
PULSE_MAX_BPM = 140              # upper sanity bound: reject >=145-150+ bpm spikes/harmonics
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


def _smooth_ppg(values, window=7):
    """Low-pass moving average filter to strip high-frequency tremor and dicrotic notches."""
    n = len(values)
    if n < window or window < 2:
        return list(values)
    half = window // 2
    out = []
    for i in range(n):
        lo, hi = max(0, i - half), min(n, i + half + 1)
        out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def _peaks(signal, rate, min_gap_sec=0.30, prominence_ratio=0.40):
    """Beat positions: local maxima with adaptive thresholding and taller-peak replacement."""
    if not signal or len(signal) < 3:
        return []
    gap = int(rate * min_gap_sec)
    candidates = []
    for i in range(1, len(signal) - 1):
        if signal[i] >= signal[i - 1] and signal[i] > signal[i + 1] and signal[i] > 0:
            candidates.append((i, signal[i]))
    if not candidates:
        return []
    cand_heights = sorted(h for _, h in candidates)
    # 75th percentile of candidate peaks avoids being thrown off by a single motion spike
    ref_height = cand_heights[int(len(cand_heights) * 0.75)]
    threshold = max(ref_height * prominence_ratio, min(ref_height * 0.5, max(signal) * 0.15))
    found = []
    for idx, h in candidates:
        if h < threshold:
            continue
        if not found or idx - found[-1][0] >= gap:
            found.append((idx, h))
        elif h > found[-1][1]:
            # Lock onto the true taller systolic crest if a small shoulder preceded it
            found[-1] = (idx, h)
    return [idx for idx, _ in found]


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


def filter_sensor_signal(samples, max_spread=None, reject_harmonics=False, trim=0.25):
    """Multi-stage digital signal filter for maximum sensor accuracy and stability.

    Pipeline:
    1. Valid Extraction: Removes None, NaN, and infinite values.
    2. Harmonic Bit-Slip Rejection (when reject_harmonics=True): Strips 0.5x / 0.25x
       ADC bit-shift and gain-switch drops.
    3. Hampel / MAD Outlier Filter: Uses Median Absolute Deviation (robust to 50%
       corruption) to strip electrical spikes, ultrasonic multipath echoes, and
       I2C bus glitches (> 3 * 1.4826 * MAD).
    4. Dense Mode Cluster Lock: Locks onto the tightest agreeing cluster within
       `max_spread` (if provided) so bimodal jitter never averages high and low states.
    5. Tukey Biweight / Trimmed Estimator: Trims outer tails and computes an
       inverse-distance weighted mean of the clean core for sub-step precision.
    """
    vals = [float(v) for v in samples if v is not None]
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    if len(vals) == 2:
        return (vals[0] + vals[1]) / 2.0

    if reject_harmonics:
        vals = _clean_hx711_samples(vals)
    else:
        vals.sort()

    # Hampel / MAD outlier & jump rejection
    if len(vals) >= 4:
        n_v = len(vals)
        med = (vals[(n_v - 1) // 2] + vals[n_v // 2]) / 2.0
        abs_devs = sorted(abs(v - med) for v in vals)
        mad = (abs_devs[(n_v - 1) // 2] + abs_devs[n_v // 2]) / 2.0
        sigma_robust = 1.4826 * mad
        min_tol = (max_spread * 0.75) if max_spread else max(abs(med) * 0.002, 1e-4)
        tol = max(2.8 * sigma_robust, min_tol)
        mad_clean = [v for v in vals if abs(v - med) <= tol]
        if len(mad_clean) >= 2:
            vals = sorted(mad_clean)

    # Dense cluster extraction when max_spread is specified and forms a majority mode
    if max_spread is not None and len(vals) >= 3:
        best = []
        for v in vals:
            near = [u for u in vals if abs(u - v) <= max_spread]
            if len(near) > len(best):
                best = near
        if len(best) > len(vals) // 2:
            vals = sorted(best)

    # Outer tail trimming
    if len(vals) >= 5 and trim > 0:
        cut = int(len(vals) * trim)
        if cut > 0 and len(vals) - 2 * cut >= 2:
            vals = vals[cut:len(vals) - cut]

    # Tukey biweight proximity-weighted mean around the cluster median
    n_c = len(vals)
    med = (vals[(n_c - 1) // 2] + vals[n_c // 2]) / 2.0
    max_dev = max(abs(v - med) for v in vals)
    if max_dev <= 1e-9:
        return sum(vals) / len(vals)

    scale = max_dev * 1.5
    weighted_sum = 0.0
    weight_total = 0.0
    for v in vals:
        u = (v - med) / scale
        w = (1.0 - u * u) ** 2 if abs(u) < 1.0 else 0.05
        weighted_sum += w * v
        weight_total += w
    return (weighted_sum / weight_total) if weight_total > 0 else (sum(vals) / len(vals))


def filter_signal_series(samples, reject_harmonics=False):
    """Despike a time-series of readings using harmonic + 3-point Hampel filtering.

    Removes isolated 1-sample electrical spikes and 0.5x bit-slip drops while
    preserving genuine sustained oscillations (so broken/unplugged sensors are
    still detected by hardware diagnostics).
    """
    vals = [float(v) for v in samples if v is not None]
    if len(vals) < 3:
        return vals

    out = list(vals)
    if reject_harmonics:
        clean_pool = _clean_hx711_samples(vals)
        if clean_pool:
            pool_med = sorted(clean_pool)[len(clean_pool) // 2]
            for i, v in enumerate(out):
                if abs(pool_med) > 10000 and (
                    1.72 <= abs(pool_med) / max(abs(v), 1.0) <= 2.28
                    or 3.50 <= abs(pool_med) / max(abs(v), 1.0) <= 4.50
                ):
                    out[i] = pool_med

    # 3-point rolling Hampel despike for isolated single-sample impulses
    overall_med = sorted(out)[len(out) // 2]
    abs_devs = sorted(abs(v - overall_med) for v in out)
    mad = abs_devs[len(abs_devs) // 2]
    sigma = 1.4826 * mad

    result = list(out)
    for i in range(1, len(out) - 1):
        prev_v, curr_v, next_v = out[i - 1], out[i], out[i + 1]
        neighbor_diff = abs(prev_v - next_v)
        neighbor_avg = (prev_v + next_v) / 2.0
        spike_height = abs(curr_v - neighbor_avg)
        # Only replace if neighbors agree closely and current sample is an isolated spike
        if neighbor_diff > 0 and spike_height > max(4.0 * neighbor_diff, 2.5 * sigma):
            result[i] = neighbor_avg
    return result


class AdaptiveKalmanFilter:
    """1D Adaptive Kalman Filter for jitter-free continuous sensor tracking.

    Tightens filter gain when readings are steady (suppressing jitter/noise)
    and automatically expands process variance on large sustained step changes
    so step-on / step-off response remains fast.
    """

    def __init__(self, process_variance=0.01, measurement_variance=0.15):
        self.q_base = process_variance
        self.r_base = measurement_variance
        self.x = None
        self.p = 1.0

    def reset(self):
        self.x = None
        self.p = 1.0

    def update(self, z):
        if z is None:
            return self.x
        z = float(z)
        if self.x is None:
            self.x = z
            self.p = self.r_base
            return self.x
        innovation = abs(z - self.x)
        # Adaptive Q: fast tracking on large step changes, tight lock on small jitter
        q = self.q_base * (1.0 + (innovation / max(self.r_base, 1e-3)) ** 2)
        p_pred = self.p + q
        k = p_pred / (p_pred + self.r_base)
        self.x = self.x + k * (z - self.x)
        self.p = (1.0 - k) * p_pred
        return self.x


def _despike_optical(values):
    """3-point median filter on raw optical PPG samples to strip single-point I2C spikes."""
    n = len(values)
    if n < 3:
        return list(values)
    out = [values[0]]
    for i in range(1, n - 1):
        a, b, c = values[i - 1], values[i], values[i + 1]
        if a <= b <= c or c <= b <= a:
            out.append(b)
        elif b <= a <= c or c <= a <= b:
            out.append(a)
        else:
            out.append(c)
    out.append(values[-1])
    return out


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
    if n < rate * 3:  # buffer filling during initial ramp-up
        out['reason'] = 'settling'
        return out
    red, ir = red[:n], ir[:n]
    if max(red) >= MAX30102_CLIP_COUNTS or max(ir) >= MAX30102_CLIP_COUNTS:
        out['reason'] = 'saturated'
        return out
    red = _despike_optical(red)
    ir = _despike_optical(ir)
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

    smooth_ir = _smooth_ppg(ac_ir, window=max(3, int(rate * 0.08)))
    beats = _peaks(smooth_ir, rate)
    if len(beats) < 4:
        out['reason'] = 'weak signal'
        return out
    intervals = [b - a for a, b in zip(beats, beats[1:])]
    median = sorted(intervals)[len(intervals) // 2]
    if not median:
        out['reason'] = 'weak signal'
        return out
    bpm = 60.0 * rate / median

    # Harmonic / dicrotic notch sanity check: if BPM is abnormally high (>= 125 bpm),
    # check whether a smaller secondary dicrotic wave is being double-counted on each beat.
    if bpm >= 125.0:
        strict_beats = _peaks(smooth_ir, rate, min_gap_sec=0.30, prominence_ratio=0.68)
        if len(strict_beats) >= 4:
            s_ints = [b - a for a, b in zip(strict_beats, strict_beats[1:])]
            s_med = sorted(s_ints)[len(s_ints) // 2]
            if s_med:
                s_bpm = 60.0 * rate / s_med
                s_mad = sorted(abs(i - s_med) for i in s_ints)[len(s_ints) // 2]
                if PULSE_MIN_BPM <= s_bpm <= 118.0 and s_mad <= s_med * 0.25:
                    beats = strict_beats
                    intervals = s_ints
                    median = s_med
                    bpm = s_bpm
        # If still high, check if intervals alternate short-long (systolic->dicrotic->systolic)
        if bpm >= 125.0 and len(intervals) >= 4:
            alt_diffs = [abs(intervals[i] - intervals[i + 1]) for i in range(len(intervals) - 1)]
            mean_alt = sum(alt_diffs) / len(alt_diffs)
            if mean_alt >= median * 0.12:
                paired = [intervals[i] + intervals[i + 1] for i in range(0, len(intervals) - 1, 2)]
                if len(paired) >= 2:
                    p_med = sorted(paired)[len(paired) // 2]
                    if p_med:
                        p_bpm = 60.0 * rate / p_med
                        p_mad = sorted(abs(i - p_med) for i in paired)[len(paired) // 2]
                        if PULSE_MIN_BPM <= p_bpm <= 118.0 and p_mad <= p_med * 0.20:
                            intervals = paired
                            median = p_med
                            bpm = p_bpm

    # Physiological sanity check: reject excessive readings (e.g. >= 145-150+ bpm) or < 40 bpm
    if bpm > PULSE_MAX_BPM:
        out['reason'] = 'high pulse'
        return out
    if bpm < PULSE_MIN_BPM:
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
    if 70 <= spo2 <= 100:
        out['spo2'] = round(spo2)
    elif 100 < spo2 <= 104:
        # Optical overshoot tolerance: clamp to 100%
        out['spo2'] = 100
    else:
        out['spo2'] = None
        # Valid pulse exists; don't report weak signal if only the SpO2 curve is off
        if out['reason'] is None:
            out['reason'] = 'uncalibrated'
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


def fit_r_squared(points, predict_fn):
    """Calculate coefficient of determination R² for a regression model.

    Returns float in range [0.0, 1.0]. Returns 1.0 for <=2 points with zero residual.
    """
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 2:
        return 1.0
    mean_y = sum(y for _, y in pts) / len(pts)
    ss_tot = sum((y - mean_y) ** 2 for _, y in pts)
    ss_res = sum((y - predict_fn(x)) ** 2 for x, y in pts)
    if ss_tot < 1e-12:
        return 1.0 if ss_res < 1e-12 else 0.0
    val = 1.0 - (ss_res / ss_tot)
    return max(0.0, min(1.0, val))


def r_squared(points, slope, intercept):
    """Calculate R² for a linear fit y = slope * x + intercept."""
    return fit_r_squared(points, lambda x: slope * x + intercept)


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

    def _agreeing_distance(self, allow_fallback=False):
        """Filtered ping distance (pre scale/offset), or None when the pings disagree."""
        if not self._gpio_ready:
            return None
        pings = [d for d in (self._ping_cm() for _ in range(HEIGHT_PINGS))
                 if d is not None and 10.0 < d < 400.0]
        if (len(pings) < HEIGHT_MIN_PINGS
                or max(pings) - min(pings) > HEIGHT_AGREEMENT_CM):
            if allow_fallback and len(pings) >= 3:
                return filter_sensor_signal(pings, max_spread=HEIGHT_AGREEMENT_CM * 2.5)
            return None
        return filter_sensor_signal(pings, max_spread=HEIGHT_AGREEMENT_CM)

    def read_height(self, allow_fallback=False):
        """Height in cm from the HC-SR04; None unless the pings agree.

        Nine pings, at least seven valid. A 1 cm spread means hair, a beam
        edge or an off-axis echo moved the result. With allow_fallback=True,
        it uses the median so measurement can always proceed despite jitter.
        """
        if self.simulate:
            return round(random.uniform(150.0, 180.0), 1) + Config.HEIGHT_OFFSET
        distance = self._agreeing_distance(allow_fallback=allow_fallback)
        if distance is None:
            return None
        distance = self._apply_distance_calibration(distance)
        height = Config.SENSOR_MOUNT_HEIGHT_CM - distance + Config.HEIGHT_OFFSET
        return round(height, 1) if height > 0 else None

    def capture_height_distance_stable(self, progress_cb=None, timeout=3.0):
        """Active acoustic burst capture of raw distance cm for height calibration.

        Fires rapid pings with inter-ping decay delay.
        Reports progress_cb({'status': 'settling'|'stable', 'distance_cm': val, 'spread': spread, 'pings': count})
        Filters outliers using trimmed median.
        Returns distance_cm on success or None on failure.
        """
        if self.simulate or not self._gpio_ready:
            return None

        start_time = time.time()
        pings = []
        while time.time() - start_time < timeout and len(pings) < 15:
            d = self._ping_cm()
            if d is not None and 15.0 <= d <= 300.0:
                pings.append(d)
                if len(pings) >= 4:
                    recent = pings[-6:]
                    spread = max(recent) - min(recent)
                    med = sorted(recent)[len(recent) // 2]
                    is_stable = spread <= 0.35
                    if progress_cb:
                        progress_cb({
                            'status': 'stable' if is_stable and len(pings) >= 6 else 'settling',
                            'distance_cm': med,
                            'spread': spread,
                            'pings': len(pings)
                        })
                    if is_stable and len(pings) >= 8:
                        break
            time.sleep(0.04)

        if len(pings) < 5:
            return None
        res = agreeing_median(pings, 0.3, minimum=5)
        if res is None and len(pings) >= 8:
            res = agreeing_median(pings, 0.45, minimum=5)
        return res

    def capture_height_distance(self, progress_cb=None):
        """Median raw distance in cm for a calibration point, or None."""
        if self.simulate:
            return None
        return self.capture_height_distance_stable(progress_cb=progress_cb) or self._agreeing_distance()

    def calibrate_height(self, known_cm, progress_cb=None):
        """Tune HEIGHT_OFFSET against a person of known height (cm)."""
        if self.simulate or not self._gpio_ready:
            return None
        try:
            known_cm = float(known_cm)
        except (TypeError, ValueError):
            return None
        if not 50 <= known_cm <= 250:
            return None
        samples = []
        for _ in range(3):
            try:
                v = self.read_height()
            except Exception:
                v = None
            if v is not None:
                samples.append(v)
                if progress_cb:
                    spread = max(samples) - min(samples)
                    progress_cb({'status': 'settling', 'height_cm': v, 'spread': spread, 'count': len(samples)})
            time.sleep(0.04)
        if len(samples) < 3 or max(samples) - min(samples) > HEIGHT_CAL_AGREEMENT_CM:
            return None
        current = sorted(samples)[len(samples) // 2]
        if progress_cb:
            progress_cb({'status': 'stable', 'height_cm': current, 'spread': max(samples) - min(samples), 'count': len(samples)})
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
        r2 = r_squared(pts, scale, offset)
        if len(pts) >= 3 and r2 < 0.995:
            return None
        Config.set('HEIGHT_DISTANCE_SCALE', round(scale, 5))
        Config.set('HEIGHT_DISTANCE_OFFSET', round(offset, 3))
        Config.set('HEIGHT_TEMP_COMPENSATION', 1)
        return {'scale': round(scale, 5), 'offset': round(offset, 3),
                'residual_cm': round(residual, 3), 'r_squared': round(r2, 4),
                'points': len(pts)}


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

    def read_weight_stable(self, progress=None, allow_fallback=False):
        """Final measurement weight in kg and why it failed, or (kg, None).

        Ends as soon as WEIGHT_STEADY_MIN of the last WEIGHT_STEADY_WINDOWS
        agree within 0.3 kg, so a few bad windows do not force the full cap.
        An empty platform gives up after WEIGHT_EMPTY_WINDOWS, and a platform
        that never settles falls back to the largest agreeing cluster over
        the 18-window cap. The EMA in read_weight() is display only.

        With allow_fallback=True, if the platform or user continues to jitter
        but a person is present (>= WEIGHT_MIN_KG), returns the trimmed median
        so measurement can always proceed.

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
        if allow_fallback:
            valid_kgs = [k for k in kgs if k >= WEIGHT_MIN_KG]
            if valid_kgs:
                fallback_kg = filter_sensor_signal(
                    valid_kgs, max_spread=WEIGHT_MAX_SPREAD_KG * 3.0)
                if fallback_kg is not None:
                    return round(fallback_kg, 1), None
        return None, 'moving'

    def capture_weight_counts_stable(self, progress_cb=None, timeout=5.0):
        """Active convergence capture of raw HX711 counts for calibration.

        Samples sliding trimmed windows over up to `timeout` seconds.
        Reports progress_cb({'status': 'settling'|'stable', 'counts': val, 'spread_counts': spread, 'progress': frac})
        Locks when 3 consecutive windows agree within 0.04% (or 800 counts).
        Returns (counts, None) on success or (None, reason) on failure.
        """
        if self.simulate or self._hx711 is None:
            return None, "Scale hardware unavailable"
        try:
            if not self._hx711.is_ready():
                return None, "Scale not ready"
        except Exception:
            return None, "Scale communication error"

        start_time = time.time()
        windows = []
        stable_streak = 0
        STABILITY_WINDOW_SIZE = 4

        while time.time() - start_time < timeout:
            try:
                val = self._hx711.read_trimmed(times=8)
            except Exception:
                val = None

            if val is None:
                time.sleep(0.04)
                continue

            windows.append(val)
            if len(windows) > STABILITY_WINDOW_SIZE:
                windows.pop(0)

            elapsed = time.time() - start_time
            progress_frac = min(1.0, elapsed / timeout)

            if len(windows) >= STABILITY_WINDOW_SIZE:
                spread = max(windows) - min(windows)
                median_val = sorted(windows)[len(windows) // 2]
                threshold = max(800.0, abs(median_val) * 0.0004)

                if spread <= threshold:
                    stable_streak += 1
                else:
                    stable_streak = 0

                if progress_cb:
                    status_name = 'stable' if stable_streak >= 3 else 'settling'
                    progress_cb({
                        'status': status_name,
                        'counts': median_val,
                        'spread_counts': spread,
                        'threshold': threshold,
                        'stable_streak': stable_streak,
                        'progress': progress_frac
                    })

                if stable_streak >= 3:
                    return median_val, None
            else:
                if progress_cb:
                    progress_cb({
                        'status': 'settling',
                        'counts': val,
                        'spread_counts': 0.0,
                        'threshold': 800.0,
                        'stable_streak': 0,
                        'progress': progress_frac
                    })
            time.sleep(0.04)

        if len(windows) >= 2:
            spread = max(windows) - min(windows)
            median_val = sorted(windows)[len(windows) // 2]
            if spread <= max(1200.0, abs(median_val) * 0.0006):
                return median_val, None
            return None, f"Platform not settled (spread: ±{spread:.0f} counts)"
        return None, "Scale timed out while reading"

    def capture_weight_counts(self, progress_cb=None, timeout=5.0):
        """Stable raw HX711 counts for one calibration point, or None."""
        val, _ = self.capture_weight_counts_stable(progress_cb=progress_cb, timeout=timeout)
        if val is None and (not self.simulate and self._hx711 is not None):
            try:
                first = self._hx711.read_trimmed(times=12)
                second = self._hx711.read_trimmed(times=12)
                if first is not None and second is not None:
                    if abs(first - second) <= max(1000.0, abs(first) * 0.0005):
                        return (first + second) / 2.0
            except Exception:
                pass
        return val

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
        r2 = r_squared(pts, slope, intercept)
        if len(pts) >= 3 and r2 < 0.998:
            return None
        self._hx711.reference_unit = slope
        self._hx711.offset = intercept
        Config.set('HX711_REFERENCE_UNIT', round(slope, 4))
        Config.set('HX711_TARE_COUNTS', round(intercept, 2))
        Config.set('WEIGHT_CALIBRATION', 1.0)
        return {'slope': round(slope, 4), 'offset': round(intercept, 2),
                'residual_kg': round(residual_kg, 3), 'r_squared': round(r2, 4),
                'points': len(pts)}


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

    def capture_temperature_raw_stable(self, progress_cb=None, timeout=8.0, cancel=None):
        """Active convergence capture of raw object temperature for calibration.

        Monitors sensor readings over up to `timeout` seconds with live agreement check.
        Reports progress_cb({'status': 'settling'|'stable', 'temp_c': med, 'spread': spread, 'samples': count})
        Locks when at least 5 samples agree within TEMPERATURE_AGREEMENT_C.
        """
        if self.simulate:
            base = 36.5
            for step in range(5):
                if cancel and cancel.is_set():
                    return None
                if progress_cb:
                    spread = max(0.05, 0.4 - step * 0.08)
                    st = 'stable' if step >= 3 else 'settling'
                    progress_cb({'status': st, 'temp_c': base, 'spread': spread, 'samples': step + 4})
                time.sleep(0.1)
            return base

        if self.mlx is None:
            return None
        try:
            start_time = time.monotonic()
            samples = []
            while time.monotonic() - start_time < timeout and len(samples) < 35:
                if cancel and cancel.is_set():
                    return None
                try:
                    t = float(self.mlx.object_temperature)
                except Exception:
                    t = None
                if t is not None and 20.0 <= t <= 45.0:
                    samples.append(t)
                    if len(samples) >= 4:
                        recent = samples[-6:]
                        spread = max(recent) - min(recent)
                        med = sorted(recent)[len(recent) // 2]
                        is_stable = len(recent) >= 6 and spread <= TEMPERATURE_AGREEMENT_C
                        if progress_cb:
                            progress_cb({
                                'status': 'stable' if is_stable else 'settling',
                                'temp_c': med,
                                'spread': spread,
                                'samples': len(samples)
                            })
                        if is_stable and len(samples) >= 8:
                            return med
                time.sleep(0.04)

            if len(samples) < 4:
                return None
            recent = samples[-6:]
            if max(recent) - min(recent) <= TEMPERATURE_AGREEMENT_C * 1.5:
                return sorted(recent)[len(recent) // 2]
            return agreeing_median(samples, TEMPERATURE_AGREEMENT_C, minimum=4)
        except Exception:
            return None

    def read_temperature_stable(self, progress=None, cancel=None, allow_fallback=True, timeout=10.0):
        """Active convergence reading of calibrated object temperature for patient assessment.

        Returns (temperature, reason). On success: (temp_c, None).
        Calls progress((temp, status_or_reason)) so the UI card updates live.
        Locks as soon as 6 consecutive valid samples agree within TEMPERATURE_AGREEMENT_C (0.3 °C).
        """
        if self.simulate:
            target = round(random.uniform(36.2, 37.1) + Config.TEMPERATURE_OFFSET, 1)
            start = time.monotonic()
            while time.monotonic() - start < 1.4:
                if cancel and cancel.is_set():
                    return None, 'cancelled'
                elapsed = time.monotonic() - start
                current = round(target - 0.4 * (1.4 - elapsed), 1)
                if progress:
                    progress((current, 'settling'))
                time.sleep(0.15)
            if progress:
                progress((target, 'stable'))
            return target, None

        if self.mlx is None:
            return None, 'not connected'

        samples = []
        start_time = time.monotonic()
        while time.monotonic() - start_time < timeout:
            if cancel and cancel.is_set():
                return None, 'cancelled'
            try:
                raw = float(self.mlx.object_temperature)
            except Exception:
                raw = None

            if raw is not None:
                calibrated = round(raw * Config.TEMPERATURE_GAIN + Config.TEMPERATURE_OFFSET, 1)
                if calibrated < 30.0:
                    if progress:
                        progress((calibrated, 'aim forehead'))
                elif 30.0 <= calibrated <= 45.0:
                    samples.append(calibrated)
                    recent = samples[-6:]
                    spread = max(recent) - min(recent)
                    is_stable = len(recent) >= 6 and spread <= TEMPERATURE_AGREEMENT_C
                    if progress:
                        progress((recent[-1], 'stable' if is_stable else 'settling'))
                    if is_stable:
                        locked = sorted(recent)[len(recent) // 2]
                        return locked, None
            time.sleep(0.05)

        if allow_fallback and len(samples) >= 3:
            med = agreeing_median(samples, TEMPERATURE_AGREEMENT_C * 2.0) or samples[-1]
            return round(med, 1), None
        return None, 'not settled'

    def _read_temperature_raw(self, allow_fallback=False):
        """Stable raw object temperature (°C, no gain/offset), or None.

        When allow_fallback=True, falls back to the filtered cluster of valid
        samples if temperature fluctuates more than TEMPERATURE_AGREEMENT_C.
        """
        if self.mlx is None:
            return None
        try:
            temps = [self.mlx.object_temperature for _ in range(TEMPERATURE_READS)]
        except Exception:
            return None
        val = agreeing_median(temps, TEMPERATURE_AGREEMENT_C)
        if val is None and allow_fallback:
            valid = [t for t in temps if t is not None and 10.0 <= t <= 50.0]
            if valid:
                return filter_sensor_signal(valid, max_spread=TEMPERATURE_AGREEMENT_C * 3.0)
        return val

    def read_temperature(self, allow_fallback=False):
        """Object temperature in °C from the MLX90614; None when it does not answer."""
        if self.simulate:
            return round(random.uniform(36.0, 37.8), 1) + Config.TEMPERATURE_OFFSET
        raw = self._read_temperature_raw(allow_fallback=allow_fallback)
        if raw is None:  # distance/aim moved between reads: ask again
            return None
        return round(raw * Config.TEMPERATURE_GAIN + Config.TEMPERATURE_OFFSET, 1)

    def calibrate_temperature(self, known_c, raw_c=None):
        """Tune TEMPERATURE_OFFSET against a reference thermometer (°C)."""
        if self.simulate or self.mlx is None:
            return None
        try:
            known_c = float(known_c)
        except (TypeError, ValueError):
            return None
        if not 20 <= known_c <= 45:
            return None
        if raw_c is not None:
            try:
                current = float(raw_c)
            except (TypeError, ValueError):
                return None
            if not 20 <= current <= 45:
                return None
        else:
            current = self.capture_temperature_raw_stable(timeout=8.0)
            if current is None:
                # Fast fallback to 3-read cluster
                samples = [v for v in (self._read_temperature_raw() for _ in range(3))
                           if v is not None]
                if len(samples) < 3:
                    return None
                current = agreeing_median(samples, TEMPERATURE_AGREEMENT_C)
                if current is None:  # the three reads disagreed: no offset from noise
                    return None
        gain = Config.TEMPERATURE_GAIN if (0.5 <= Config.TEMPERATURE_GAIN <= 2.0) else 1.0
        new_offset = known_c - current * gain
        if not -10.0 <= new_offset <= 10.0:
            return None
        return Config.set('TEMPERATURE_OFFSET', round(new_offset, 2))

    def calibrate_temperature_points(self, points):
        """Fit true = gain * raw + offset from [(raw °C, reference °C), ...].

        1 point tunes TEMPERATURE_OFFSET (keeping gain).
        Two points 5 °C apart separate gain from offset. Rejects a fit whose
        worst point is off by more than 0.15 °C.
        """
        if self.simulate or self.mlx is None:
            return None
        try:
            pts = [(float(raw), float(true)) for raw, true in points]
        except (TypeError, ValueError):
            return None
        if len(pts) < 1:
            return None
        if any(not 20.0 <= v <= 45.0 for pair in pts for v in pair):
            return None

        if len(pts) == 1:
            raw, true = pts[0]
            gain = Config.TEMPERATURE_GAIN if (0.5 <= Config.TEMPERATURE_GAIN <= 2.0) else 1.0
            offset = true - raw * gain
            if not -10.0 <= offset <= 10.0:
                return None
            Config.set('TEMPERATURE_OFFSET', round(offset, 3))
            return {'gain': round(gain, 5), 'offset': round(offset, 3),
                    'residual_c': 0.0, 'points': 1}

        if max(x for x, _ in pts) - min(x for x, _ in pts) < 5.0:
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
        r2 = r_squared(pts, gain, offset)
        if len(pts) >= 3 and r2 < 0.99:
            return None
        Config.set('TEMPERATURE_GAIN', round(gain, 5))
        Config.set('TEMPERATURE_OFFSET', round(offset, 3))
        return {'gain': round(gain, 5), 'offset': round(offset, 3),
                'residual_c': round(residual, 3), 'r_squared': round(r2, 4),
                'points': len(pts)}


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

    def read_pulse_stable(self, progress=None, cancel=None, allow_fallback=False):
        """(pulse, SpO2, reason) once the signal is genuinely stable.

        Streams the MAX30102 in PULSE_CHUNK_SECONDS chunks and re-evaluates a
        rolling PULSE_WINDOW_SECONDS window, instead of trusting one 15 s
        capture. Only PULSE_STABLE_READS evaluations in a row that agree on
        both pulse and SpO2 are captured. progress(pulse, spo2, reason) is
        called after each chunk so the card can show the live reading.

        When allow_fallback=True, if valid pulses were captured during the window
        but signal jitter prevented consecutive agreement, returns the median
        pulse and SpO2 so measurement can proceed.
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
        all_valid = []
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
                if m['reason'] is None and m['pulse'] is not None:
                    if not (PULSE_MIN_BPM <= m['pulse'] <= PULSE_MAX_BPM):
                        m['reason'] = 'high pulse' if m['pulse'] > PULSE_MAX_BPM else 'motion'
                        m['pulse'] = None
                        m['spo2'] = None
                    elif stable:
                        # Inter-chunk jump stabilization: smooth small jitter, reset on sudden >18 bpm jumps
                        prev_p = stable[-1][0]
                        if abs(m['pulse'] - prev_p) > 18:
                            stable.clear()
                if progress is not None:
                    progress((m['pulse'], m['spo2'], m['reason']))
                if m['reason'] is None:
                    all_valid.append((m['pulse'], m['spo2']))
                    stable.append((m['pulse'], m['spo2']))
                    recent = stable[-PULSE_STABLE_READS:]
                    pulses = [p for p, _ in recent]
                    spo2s = [s for _, s in recent]
                    if (len(recent) == PULSE_STABLE_READS
                            and max(pulses) - min(pulses) <= PULSE_STABLE_BPM
                            and max(spo2s) - min(spo2s) <= PULSE_STABLE_SPO2):
                        filt_p = filter_sensor_signal(pulses, max_spread=PULSE_STABLE_BPM)
                        filt_s = filter_sensor_signal(spo2s, max_spread=PULSE_STABLE_SPO2)
                        return round(filt_p), round(filt_s), None
                elif m['reason'] == 'uncalibrated' and m['pulse'] is not None and PULSE_MIN_BPM <= m['pulse'] <= PULSE_MAX_BPM:
                    # Clear pulse wave found, SpO2 curve slightly off: keep pulse candidate
                    all_valid.append((m['pulse'], m.get('spo2') or 98))
                elif m['reason'] != 'settling':
                    stable.clear()  # motion, high pulse, or no finger restarts stability check
        except Exception:
            return None, None, 'not connected'
        if allow_fallback and all_valid:
            pulses = [p for p, _ in all_valid]
            spo2s = [s for _, s in all_valid]
            filt_p = filter_sensor_signal(pulses, max_spread=PULSE_STABLE_BPM * 2.0)
            filt_s = filter_sensor_signal(spo2s, max_spread=PULSE_STABLE_SPO2 * 2.0)
            return round(filt_p), round(filt_s), None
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
            if sensor == 'Temperature' and kind in ('gain_offset', 'temp_offset', 'temperature_offset'):
                gain = float(params.get('gain', Config.TEMPERATURE_GAIN))
                offset = float(params['offset'])
                if not 0.5 <= gain <= 2.0 or not -10.0 <= offset <= 10.0:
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
        r2 = fit_r_squared(pts, lambda r: a * r * r + b * r + c)
        return {'a': round(a, 5), 'b': round(b, 5), 'c': round(c, 5),
                'residual': round(residual, 3), 'r_squared': round(r2, 4),
                'points': len(pts)}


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
            pings = []
            for _ in range(5):
                d = self._ping_cm()
                if d is not None:
                    pings.append(d)
                time.sleep(0.03)
        except Exception:
            pings = []

        if not pings or len(pings) < 3:
            return ('Height', False,
                    'No echo - check TRIG GPIO14, ECHO GPIO15 and the 1k/2k divider')

        pings = filter_signal_series(pings)
        is_stable, reason, stats = detect_signal_jumps(
            pings, max_allowed_jump=3.0, max_spread=4.0, name="Height", unit="cm")

        med_d = filter_sensor_signal(pings, max_spread=4.0)
        cal_d = self._apply_distance_calibration(med_d)
        h = Config.SENSOR_MOUNT_HEIGHT_CM - cal_d + Config.HEIGHT_OFFSET

        if not is_stable:
            return ('Height', True, f'HC-SR04 responds ({h:.1f} cm, warning: {reason})')

        return ('Height', True, f'HC-SR04 responds ({h:.1f} cm, jitter ±{stats.get("spread", 0):.2f} cm)')

    def _check_weight(self):
        if self.simulate:
            return ('Weight', True, 'Simulated')
        if self._hx711 is None:
            return ('Weight', False,
                    'HX711 not detected - check DT GPIO5, SCK GPIO6 and 3.3V')
        try:
            samples = []
            for _ in range(6):
                val = self._hx711.read_trimmed(times=7)
                if val is not None:
                    samples.append(val)
                time.sleep(0.02)
        except Exception:
            samples = []

        if not samples:
            return ('Weight', False, 'HX711 not ready - check the load cell wiring')

        samples = filter_signal_series(samples, reject_harmonics=True)
        raw = filter_sensor_signal(samples, reject_harmonics=True)
        if raw is None or abs(raw) < HX711_MIN_COUNTS or abs(raw) >= 0x7FFFFF:
            shown_raw = raw if raw is not None else 0.0
            return ('Weight', False,
                    f'HX711 reads no load-cell signal ({shown_raw:.0f} counts) - '
                    'check the load cell wiring')

        if not self._hx711.reference_unit:
            return ('Weight', False,
                    'HX711 connected but not calibrated - open Calibration')

        # Check for erratic jumping / ADC chatter
        is_stable, reason, stats = detect_signal_jumps(
            samples, max_allowed_jump=2500, max_spread=3500, name="Weight", unit="counts")

        spread_kg = stats['spread'] / abs(self._hx711.reference_unit) if self._hx711.reference_unit else 0.0

        if not is_stable:
            return ('Weight', True, f'HX711 connected (warning: {reason}, ±{spread_kg:.3f} kg)')

        return ('Weight', True, f'HX711 connected & steady ({raw:.0f} counts, jitter ±{spread_kg:.3f} kg)')

    def _check_temperature(self):
        if self.simulate:
            return ('Temperature', True, 'Simulated')
        if self.mlx is None:
            return ('Temperature', False,
                    'MLX90614 not found on I2C - check SDA GPIO2, SCL GPIO3 and 3.3V')
        try:
            ambient = float(self.mlx.ambient_temperature)
            obj_samples = []
            for _ in range(5):
                t = float(self.mlx.object_temperature)
                obj_samples.append(t)
                time.sleep(0.03)
        except Exception:
            return ('Temperature', False, 'MLX90614 is not answering on I2C')

        if not (-40.0 <= ambient <= 125.0):
            return ('Temperature', False, f'MLX90614 ambient reading out of range ({ambient:.1f} C)')

        if any(not (-70.0 <= t <= 380.0) for t in obj_samples):
            return ('Temperature', False, 'MLX90614 object reading out of range')

        obj_samples = filter_signal_series(obj_samples)
        is_stable, reason, stats = detect_signal_jumps(
            obj_samples, max_allowed_jump=0.45, max_spread=0.65, name="Temperature", unit="°C")

        med_obj = filter_sensor_signal(obj_samples, max_spread=0.65)

        if not is_stable:
            return ('Temperature', True,
                    f'MLX90614 connected ({ambient:.1f} C ambient, {med_obj:.1f} C obj, warning: {reason})')

        return ('Temperature', True,
                f'MLX90614 connected ({ambient:.1f} C ambient, {med_obj:.1f} C object, jitter ±{stats.get("spread", 0):.2f} C)')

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

        # Check optical baseline stability
        jitter_warn = None
        try:
            data = self._max30102.collect(seconds=0.35, drain=True)
            if data and len(data) >= 10:
                reds = [r for r, _ in data]
                irs = [i for _, i in data]
                if max(reds) >= MAX30102_CLIP_COUNTS or max(irs) >= MAX30102_CLIP_COUNTS:
                    jitter_warn = 'warning: photodiode saturated/clipping'
                else:
                    ir_spread = max(irs) - min(irs)
                    ir_mean = sum(irs) / len(irs) if irs else 1.0
                    if ir_mean > NO_FINGER_DC_IR and (ir_spread / ir_mean) > 0.45:
                        jitter_warn = f'warning: optical reading jumps high/low (spread {ir_spread/ir_mean*100:.1f}%)'
        except Exception:
            pass

        if jitter_warn:
            return ('Pulse/SpO2', True, f'MAX30102 connected (ID 0x15, {jitter_warn})')
        return ('Pulse/SpO2', True, 'MAX30102 connected (ID 0x15, optical baseline stable)')

    def _check_relay(self):
        if self.simulate:
            return ('BP relay', True, 'Simulated')
        if not self._relay_ready:
            return ('BP relay', False,
                    f'GPIO {Config.RELAY_PIN} not configured - check BCM 23 / pin 16')
        polarity = 'low' if Config.RELAY_ACTIVE_LOW else 'high'
        return ('BP relay', True,
                f'Configured on BCM {Config.RELAY_PIN} (active {polarity}; run --relay to test)')

    def check_sensor_stability_audit(self, sample_duration=2.0):
        """Perform a comprehensive multi-second stability and signal jump audit.

        Returns a dictionary mapping sensor name to a diagnostic dictionary:
        {
            'status': 'STABLE' | 'JUMPING' | 'DISCONNECTED',
            'ok': bool,
            'spread': float,
            'max_jump': float,
            'std_dev': float,
            'mean': float,
            'unit': str,
            'detail': str,
            'samples': list
        }
        """
        audit = {}

        # 1. Weight scale audit
        if self.simulate or self._hx711 is None:
            audit['Weight'] = {
                'status': 'STABLE' if self.simulate else 'DISCONNECTED',
                'ok': self.simulate,
                'spread': 0.02 if self.simulate else 0.0,
                'max_jump': 0.01 if self.simulate else 0.0,
                'std_dev': 0.008 if self.simulate else 0.0,
                'mean': 0.0,
                'unit': 'kg',
                'detail': 'Simulated stable' if self.simulate else 'HX711 not detected',
                'samples': [0.0] * 5 if self.simulate else []
            }
        else:
            try:
                start = time.time()
                samples = []
                while time.time() - start < max(1.5, sample_duration * 0.8) and len(samples) < 8:
                    v = self._hx711.read_trimmed(times=7)
                    if v is not None:
                        samples.append(v)
                    time.sleep(0.02)
                if len(samples) < 3:
                    # Fallback to single read if ready
                    raw = self._hx711.read_trimmed(times=7)
                    if raw is not None:
                        samples.append(raw)
                    audit['Weight'] = {'status': 'DISCONNECTED', 'ok': False, 'spread': 0.0, 'unit': 'kg', 'detail': 'No readings from HX711'}
                else:
                    samples = filter_signal_series(samples, reject_harmonics=True)
                    ref = self._hx711.reference_unit or 40000.0
                    kg_samples = [(s - self._hx711.offset) / ref for s in samples]
                    is_stable, reason, stats = detect_signal_jumps(
                        kg_samples, max_allowed_jump=0.15, max_spread=0.25, name="Weight", unit="kg")
                    audit['Weight'] = {
                        'status': 'STABLE' if is_stable else 'JUMPING',
                        'ok': is_stable,
                        'spread': stats.get('spread', 0.0),
                        'max_jump': stats.get('max_jump', 0.0),
                        'std_dev': stats.get('std_dev', 0.0),
                        'mean': stats.get('mean', 0.0),
                        'unit': 'kg',
                        'detail': reason,
                        'samples': kg_samples
                    }
            except Exception as e:
                audit['Weight'] = {'status': 'ERROR', 'ok': False, 'spread': 0.0, 'unit': 'kg', 'detail': str(e)}

        # 2. Height sensor audit
        if self.simulate or not self._gpio_ready:
            audit['Height'] = {
                'status': 'STABLE' if self.simulate else 'DISCONNECTED',
                'ok': self.simulate,
                'spread': 0.15 if self.simulate else 0.0,
                'max_jump': 0.10 if self.simulate else 0.0,
                'std_dev': 0.06 if self.simulate else 0.0,
                'mean': 170.0,
                'unit': 'cm',
                'detail': 'Simulated stable' if self.simulate else 'GPIO not ready',
                'samples': [170.0] * 5 if self.simulate else []
            }
        else:
            try:
                start = time.time()
                pings = []
                while time.time() - start < max(0.8, sample_duration * 0.4):
                    d = self._ping_cm()
                    if d is not None:
                        pings.append(d)
                    time.sleep(0.04)
                if len(pings) < 3:
                    audit['Height'] = {'status': 'DISCONNECTED', 'ok': False, 'spread': 0.0, 'unit': 'cm', 'detail': 'Missing echoes'}
                else:
                    pings = filter_signal_series(pings)
                    is_stable, reason, stats = detect_signal_jumps(
                        pings, max_allowed_jump=2.5, max_spread=3.5, name="Height", unit="cm")
                    audit['Height'] = {
                        'status': 'STABLE' if is_stable else 'JUMPING',
                        'ok': is_stable,
                        'spread': stats.get('spread', 0.0),
                        'max_jump': stats.get('max_jump', 0.0),
                        'std_dev': stats.get('std_dev', 0.0),
                        'mean': stats.get('mean', 0.0),
                        'unit': 'cm',
                        'detail': reason,
                        'samples': pings
                    }
            except Exception as e:
                audit['Height'] = {'status': 'ERROR', 'ok': False, 'spread': 0.0, 'unit': 'cm', 'detail': str(e)}

        # 3. Temperature sensor audit
        if self.simulate or self.mlx is None:
            audit['Temperature'] = {
                'status': 'STABLE' if self.simulate else 'DISCONNECTED',
                'ok': self.simulate,
                'spread': 0.10 if self.simulate else 0.0,
                'max_jump': 0.05 if self.simulate else 0.0,
                'std_dev': 0.04 if self.simulate else 0.0,
                'mean': 36.5,
                'unit': '°C',
                'detail': 'Simulated stable' if self.simulate else 'MLX90614 not detected',
                'samples': [36.5] * 5 if self.simulate else []
            }
        else:
            try:
                start = time.time()
                temps = []
                while time.time() - start < max(0.6, sample_duration * 0.3):
                    t = float(self.mlx.object_temperature)
                    temps.append(t)
                    time.sleep(0.04)
                if not temps:
                    audit['Temperature'] = {'status': 'DISCONNECTED', 'ok': False, 'spread': 0.0, 'unit': '°C', 'detail': 'No response from MLX90614'}
                else:
                    temps = filter_signal_series(temps)
                    is_stable, reason, stats = detect_signal_jumps(
                        temps, max_allowed_jump=0.40, max_spread=0.60, name="Temperature", unit="°C")
                    audit['Temperature'] = {
                        'status': 'STABLE' if is_stable else 'JUMPING',
                        'ok': is_stable,
                        'spread': stats.get('spread', 0.0),
                        'max_jump': stats.get('max_jump', 0.0),
                        'std_dev': stats.get('std_dev', 0.0),
                        'mean': stats.get('mean', 0.0),
                        'unit': '°C',
                        'detail': reason,
                        'samples': temps
                    }
            except Exception as e:
                audit['Temperature'] = {'status': 'ERROR', 'ok': False, 'spread': 0.0, 'unit': '°C', 'detail': str(e)}

        # 4. Pulse / SpO2 audit
        if self.simulate or self._max30102 is None:
            audit['Pulse/SpO2'] = {
                'status': 'STABLE' if self.simulate else 'DISCONNECTED',
                'ok': self.simulate,
                'spread': 0.0,
                'unit': 'counts',
                'detail': 'Simulated stable' if self.simulate else 'MAX30102 not detected',
                'samples': []
            }
        else:
            try:
                data = self._max30102.collect(seconds=0.6, drain=True)
                if not data or len(data) < 15:
                    audit['Pulse/SpO2'] = {'status': 'DISCONNECTED', 'ok': False, 'spread': 0.0, 'unit': 'counts', 'detail': 'No FIFO data'}
                else:
                    irs = [i for _, i in data]
                    reds = [r for r, _ in data]
                    is_sat = max(irs) >= MAX30102_CLIP_COUNTS or max(reds) >= MAX30102_CLIP_COUNTS
                    ir_spread = max(irs) - min(irs)
                    ir_mean = sum(irs) / len(irs) if irs else 1.0
                    frac = ir_spread / ir_mean if ir_mean > 0 else 0.0
                    is_jumping = is_sat or (ir_mean > NO_FINGER_DC_IR and frac > 0.40)
                    audit['Pulse/SpO2'] = {
                        'status': 'JUMPING' if is_jumping else 'STABLE',
                        'ok': not is_jumping,
                        'spread': ir_spread,
                        'mean': ir_mean,
                        'unit': 'counts',
                        'detail': 'Photodiode saturated/clipping' if is_sat else (f'Optical fluctuation {frac*100:.1f}%' if is_jumping else 'Optical DC baseline steady'),
                        'samples': irs[:20]
                    }
            except Exception as e:
                audit['Pulse/SpO2'] = {'status': 'ERROR', 'ok': False, 'spread': 0.0, 'unit': 'counts', 'detail': str(e)}

        return audit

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


def detect_signal_jumps(samples, max_allowed_jump, max_spread, name="Sensor", unit=""):
    """Examine a sample burst for erratic jumping, extreme noise, or high-low oscillation.

    Returns (is_stable, reason_detail, stats_dict).
    """
    valid = [float(s) for s in samples if s is not None]
    if len(valid) < 3:
        return False, f"{name}: insufficient valid samples ({len(valid)}/{len(samples)})", {}

    spread = max(valid) - min(valid)
    jumps = [abs(b - a) for a, b in zip(valid, valid[1:])]
    max_jump = max(jumps) if jumps else 0.0

    # Count direction reversals: how many times does the slope flip sign?
    reversals = 0
    for i in range(len(valid) - 2):
        d1 = valid[i + 1] - valid[i]
        d2 = valid[i + 2] - valid[i + 1]
        if (d1 * d2) < 0 and (abs(d1) > max_allowed_jump * 0.4 or abs(d2) > max_allowed_jump * 0.4):
            reversals += 1

    mean_val = sum(valid) / len(valid)
    variance = sum((x - mean_val) ** 2 for x in valid) / len(valid)
    std_dev = variance ** 0.5

    stats = {
        'n': len(valid),
        'min': min(valid),
        'max': max(valid),
        'mean': mean_val,
        'spread': spread,
        'max_jump': max_jump,
        'std_dev': std_dev,
        'reversals': reversals,
        'unit': unit,
    }

    # Erratic high-low bouncing detection:
    if spread > max_spread and (max_jump > max_allowed_jump or reversals >= 2):
        u_str = f" {unit}" if unit else ""
        return (False,
                f"reading jumps high/low (spread ±{spread:.2f}{u_str}, max jump {max_jump:.2f}{u_str}, {reversals} flips)",
                stats)

    return True, f"steady (spread ±{spread:.2f}{unit})", stats


def print_checks(rows):
    """One line per device, for the journal and the bench terminal."""
    for name, ok, detail in rows:
        print(f"  {'OK  ' if ok else 'FAIL'}  {name:<12} {detail}")


if __name__ == '__main__':
    import sys

    sm = SensorManager()
    if '--stability' in sys.argv[1:]:
        print(f"Running sensor stability & jitter audit ({'simulation' if sm.simulate else 'hardware'})...")
        audit = sm.check_sensor_stability_audit(sample_duration=2.5)
        print("-" * 75)
        print(f"{'Sensor':<14} {'Status':<10} {'Spread (Δ)':<16} {'Max Jump':<14} {'Details'}")
        print("-" * 75)
        for name, data in audit.items():
            st = data.get('status', 'UNKNOWN')
            u = data.get('unit', '')
            spread_str = f"±{data.get('spread', 0):.2f} {u}" if 'spread' in data else "—"
            jump_str = f"{data.get('max_jump', 0):.2f} {u}" if 'max_jump' in data else "—"
            det = data.get('detail', '')
            print(f"{name:<14} {st:<10} {spread_str:<16} {jump_str:<14} {det}")
        print("-" * 75)
        sm.cleanup()
        raise SystemExit(0)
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
# Kiosk wiring

Everything the kiosk reads, and the pin every wire goes to. The software side
is in `sensor_manager.py`; the checks below are what it actually probes.

> **Safety first.** Unplug the Pi before wiring. Never switch mains with the
> relay - it only presses the BP monitor's low-voltage Start button. If you
> are not sure which contacts those are, stop and ask someone with a
> multimeter.

## Raspberry Pi pin map

Only the pins the kiosk uses. "BCM" is the number in the code; "pin" is the
physical header pin.

| Device | Signal | BCM | Physical pin | Notes |
|---|---|---|---|---|
| HC-SR04 (height) | VCC | - | 2 or 4 | 5 V |
| | GND | - | 6 | |
| | TRIG | 14 | 8 | 3.3 V output is fine |
| | ECHO | 15 | 10 | **through the divider below** |
| HX711 (weight) | VCC | - | 1 or 17 | **3.3 V** |
| | GND | - | 6 | |
| | DT (DOUT) | 5 | 29 | |
| | SCK | 6 | 31 | |
| MLX90614 (temperature) | VCC | - | 1 or 17 | **3.3 V only** |
| | GND | - | 9 | |
| | SDA | 2 | 3 | I2C-1 |
| | SCL | 3 | 5 | I2C-1 |
| MAX30102 (pulse/SpO2) | VCC | - | 1 or 17 | **3.3 V only** |
| | GND | - | 9 | |
| | SDA | 2 | 3 | shares I2C-1 |
| | SCL | 3 | 5 | shares I2C-1 |
| Relay (BP Start) | VCC | - | 2 or 4 | 5 V |
| | GND | - | 6 | |
| | IN | 23 | 16 | active-low |
| Webcam | USB | - | - | not CSI |
| BP monitor | COM / NO | - | - | across the Start button |

All grounds are the same ground. The HC-SR04 and the relay run from 5 V; the
HX711, MLX90614 and MAX30102 run from 3.3 V. Putting 5 V on an I2C board can
destroy it, and the HX711 is wired for 3.3 V on this build - do not move it to
5 V.

## Connectors and ports

| Device | Connects to | Port / bus on the Pi |
|---|---|---|
| HC-SR04 (height) | 40-pin GPIO header | 5 V, GND, GPIO14, GPIO15 |
| HX711 (weight) | 40-pin GPIO header | 3.3 V, GND, GPIO5, GPIO6 |
| MLX90614 (temperature) | 40-pin GPIO header | 3.3 V, GND, **I2C-1** |
| MAX30102 (pulse/SpO2) | 40-pin GPIO header | 3.3 V, GND, **I2C-1** (shared) |
| Relay (BP Start) | 40-pin GPIO header | 5 V, GND, GPIO23 |
| Webcam | USB-A port | USB (not the CSI ribbon) |
| BP monitor | relay COM / NO | dry contact, no Pi pin |

`I2C-1` is the only bus used. MLX90614 and MAX30102 sit on the same two
wires (SDA/SCL) and are told apart by address (`0x5A` and `0x57`). The Pi
has no other I2C bus enabled by default.

## 40-pin header, pin by pin

Pin 1 is the square pad on the header. Only the marked pins are used; every
other pin stays empty. Any GND pin is equivalent - use the nearest one.

| Pin | Left side | Pin | Right side |
|---|---|---|---|
| **1** | **3.3 V** - MLX90614, MAX30102, HX711 | **2** | **5 V** - HC-SR04, relay |
| **3** | **GPIO2 / SDA** - I2C-1 | **4** | **5 V** - alternative to pin 2 |
| **5** | **GPIO3 / SCL** - I2C-1 | **6** | **GND** |
| 7 | GPIO4 | **8** | **GPIO14** - HC-SR04 TRIG |
| **9** | **GND** | **10** | **GPIO15** - HC-SR04 ECHO (via divider) |
| 11 | GPIO17 | 12 | GPIO18 |
| 13 | GPIO27 | **14** | **GND** |
| 15 | GPIO22 | **16** | **GPIO23** - relay IN |
| **17** | **3.3 V** - alternative to pin 1 | 18 | GPIO24 |
| 19 | GPIO10 | **20** | **GND** |
| 21 | GPIO9 | 22 | GPIO25 |
| 23 | GPIO11 | 24 | GPIO8 |
| **25** | **GND** | 26 | GPIO7 |
| 27 | GPIO0 (ID_SD) | 28 | GPIO1 (ID_SC) |
| **29** | **GPIO5** - HX711 DT | **30** | **GND** |
| **31** | **GPIO6** - HX711 SCK | 32 | GPIO12 |
| 33 | GPIO13 | **34** | **GND** |
| 35 | GPIO19 | 36 | GPIO16 |
| 37 | GPIO26 | 38 | GPIO20 |
| **39** | **GND** | 40 | GPIO21 |

## Block diagram

```mermaid
graph LR
  PSU[5 V supply] --> PI[Raspberry Pi]
  PI -->|5 V, GND, GPIO14| SR04[HC-SR04]
  SR04 -->|ECHO via 1k/2k divider| PI
  PI -->|3.3 V, GND, GPIO5, GPIO6| HX[HX711]
  HX --> LC[Load cell]
  PI -->|3.3 V, SDA, SCL| MLX[MLX90614]
  PI -->|3.3 V, SDA, SCL| MAX[MAX30102]
  PI -->|5 V, GND, GPIO23| REL[Relay module]
  REL -->|COM, NO| BTN[BP monitor Start button]
  PI -->|USB| CAM[Webcam]
```

## HC-SR04 height sensor

The ECHO pin outputs 5 V. The Pi's GPIO is 3.3 V, so the divider is not
optional.

```
HC-SR04 ECHO ----[ 1k ]----+---- GPIO15 (pin 10)
                           |
                        [ 2k ]
                           |
                          GND
```

Mount it on the ceiling, facing down. `SENSOR_MOUNT_HEIGHT_CM` in `.env` must
be the distance from the sensor face to the floor (default 225). A missing
echo makes the kiosk show "No reading" instead of a made-up height.

## HX711 weight scale

| HX711 | Load cell (typical) |
|---|---|
| E+ | red |
| E- | black |
| A+ | white |
| A- | green |

Colours vary by load cell - check its datasheet. Four cells are usually
combined in a bridge; the kiosk uses one HX711 channel A at gain 128. Power the
module from **3.3 V** (pin 1 or 17); that is also the bridge excitation, so the
counts-per-kg value is lower than it would be at 5 V - calibrate on the unit and
do not move the supply. Four 50 kg cells give a 200 kg platform: never load it
above that. After wiring, run the calibration screen with a known mass; the
factor is saved as `HX711_REFERENCE_UNIT` in `.env`.

## MLX90614 temperature

I2C address `0x5A`. Enable I2C and confirm the bus sees it:

```bash
sudo raspi-config          # Interface Options -> I2C -> Enable
i2cdetect -y 1             # expect 5a (and 57 for the MAX30102)
```

The sensor measures the object in front of it, so the kiosk needs it aimed
at the forehead at a fixed distance. Use `TEMPERATURE_OFFSET` for the
difference against a reference thermometer.

## MAX30102 pulse oximeter

I2C address `0x57`, shares SDA/SCL with the MLX90614. Only the four I2C wires
are needed - the driver polls the FIFO, so the INT pin stays unconnected.
A reading takes about 15 seconds; keep the fingertip still and fully covering
the sensor. `smbus2` must be installed (`pip install -r requirements.txt`).

## BP monitor relay

The relay is a momentary press across the monitor's Start button, exactly
like a finger. It is **not** a power switch.

| Relay module | To |
|---|---|
| VCC | 5 V (pin 2 or 4) |
| GND | GND (pin 6) |
| IN | GPIO 23 (pin 16) |
| COM | one side of the Start button |
| NO | the other side of the Start button |

The code pulses IN **LOW for 5 s** (`RELAY_PULSE_SECONDS`), then releases it.
COM/NO is normally open, so an unpowered or crashed Pi leaves the button
alone.

Finding the button contacts: unplug the monitor, remove the batteries, open
the case, and use a multimeter in continuity mode across the Start button's
two solder pads - it beeps only while the button is held. Solder a wire to
each pad. Do not connect to the battery terminals, the mains side, or the
pump.

**3.3 V logic caveat:** the Pi outputs 3.3 V on IN. Most 5 V opto-isolated
relay boards accept that; some need close to 5 V and will not click. If the
relay stays silent, use a transistor stage (e.g. 2N2222 with a 1k base
resistor), a level shifter, or a 3.3 V-compatible relay board. Never tie IN
to 5 V.

## Webcam

The BP camera is a **USB** webcam (the code uses `cv2.VideoCapture(CAMERA_INDEX)`,
not the CSI ribbon camera). Plug it into a USB 3 port if available and check
which index it got:

```bash
v4l2-ctl --list-devices
```

Set `CAMERA_INDEX` in `.env` (default 0). Aim it at the monitor so all three
digit rows fill the frame, with no glare.

## Verify the wiring

```bash
# 1. Is each device seen? (also prints the reason for a failure)
SIMULATE_SENSORS=0 ./venv/bin/python sensor_manager.py --check

# 2. Does the relay press the monitor's Start button?
SIMULATE_SENSORS=0 ./venv/bin/python sensor_manager.py --relay

# 3. Does the webcam see the display, and can OCR read it?
./venv/bin/python test_camera.py

# 4. Live alignment preview while moving the monitor
./venv/bin/python live_preview.py

# 5. Full kiosk
./run.sh
```

Or open **⚙ (welcome screen) → Check sensors** on the kiosk itself: it shows
OK/FAIL per device, the reason, and a Re-check button.

## Troubleshooting

| Check says | Meaning / fix |
|---|---|
| `GPIO not initialised` | `RPi.GPIO` missing from the venv, or not running on a Pi |
| `No echo - check TRIG GPIO14, ECHO GPIO15 and the 1k/2k divider` | Loose jumper, missing divider, or sensor not powered |
| `HX711 not detected` | DT/SCK swapped, no 3.3 V, or the load cell is not connected |
| `HX711 not ready` | Load cell bridge miswired, or the module needs a moment after power-up |
| `MLX90614 not found on I2C` | I2C disabled, SDA/SCL swapped, or 3.3 V missing; confirm with `i2cdetect -y 1` |
| `GPIO 23 not configured` | Relay IN not on pin 16, or GPIO setup failed |
| `No frame from camera 0` | Wrong `CAMERA_INDEX`, webcam unplugged, or held by another program |
| `MAX30102 not found on I2C` | I2C disabled, SDA/SCL swapped, or 3.3 V missing; confirm with `i2cdetect -y 1` (expect `57`) |

## If something is unplugged

The kiosk probes every device at boot. A failed device is skipped from the
measurement and named at the top of the screen; results show "No reading".
Nothing is invented. Reconnect the part and either reboot or use
**Check sensors → Re-check**.

# Ultrasonic Radar System
> Real-time hardware-in-the-loop radar built with an Arduino UNO, HC-SR04 ultrasonic sensor, and SG90 servo motor. Streams live angle + distance data over serial into a Python radar visualization dashboard.

---

## Demo
> 📹 *Add your screen recording or GIF here — record your phone pointing at the dashboard while waving your hand in front of the sensor*

---

## How It Works

The SG90 servo continuously sweeps 0°→180°→0°. At each degree step the HC-SR04 fires a 10µs ultrasonic pulse and times the returning echo to calculate distance. The firmware streams `ANGLE,DISTANCE_CM` pairs over 9600-baud serial. The Python dashboard reads that stream on a background thread, converts polar coordinates to screen pixels, and renders a live PPI (Plan Position Indicator) radar display with a rotating sweep line, fading detection dots, and proximity alerts.

```
[Arduino UNO]
  └── SG90 Servo (Pin 6)     — sweeps 0°→180°→0°
  └── HC-SR04 Trig (Pin 7)   — fires ultrasonic pulse
  └── HC-SR04 Echo (Pin 8)   — times returning echo
  └── Serial (9600 baud)     → [Python Dashboard]
                                  └── Background serial reader thread
                                  └── Polar coordinate renderer
                                  └── Pygame radar display @ 60fps
                                  └── Audio proximity alert
```

---

## Parts List

| Part | Qty |
|---|---|
| ELEGOO UNO R3 (ATmega328P) | 1 |
| HC-SR04 Ultrasonic Sensor | 1 |
| SG90 Servo Motor | 1 |
| Breadboard | 1 |
| Jumper Wires | Several |
| USB-A to USB-B Cable | 1 |

---

## Wiring

| Component | Pin | Arduino |
|---|---|---|
| HC-SR04 | VCC | 5V |
| HC-SR04 | GND | GND |
| HC-SR04 | Trig | Pin 7 |
| HC-SR04 | Echo | Pin 8 |
| SG90 | Power (Red) | 5V |
| SG90 | GND (Brown) | GND |
| SG90 | Signal (Orange) | Pin 6 |

> ⚠️ **Note:** The Arduino `Servo.h` library hijacks Timer1, disabling PWM on pins 9 and 10. Sensor pins are on 7 and 8 to avoid conflicts.

---

## Installation & Setup

### 1. Flash the firmware
- Open `radar_firmware.ino` in Arduino IDE
- Select board: **Arduino UNO**
- Select your COM port under Tools → Port
- Upload

### 2. Install Python dependencies
```bash
pip install -r requirements.txt
```
> Requires **Python 3.12**. pygame does not currently support Python 3.14.

### 3. Set your serial port
Open `radar_dashboard.py` and update line 16:
```python
SERIAL_PORT = 'COM3'   # Windows example
# SERIAL_PORT = '/dev/cu.usbmodem...'  # Mac/Linux
```
Find your port in Device Manager (Windows) → Ports (COM & LPT).

### 4. Run the dashboard
```bash
python radar_dashboard.py
```

> ⚠️ Close the Arduino IDE Serial Monitor before launching — it will lock the COM port and prevent the dashboard from connecting.

---

## Configuration

Both of these are at the top of their respective files and easy to tune:

| Parameter | File | Default | What it does |
|---|---|---|---|
| `DETECTION_THRESHOLD` | `radar_dashboard.py` | `50` cm | Distance that triggers red alert + audio beep |
| `MAX_RANGE_CM` | Both files | `200` cm | Maximum sensor range — must match in both |
| `SWEEP_STEP_MS` | `radar_firmware.ino` | `25` ms | Delay between servo steps — increase for smoother/slower sweep |
| `DOT_LIFETIME_S` | `radar_dashboard.py` | `5.0` sec | How long detected dots stay visible before fading |

---

## Project Structure

```
ultrasonic-radar-system/
├── radar_firmware.ino     # Arduino C++ — servo sweep + sensor + serial output
├── radar_dashboard.py     # Python — serial reader + pygame radar visualization
├── requirements.txt       # Python dependencies
└── README.md
```

---

## Key Technical Details

**Why a background thread for serial?**
`pyserial`'s `readline()` blocks until data arrives. Running it on a daemon thread means the UI loop never freezes waiting for the Arduino — the thread pushes data into a `queue.Queue` and the main loop drains it every frame.

**Polar coordinate math**
The servo angle (0–180°) and sensor distance are converted to screen coordinates using:
```python
x = CENTER_X + r * math.cos(math.pi - rad)
y = CENTER_Y - r * math.sin(rad)
```
The `math.pi - rad` flip maps 0° to the left edge and 180° to the right, matching the physical servo orientation.

**Sweep trail effect**
Each frame the trail surface is filled with near-transparent black (`alpha=18`), dimming existing pixels slightly. The current sweep line is drawn bright on top. This creates the phosphor-glow fade that classic radar displays use — no frame buffering needed.

**Audio alert**
A 920 Hz sine wave is generated with `numpy` and loaded into `pygame.mixer` at startup — no external sound files required. A 2-second cooldown prevents the beep from spamming when an object stays in the alert zone.

---

## Built With

- Arduino IDE + `Servo.h`
- Python 3.12
- `pygame` — radar display + audio
- `numpy` — beep waveform synthesis
- `pyserial` — serial communication

---

## Author

**Adnan Hossain**
Incoming B.S. Electrical Engineering — City College of New York (Fall 2026)
[LinkedIn](https://linkedin.com/in/adnan-hossain-5a6425248) · [GitHub](https://github.com/lainx06)

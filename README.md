# 👊 Fist Control

Control your system **volume** and **screen brightness** with nothing but your fists and a webcam.  
No buttons. No keyboard. Just physics.

---

## Modes

### One hand in frame — Single mode
```
Press V  →  Volume mode    (lo-fi music starts playing)
Press B  →  Brightness mode  (music stops)

Fist HIGH  →  Value UP
Fist LOW   →  Value DOWN
Open hand  →  Value locks (no change)
```

### Two hands in frame — Dual mode
V and B keys are disabled. Both sliders activate simultaneously:
```
Right hand fist  →  controls Volume
Left hand fist   →  controls Brightness
```
Drop one hand out of frame to return to single mode.

---

## The Concept: You Are the Potentiometer

A hardware potentiometer maps a physical dial position to a voltage — turn it up, more signal reaches the system. This program does the same thing digitally:

```
Physical world              Digital world
─────────────────           ──────────────────────────
Wrist height (Y px)    →    Normalised float [0.0–1.0]
Top of frame           →    1.0  (max value)
Bottom of frame        →    0.0  (min value)
Hand open              →    No change (infinite resistance)
Two fists              →    Two independent potentiometers
```

MediaPipe Hands is the **ADC** (analog-to-digital converter), sampling at ~30 fps.  
An **Exponential Moving Average** (α = 0.3) smooths the raw wrist position before it hits the system APIs.

---

## Hardware Requirements

| Item | Requirement |
|------|-------------|
| OS | Windows 10/11 (64-bit) |
| Python | 3.9 – 3.11 |
| Webcam | Any USB or built-in camera |
| Lighting | Reasonably lit room |

---

## Installation

```bash
# 1. Create a virtual environment
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt
```

> **Note:** `mediapipe==0.10.14` requires Python ≤ 3.11. Python 3.12+ is not supported by this version.

---

## Usage

```bash
python fist_volume.py
```

### Single-hand controls

| Action | Effect |
|--------|--------|
| ✊ Fist **high** | Value increases |
| ✊ Fist **low** | Value decreases |
| ✋ Open hand | Value stays put |
| **V** key | Switch to Volume mode |
| **B** key | Switch to Brightness mode |
| **Q** key | Quit |

### Dual-hand controls (both hands in frame)

| Action | Effect |
|--------|--------|
| Right ✊ high / low | Volume up / down |
| Left ✊ high / low | Brightness up / down |
| Drop one hand | Returns to single mode |

### Tips
- Move **slowly and deliberately** — the smoother intentionally lags slightly to prevent jitter.
- Works best at arm's length (60–90 cm) from the webcam.
- In dual mode, you can move both fists independently at the same time.
- If brightness control doesn't respond, see Troubleshooting below.

---

## How It Works

### Fist detection
MediaPipe returns 21 3-D landmarks per hand. A fist is declared when:
1. All four fingertips (index/middle/ring/pinky) have a `y` coordinate greater than their PIP joints — each finger is curled downward.
2. The thumb tip is closer to the palm (wrist landmark) than the thumb IP joint — thumb is folded in.

### Position mapping
Volume/brightness is read from the **wrist landmark** (landmark 0), normalised to the centre 50% of the frame:
```python
# Only use y positions between 25% and 75% of frame height for full 0→100% range
value = 1.0 - (wrist.y - 0.25) / (0.50)
```

### Hand assignment (dual mode)
MediaPipe labels hands based on the raw (unflipped) image. Since the webcam feed is mirrored for a natural feel, the labels are swapped internally so your physical right hand always controls volume and your physical left hand always controls brightness.

### Volume control
`pycaw` calls `SetMasterVolumeLevelScalar()` on the Windows default audio endpoint — this is your real system volume, identical to dragging the taskbar speaker slider.

### Brightness control
`screen-brightness-control` talks directly to your monitor driver via WMI/DDC. Works on most laptops; may not work on all external monitors depending on GPU driver.

### Music
A lo-fi melody is procedurally generated at startup from sine waves (C major pentatonic, 76 bpm) and saved to a temp WAV. `pygame.mixer` plays it on a loop. In volume mode, the music volume tracks your fist in real time alongside the system volume.

---

## Project Structure

```
fist_volume/
├── fist_volume.py      # Main program
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `No module named 'pycaw'` | `pip install pycaw comtypes` |
| `No module named 'screen_brightness_control'` | `pip install screen-brightness-control` |
| `No module named 'pygame'` | `pip install pygame` |
| Cannot open webcam | Check another app isn't using it; try changing `VideoCapture(0)` to `VideoCapture(1)` |
| Fist not detected reliably | Improve lighting; slow down movement; face palm toward camera |
| Brightness bar moves but screen doesn't change | Your monitor may not support software brightness control via WMI; try a different display |
| Volume changes but music doesn't | Ensure `pygame` is installed and no other app has exclusive audio control |
| Dual mode hands are swapped | Stand directly in front of the camera; avoid extreme angles |
| `mediapipe` install fails | Ensure Python ≤ 3.11 and run `pip install --upgrade pip` first |

---

## License

MIT — do whatever you want with it.

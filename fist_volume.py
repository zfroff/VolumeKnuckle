"""
fist_volume.py
──────────────
Control system volume OR screen brightness with your closed fist via webcam.

  Press V  →  Volume mode  (lo-fi melody starts playing)
  Press B  →  Brightness mode  (music stops)
  Press Q  →  Quit

  Fist HIGH  →  Value UP
  Fist LOW   →  Value DOWN
  Open hand  →  Locked (no change)
"""

import sys
import wave
import math
import tempfile
import os
import threading
import cv2
import numpy as np
import mediapipe as mp

# ── Mode constants ────────────────────────────────────────────────────────────
MODE_VOLUME     = "volume"
MODE_BRIGHTNESS = "brightness"
current_mode    = MODE_VOLUME


# ── Windows volume control (pycaw) ────────────────────────────────────────────
try:
    from ctypes import cast, POINTER
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    _devices   = AudioUtilities.GetSpeakers()
    _interface = _devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    _vol_ctrl  = cast(_interface, POINTER(IAudioEndpointVolume))
    BACKEND    = "pycaw"
except Exception as e:
    print(f"[WARN] pycaw unavailable ({e}).")
    _vol_ctrl = None
    BACKEND   = "none"

def get_volume() -> float:
    if _vol_ctrl:
        return _vol_ctrl.GetMasterVolumeLevelScalar()
    return 0.5

def set_volume(level: float) -> None:
    if _vol_ctrl:
        _vol_ctrl.SetMasterVolumeLevelScalar(max(0.0, min(1.0, level)), None)


# ── Screen brightness ─────────────────────────────────────────────────────────
try:
    import screen_brightness_control as sbc
    BRIGHTNESS_OK = True
except ImportError:
    print("[WARN] screen_brightness_control not found.")
    print("       Run: pip install screen-brightness-control")
    BRIGHTNESS_OK = False

def get_brightness() -> float:
    if not BRIGHTNESS_OK:
        return 0.5
    try:
        val = sbc.get_brightness(display=0)
        return (val[0] if isinstance(val, list) else val) / 100.0
    except Exception:
        return 0.5

def set_brightness(level: float) -> None:
    if not BRIGHTNESS_OK:
        return
    try:
        sbc.set_brightness(int(max(5, min(100, level * 100))), display=0)
    except Exception:
        pass


# ── Music: procedurally generated lo-fi melody ───────────────────────────────
try:
    import pygame
    PYGAME_OK = True
except ImportError:
    print("[WARN] pygame not found. Run: pip install pygame")
    PYGAME_OK = False

_music_file = None
_music_lock = threading.Lock()
_music_on   = False


def _note(freq: float, dur: float, sr: int = 44100, amp: float = 0.20) -> np.ndarray:
    """Sine note with soft attack/release and a warm overtone."""
    n   = int(sr * dur)
    t   = np.linspace(0, dur, n, endpoint=False)
    env = np.ones(n)
    att = min(int(0.04 * sr), n // 4)
    rel = min(int(0.10 * sr), n // 4)
    env[:att]  = np.linspace(0, 1, att)
    env[-rel:] = np.linspace(1, 0, rel)
    sig  = amp * env * np.sin(2 * math.pi * freq * t)
    sig += amp * 0.25 * env * np.sin(4 * math.pi * freq * t)   # octave
    return sig


def _build_song() -> str:
    """Generate a short loopable lo-fi melody and save to a temp WAV."""
    sr  = 44100
    bpm = 76
    beat = 60.0 / bpm

    NOTE = {
        "C3": 130.81, "G3": 196.00,
        "C4": 261.63, "D4": 293.66, "E4": 329.63,
        "G4": 392.00, "A4": 440.00, "C5": 523.25,
    }
    GAP = int(0.022 * sr)   # tiny silence between notes

    melody = [
        ("C4",1),("E4",0.5),("G4",0.5),("A4",1),("G4",1),
        ("E4",0.5),("D4",0.5),("C4",2),
        ("G4",1),("E4",0.5),("C4",0.5),("D4",1),("E4",1),
        ("C4",0.5),("D4",0.5),("C5",2),
    ]
    bass = [
        ("C3",2),("C3",2),("G3",2),("G3",2),
        ("C3",2),("C3",2),("G3",2),("G3",2),
    ]

    def render(seq):
        parts = []
        for name, beats in seq:
            dur = beats * beat
            parts.append(_note(NOTE[name], max(0.05, dur - 0.02)))
            parts.append(np.zeros(GAP))
        return np.concatenate(parts)

    mel = render(melody)
    bas = render(bass)
    L   = max(len(mel), len(bas))
    mel = np.pad(mel, (0, L - len(mel)))
    bas = np.pad(bas, (0, L - len(bas)))

    mix = mel + bas * 0.55
    peak = np.max(np.abs(mix)) + 1e-9
    mix  = mix / peak * 0.65

    pcm = (mix * 32767).astype(np.int16)
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    with wave.open(tmp.name, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return tmp.name


def music_start():
    global _music_file, _music_on
    if not PYGAME_OK:
        return
    with _music_lock:
        if _music_on:
            return
        if _music_file is None:
            print("[Music] Generating lo-fi melody…")
            _music_file = _build_song()
            print("[Music] Done.")
        pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)
        pygame.mixer.music.load(_music_file)
        pygame.mixer.music.play(loops=-1)
        _music_on = True
        print("[Music] Playing ♪")


def music_stop():
    global _music_on
    if not PYGAME_OK:
        return
    with _music_lock:
        if not _music_on:
            return
        try:
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        except Exception:
            pass
        _music_on = False
        print("[Music] Stopped.")


def music_cleanup():
    global _music_file
    music_stop()
    if _music_file and os.path.exists(_music_file):
        try:
            os.unlink(_music_file)
        except Exception:
            pass


# ── MediaPipe ─────────────────────────────────────────────────────────────────
mp_hands = mp.solutions.hands
mp_draw  = mp.solutions.drawing_utils
mp_style = mp.solutions.drawing_styles

FINGERTIP_IDS = [8, 12, 16, 20]
PIP_IDS       = [6, 10, 14, 18]
THUMB_TIP     = 4
THUMB_IP      = 3


def is_fist(lms) -> bool:
    lm = lms.landmark
    curled = all(lm[t].y > lm[p].y for t, p in zip(FINGERTIP_IDS, PIP_IDS))
    thumb  = abs(lm[THUMB_TIP].x - lm[0].x) < abs(lm[THUMB_IP].x - lm[0].x)
    return curled and thumb


def fist_y(lms) -> float:
    return lms.landmark[0].y


def y_to_value(y: float) -> float:
    """Map wrist Y → [0.0, 1.0].  Uses centre 50% of frame for full range."""
    lo, hi = 0.9, 0.3
    y = max(hi, min(lo, y))
    return 1.0 - (y - hi) / (lo - hi)


# ── EMA smoother ──────────────────────────────────────────────────────────────
class EMA:
    def __init__(self, alpha=0.3):
        self.alpha = alpha
        self.value = None

    def update(self, x):
        self.value = x if self.value is None else self.alpha*x + (1-self.alpha)*self.value
        return self.value


# ── Drawing ───────────────────────────────────────────────────────────────────
FONT  = cv2.FONT_HERSHEY_SIMPLEX
WHITE = (255, 255, 255)
DARK  = (12, 12, 12)

MODE_CFG = {
    MODE_VOLUME: {
        "title":   "VOLUME",
        "hint":    "B = Brightness   Q = Quit",
        "accent":  (0, 215, 255),                            # amber/cyan
        "bar_col": lambda v: (int(255-255*v), 210, int(255*v)),
        "icon":    ">>",
    },
    MODE_BRIGHTNESS: {
        "title":   "BRIGHTNESS",
        "hint":    "V = Volume   Q = Quit",
        "accent":  (80, 200, 255),                           # sky blue
        "bar_col": lambda v: (int(80+175*v), int(140+115*v), 255),
        "icon":    "**",
    },
}


def draw_bar(frame, val, x, y, w, h, col_fn):
    cv2.rectangle(frame, (x, y), (x+w, y+h), (40, 40, 40), -1)
    cv2.rectangle(frame, (x, y), (x+w, y+h), (85, 85, 85),  1)
    filled = int(h * val)
    if filled > 0:
        cv2.rectangle(frame, (x, y+h-filled), (x+w, y+h), col_fn(val), -1)
    wy = y + h - int(h * val)
    cv2.rectangle(frame, (x-5, wy-2), (x+w+5, wy+2), WHITE, -1)
    for i in range(11):
        ty = y + int(h * i / 10)
        cv2.line(frame, (x-7, ty), (x-2, ty), (110, 110, 110), 1)


def draw_hud_dual(frame, vol: float, bright: float):
    """HUD for two-hand mode: shows both sliders side by side."""
    fh, fw = frame.shape[:2]

    # Banner
    ov = frame.copy()
    cv2.rectangle(ov, (0, 0), (fw, 56), DARK, -1)
    cv2.addWeighted(ov, 0.68, frame, 0.32, 0, frame)
    cv2.putText(frame, ">>  TWO HAND MODE",
                (14, 38), FONT, 0.82, (0, 255, 180), 2, cv2.LINE_AA)
    cv2.putText(frame, "[ DUAL CONTROL ]",
                (fw - 210, 38), FONT, 0.45, (140,140,140), 1, cv2.LINE_AA)

    # Volume bar (right side, cyan)
    vx, vy, vw, vh = fw - 60, 74, 22, fh - 148
    draw_bar(frame, vol, vx, vy, vw, vh,
             MODE_CFG[MODE_VOLUME]["bar_col"])
    cv2.putText(frame, f"{int(vol*100)}%",
                (vx-14, vy+vh+28), FONT, 0.65, WHITE, 2, cv2.LINE_AA)
    cv2.putText(frame, "VOL", (vx-2, vy-10),
                FONT, 0.38, MODE_CFG[MODE_VOLUME]["accent"], 1, cv2.LINE_AA)

    # Brightness bar (second from right, sky blue)
    bx, by, bw2, bh2 = fw - 108, 74, 22, fh - 148
    draw_bar(frame, bright, bx, by, bw2, bh2,
             MODE_CFG[MODE_BRIGHTNESS]["bar_col"])
    cv2.putText(frame, f"{int(bright*100)}%",
                (bx-14, by+bh2+28), FONT, 0.65, WHITE, 2, cv2.LINE_AA)
    cv2.putText(frame, "BRI", (bx-2, by-10),
                FONT, 0.38, MODE_CFG[MODE_BRIGHTNESS]["accent"], 1, cv2.LINE_AA)

    # Legend at bottom
    ov2 = frame.copy()
    cv2.rectangle(ov2, (0, fh-38), (fw, fh), DARK, -1)
    cv2.addWeighted(ov2, 0.6, frame, 0.4, 0, frame)
    cv2.putText(frame, "Right hand = Volume",
                (14, fh-14), FONT, 0.42,
                MODE_CFG[MODE_VOLUME]["accent"], 1, cv2.LINE_AA)
    cv2.putText(frame, "Left hand = Brightness",
                (fw//2 - 20, fh-14), FONT, 0.42,
                MODE_CFG[MODE_BRIGHTNESS]["accent"], 1, cv2.LINE_AA)
    cv2.putText(frame, "Q = quit",
                (fw - 90, fh-14), FONT, 0.37, (90,90,90), 1, cv2.LINE_AA)



def draw_hud(frame, val, fist_on, fy_val, mode):
    fh, fw = frame.shape[:2]
    cfg    = MODE_CFG[mode]
    acc    = cfg["accent"]

    # Banner
    ov = frame.copy()
    cv2.rectangle(ov, (0, 0), (fw, 56), DARK, -1)
    cv2.addWeighted(ov, 0.68, frame, 0.32, 0, frame)
    cv2.putText(frame, f"{cfg['icon']}  FIST {cfg['title']} CONTROL",
                (14, 38), FONT, 0.82, acc, 2, cv2.LINE_AA)
    cv2.putText(frame, f"[ {cfg['title']} MODE ]",
                (fw - 220, 38), FONT, 0.45, (140,140,140), 1, cv2.LINE_AA)

    # Slider
    bx, by, bw, bh = fw - 60, 74, 22, fh - 148
    draw_bar(frame, val, bx, by, bw, bh, cfg["bar_col"])
    cv2.putText(frame, f"{int(val*100)}%",
                (bx-14, by+bh+28), FONT, 0.7, WHITE, 2, cv2.LINE_AA)
    cv2.putText(frame, cfg["title"][:3],
                (bx, by-10), FONT, 0.40, (160,160,160), 1, cv2.LINE_AA)
    cv2.putText(frame, "^ max", (bx-38, by+14),
                FONT, 0.30, (90,90,90), 1, cv2.LINE_AA)
    cv2.putText(frame, "v min", (bx-38, by+bh),
                FONT, 0.30, (90,90,90), 1, cv2.LINE_AA)

    # Fist status
    GREEN = (0, 255, 128)
    RED   = (0, 80, 255)
    if fist_on and fy_val is not None:
        sc, sl = GREEN, "FIST  ACTIVE"
        arrow  = "^^ UP" if fy_val < 0.35 else ("vv DOWN" if fy_val > 0.65 else "-- HOLD")
    else:
        sc, sl = RED, "Open hand  locked"
        arrow  = ""

    px, py = 14, fh - 58
    ov2 = frame.copy()
    cv2.rectangle(ov2, (px-4, py-24), (px+275, py+16), DARK, -1)
    cv2.addWeighted(ov2, 0.55, frame, 0.45, 0, frame)
    cv2.putText(frame, sl,    (px, py),    FONT, 0.68, sc,    2, cv2.LINE_AA)
    if arrow:
        cv2.putText(frame, arrow, (px, py+26), FONT, 0.52, WHITE, 1, cv2.LINE_AA)

    # Bottom hints
    cv2.putText(frame, cfg["hint"], (14, fh-12),
                FONT, 0.37, (90,90,90), 1, cv2.LINE_AA)

    # Music badge
    if mode == MODE_VOLUME and _music_on:
        cv2.putText(frame, "note playing",
                    (fw//2 - 55, fh-12), FONT, 0.38, (70,185,110), 1, cv2.LINE_AA)


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    global current_mode

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        sys.exit("[ERROR] Cannot open webcam.")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT,  720)

    ema_vol    = EMA(alpha=0.3)   # smoother for volume hand
    ema_bright = EMA(alpha=0.3)   # smoother for brightness hand
    last_vol    = get_volume()
    last_bright = get_brightness()

    # Start in volume mode with music
    threading.Thread(target=music_start, daemon=True).start()

    print("── Fist Control ──────────────────────────────────────")
    print("  ONE hand:  V = Volume mode  |  B = Brightness mode")
    print("  TWO hands: Left = Brightness  |  Right = Volume")
    print("  Fist UP / DOWN  →  change value")
    print("  Open hand       →  locked")
    print("  Q  →  quit")
    print("──────────────────────────────────────────────────────")

    with mp_hands.Hands(
        static_image_mode=False,
        max_num_hands=2,
        min_detection_confidence=0.7,
        min_tracking_confidence=0.6,
    ) as hands:

        while True:
            ok, frame = cap.read()
            if not ok:
                continue

            frame  = cv2.flip(frame, 1)
            rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands.process(rgb)

            # ── Detect how many hands ────────────────────────────────────────
            hand_count = len(result.multi_hand_landmarks) if result.multi_hand_landmarks else 0
            dual_mode  = hand_count == 2

            # ── Per-hand state ───────────────────────────────────────────────
            fist_on  = False   # single-hand mode
            fy_val   = None

            if dual_mode:
                # --- TWO HAND MODE ------------------------------------------
                # Build a dict: "Left"/"Right" → landmark object
                # NOTE: after flip(), MediaPipe's "Left" label = user's right hand
                # so we swap: label "Left" → controls volume, "Right" → brightness
                hands_map = {}
                for hlm, hnd in zip(result.multi_hand_landmarks,
                                    result.multi_handedness):
                    label = hnd.classification[0].label  # "Left" or "Right"
                    hands_map[label] = hlm

                for label, hlm in hands_map.items():
                    mp_draw.draw_landmarks(
                        frame, hlm, mp_hands.HAND_CONNECTIONS,
                        mp_style.get_default_hand_landmarks_style(),
                        mp_style.get_default_hand_connections_style(),
                    )

                    fh, fw = frame.shape[:2]
                    wx = int(hlm.landmark[0].x * fw)
                    wy = int(hlm.landmark[0].y * fh)

                    # After mirroring: "Left" label = user's right hand → volume
                    #                  "Right" label = user's left hand  → brightness
                    if label == "Left":
                        accent = MODE_CFG[MODE_VOLUME]["accent"]
                        if is_fist(hlm):
                            raw_y    = fist_y(hlm)
                            target   = y_to_value(ema_vol.update(raw_y))
                            last_vol = target
                            set_volume(target)
                            if PYGAME_OK and _music_on:
                                pygame.mixer.music.set_volume(target)
                        else:
                            ema_vol.value = None
                    else:
                        accent = MODE_CFG[MODE_BRIGHTNESS]["accent"]
                        if is_fist(hlm):
                            raw_y       = fist_y(hlm)
                            target      = y_to_value(ema_bright.update(raw_y))
                            last_bright = target
                            set_brightness(target)
                        else:
                            ema_bright.value = None

                    cv2.circle(frame, (wx, wy), 18, accent, 3, cv2.LINE_AA)

                draw_hud_dual(frame, last_vol, last_bright)

            else:
                # --- SINGLE HAND MODE ----------------------------------------
                if result.multi_hand_landmarks:
                    hlm = result.multi_hand_landmarks[0]
                    mp_draw.draw_landmarks(
                        frame, hlm, mp_hands.HAND_CONNECTIONS,
                        mp_style.get_default_hand_landmarks_style(),
                        mp_style.get_default_hand_connections_style(),
                    )
                    if is_fist(hlm):
                        fist_on = True
                        raw_y   = fist_y(hlm)
                        fy_val  = raw_y

                        if current_mode == MODE_VOLUME:
                            target   = y_to_value(ema_vol.update(raw_y))
                            last_vol = target
                            set_volume(target)
                            if PYGAME_OK and _music_on:
                                pygame.mixer.music.set_volume(target)
                        else:
                            target      = y_to_value(ema_bright.update(raw_y))
                            last_bright = target
                            set_brightness(target)

                        fh, fw = frame.shape[:2]
                        wx = int(hlm.landmark[0].x * fw)
                        wy = int(hlm.landmark[0].y * fh)
                        cv2.circle(frame, (wx, wy), 18,
                                   MODE_CFG[current_mode]["accent"], 3, cv2.LINE_AA)
                    else:
                        ema_vol.value   = None
                        ema_bright.value = None

                cur_val = last_vol if current_mode == MODE_VOLUME else last_bright
                draw_hud(frame, cur_val, fist_on, fy_val, current_mode)

            cv2.imshow("Fist Control", frame)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            # V/B only active in single-hand mode
            elif not dual_mode and key == ord("v") and current_mode != MODE_VOLUME:
                current_mode      = MODE_VOLUME
                ema_vol.value     = None
                ema_bright.value  = None
                print("[Mode] VOLUME")
                threading.Thread(target=music_start, daemon=True).start()
            elif not dual_mode and key == ord("b") and current_mode != MODE_BRIGHTNESS:
                current_mode      = MODE_BRIGHTNESS
                ema_vol.value     = None
                ema_bright.value  = None
                print("[Mode] BRIGHTNESS")
                threading.Thread(target=music_stop, daemon=True).start()

    cap.release()
    cv2.destroyAllWindows()
    music_cleanup()
    print("Bye!")


if __name__ == "__main__":
    main()

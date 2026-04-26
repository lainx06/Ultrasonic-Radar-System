# ============================================================
#  RADAR DASHBOARD — Pygame real-time visualization
#  Reads "ANGLE,DISTANCE_CM\n" from serial, renders a classic
#  radar PPI (Plan Position Indicator) display.
#
#  Run:  python radar_dashboard.py
#  Quit: ESC or close the window
# ============================================================

import pygame
import serial
import math
import threading
import queue
import time
import sys
import numpy as np

# ── User Configuration ────────────────────────────────────────
SERIAL_PORT           = 'COM3'   # ← Change to your port
BAUD_RATE             = 9600
DETECTION_THRESHOLD   = 50       # cm — alert if closer than this
MAX_RANGE_CM          = 200      # Must match firmware MAX_RANGE_CM

# ── Display ───────────────────────────────────────────────────
WIDTH,  HEIGHT        = 860, 860
CENTER_X, CENTER_Y    = WIDTH // 2,  HEIGHT // 2 + 20
RADAR_RADIUS          = 360
RANGE_RINGS           = 4        # Concentric distance circles
DOT_LIFETIME_S        = 5.0      # Seconds a detected dot stays visible
ALERT_COOLDOWN_S      = 2.0      # Minimum gap between audio beeps

# ── Color Palette (RGB) ───────────────────────────────────────
BG_COLOR        = (5,   12,  5)
GRID_COLOR      = (0,   70,  0)
LABEL_COLOR     = (0,  130,  0)
SWEEP_COLOR     = (0,  255, 80)
DOT_COLOR       = (0,  255, 80)
ALERT_DOT_COLOR = (255,  60, 60)
ALERT_ARC_COLOR = (180,  30, 30)
TEXT_COLOR      = (0,  210, 60)
ALERT_MSG_COLOR = (255,  90, 90)
TITLE_COLOR     = (0,  255, 100)


# ══════════════════════════════════════════════════════════════
#  COORDINATE MATH
#  Radar convention: 0° = left edge, 90° = top, 180° = right.
#  This matches the servo sitting flat: sweeps left→right.
# ══════════════════════════════════════════════════════════════
def polar_to_screen(angle_deg: int, distance_cm: float):
    """Convert (servo angle, sensor distance) → screen (x, y)."""
    r   = (min(distance_cm, MAX_RANGE_CM) / MAX_RANGE_CM) * RADAR_RADIUS
    rad = math.radians(angle_deg)
    x   = CENTER_X + r * math.cos(math.pi - rad)
    y   = CENTER_Y - r * math.sin(rad)
    return int(x), int(y)

def sweep_tip(angle_deg: int):
    """Screen coordinates of the sweep line's outer tip."""
    return polar_to_screen(angle_deg, MAX_RANGE_CM)


# ══════════════════════════════════════════════════════════════
#  AUDIO — generate a short beep tone purely with numpy/pygame
#  (no external sound files needed)
# ══════════════════════════════════════════════════════════════
def make_beep(frequency=920, duration_ms=220, volume=0.6) -> pygame.mixer.Sound:
    sample_rate = 44100
    n_samples   = int(sample_rate * duration_ms / 1000)
    t           = np.linspace(0, duration_ms / 1000, n_samples, endpoint=False)
    wave        = np.sin(2 * np.pi * frequency * t)
    # Quick attack/release envelope to avoid clicks
    fade        = min(200, n_samples // 4)
    wave[:fade] *= np.linspace(0, 1, fade)
    wave[-fade:]*= np.linspace(1, 0, fade)
    wave = (wave * volume * 32767).astype(np.int16)
    stereo = np.column_stack([wave, wave])
    return pygame.sndarray.make_sound(stereo)


# ══════════════════════════════════════════════════════════════
#  SERIAL READER — runs on a background daemon thread
#  Parses "ANGLE,DISTANCE\n" lines and pushes (int, float)
#  tuples onto a thread-safe queue.
# ══════════════════════════════════════════════════════════════
class SerialReader(threading.Thread):
    def __init__(self, port: str, baud: int, out_queue: queue.Queue):
        super().__init__(daemon=True)
        self.port      = port
        self.baud      = baud
        self.out_queue = out_queue

    def run(self):
        try:
            ser = serial.Serial(self.port, self.baud, timeout=1)
        except Exception as exc:
            self.out_queue.put(("ERROR", str(exc)))
            return

        self.out_queue.put(("STATUS", f"Connected on {self.port}"))

        while True:
            try:
                raw = ser.readline().decode("utf-8", errors="ignore").strip()
                if "," in raw:
                    parts = raw.split(",")
                    if len(parts) == 2:
                        angle = int(parts[0])
                        dist  = float(parts[1])
                        self.out_queue.put(("DATA", angle, dist))
            except Exception as exc:
                self.out_queue.put(("ERROR", str(exc)))
                break


# ══════════════════════════════════════════════════════════════
#  STATIC GRID — drawn once onto a Surface for performance
# ══════════════════════════════════════════════════════════════
def build_grid_surface(font_small) -> pygame.Surface:
    surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))

    # Concentric range rings
    for i in range(1, RANGE_RINGS + 1):
        r       = int(RADAR_RADIUS * i / RANGE_RINGS)
        label_m = int(MAX_RANGE_CM * i / RANGE_RINGS)
        pygame.draw.circle(surf, GRID_COLOR, (CENTER_X, CENTER_Y), r, 1)
        lbl = font_small.render(f"{label_m} cm", True, LABEL_COLOR)
        surf.blit(lbl, (CENTER_X + r + 4, CENTER_Y - 14))

    # Angle spokes every 30°
    for deg in range(0, 181, 30):
        rad = math.radians(deg)
        ex  = int(CENTER_X + RADAR_RADIUS * math.cos(math.pi - rad))
        ey  = int(CENTER_Y - RADAR_RADIUS * math.sin(rad))
        pygame.draw.line(surf, GRID_COLOR, (CENTER_X, CENTER_Y), (ex, ey), 1)
        lbl = font_small.render(f"{deg}°", True, LABEL_COLOR)
        surf.blit(lbl, (ex - 12, ey + (5 if ey > CENTER_Y else -18)))

    # Outer semicircle arc
    rect = (CENTER_X - RADAR_RADIUS, CENTER_Y - RADAR_RADIUS,
            RADAR_RADIUS * 2, RADAR_RADIUS * 2)
    pygame.draw.arc(surf, GRID_COLOR, rect, 0, math.pi, 1)

    # Baseline
    pygame.draw.line(surf, GRID_COLOR,
                     (CENTER_X - RADAR_RADIUS, CENTER_Y),
                     (CENTER_X + RADAR_RADIUS, CENTER_Y), 1)
    return surf


# ══════════════════════════════════════════════════════════════
#  ALERT THRESHOLD ARC — drawn once
# ══════════════════════════════════════════════════════════════
def build_alert_arc_surface() -> pygame.Surface:
    surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    r = int((DETECTION_THRESHOLD / MAX_RANGE_CM) * RADAR_RADIUS)
    if r > 0:
        rect = (CENTER_X - r, CENTER_Y - r, r * 2, r * 2)
        pygame.draw.arc(surf, (*ALERT_ARC_COLOR, 160), rect, 0, math.pi, 2)
    return surf


# ══════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════
def main():
    pygame.init()
    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)

    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Ultrasonic Radar System")
    clock = pygame.time.Clock()

    font_large  = pygame.font.SysFont("Courier New", 20, bold=True)
    font_medium = pygame.font.SysFont("Courier New", 16, bold=True)
    font_small  = pygame.font.SysFont("Courier New", 12)

    beep = make_beep()

    # Pre-built static surfaces
    grid_surface      = build_grid_surface(font_small)
    alert_arc_surface = build_alert_arc_surface()

    # Persistent sweep trail surface (SRCALPHA lets us do fade-by-fill)
    trail_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    trail_surface.fill((0, 0, 0, 0))

    # ── State ─────────────────────────────────────────────────
    data_queue      = queue.Queue()
    reader          = SerialReader(SERIAL_PORT, BAUD_RATE, data_queue)
    reader.start()

    current_angle   = 0
    dots            = []   # Each entry: [x, y, birth_time, is_alert]
    last_alert_time = -999.0
    alert_msg       = ""
    status_line     = f"Connecting to {SERIAL_PORT}…"

    # ── Main Loop ─────────────────────────────────────────────
    running = True
    while running:
        now = time.time()

        # ── Events ────────────────────────────────────────────
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        # ── Drain serial queue ────────────────────────────────
        while not data_queue.empty():
            item = data_queue.get_nowait()
            tag  = item[0]

            if tag == "ERROR":
                status_line = f"⚠ Serial error: {item[1]}"

            elif tag == "STATUS":
                status_line = item[1]

            elif tag == "DATA":
                _, angle, dist = item
                current_angle = angle
                is_alert      = dist < DETECTION_THRESHOLD
                sx, sy        = polar_to_screen(angle, dist)
                dots.append([sx, sy, now, is_alert])

                status_line = (
                    f"Port: {SERIAL_PORT}  |  "
                    f"Angle: {angle:3d}°  |  "
                    f"Distance: {dist:6.1f} cm"
                )

                if is_alert and (now - last_alert_time) >= ALERT_COOLDOWN_S:
                    beep.play()
                    last_alert_time = now
                    alert_msg = f"⚠  OBJECT DETECTED  —  {dist:.0f} cm"

        # Expire old dots
        dots = [d for d in dots if (now - d[2]) < DOT_LIFETIME_S]

        # Clear alert banner after cooldown
        if (now - last_alert_time) > ALERT_COOLDOWN_S * 1.5:
            alert_msg = ""

        # ── Render ────────────────────────────────────────────

        # 1. Background
        screen.fill(BG_COLOR)

        # 2. Sweep trail fade:
        #    Fill with near-transparent black → dims existing pixels each frame
        trail_surface.fill((0, 0, 0, 18))
        tip_x, tip_y = sweep_tip(current_angle)
        pygame.draw.line(trail_surface, (*SWEEP_COLOR, 200),
                         (CENTER_X, CENTER_Y), (tip_x, tip_y), 2)
        screen.blit(trail_surface, (0, 0))

        # 3. Static grid (on top of trail so lines stay crisp)
        screen.blit(grid_surface, (0, 0))

        # 4. Alert threshold arc
        screen.blit(alert_arc_surface, (0, 0))

        # 5. Detected dots (fading by age)
        for (dx, dy, birth, is_alert_dot) in dots:
            age_ratio = (now - birth) / DOT_LIFETIME_S
            alpha     = int(255 * (1.0 - age_ratio))
            color     = ALERT_DOT_COLOR if is_alert_dot else DOT_COLOR
            radius    = 6 if is_alert_dot else 4
            dot_surf  = pygame.Surface((radius*2+2, radius*2+2), pygame.SRCALPHA)
            pygame.draw.circle(dot_surf, (*color, alpha), (radius+1, radius+1), radius)
            screen.blit(dot_surf, (dx - radius - 1, dy - radius - 1))

        # 6. Bright sweep line (drawn last so it's always on top)
        pygame.draw.line(screen, SWEEP_COLOR,
                         (CENTER_X, CENTER_Y), (tip_x, tip_y), 2)
        # Small glow at centre
        pygame.draw.circle(screen, SWEEP_COLOR, (CENTER_X, CENTER_Y), 4)

        # 7. HUD text
        title_surf = font_large.render("ULTRASONIC RADAR SYSTEM", True, TITLE_COLOR)
        screen.blit(title_surf, (WIDTH//2 - title_surf.get_width()//2, 10))

        thresh_lbl = font_small.render(
            f"Alert zone: < {DETECTION_THRESHOLD} cm", True, ALERT_ARC_COLOR)
        screen.blit(thresh_lbl, (10, HEIGHT - 44))

        status_surf = font_small.render(status_line, True, TEXT_COLOR)
        screen.blit(status_surf, (10, HEIGHT - 24))

        if alert_msg:
            banner = font_medium.render(alert_msg, True, ALERT_MSG_COLOR)
            screen.blit(banner, (WIDTH//2 - banner.get_width()//2, 38))

        pygame.display.flip()
        clock.tick(60)   # Cap at 60 fps

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()

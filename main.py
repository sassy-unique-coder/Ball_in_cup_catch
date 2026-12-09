"""
Ball-in-Cup Catch
=================
A single-file Pygame arcade game.  Catch falling balls with a sliding cup,
avoid bombs, collect hearts, and chase a rising high score.

Controls
--------
Left / Right  or  A / D  : move cup
Mouse                     : optional – cup tracks cursor (hold to enable)
SPACE                     : start / restart
P                         : pause / resume
Esc                       : quit
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List, Optional

import pygame

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

WIN_W, WIN_H = 800, 600
FPS_TARGET = 60
MAX_DT = 0.05           # clamp delta-time to avoid physics tunnelling

HIGH_SCORE_FILE = "highscore.json"

# Colours
C_SKY_TOP    = (30,  60, 120)
C_SKY_BOT    = (80, 140, 200)
C_WHITE      = (255, 255, 255)
C_BLACK      = (  0,   0,   0)
C_YELLOW     = (255, 220,  30)
C_GOLD       = (255, 180,   0)
C_RED        = (220,  40,  40)
C_PINK       = (255, 100, 130)
C_GREEN      = ( 50, 205,  50)
C_SHADOW     = (  0,   0,   0, 80)
C_HUD_TEXT   = (255, 255, 255)
C_COMBO_TEXT = (255, 230,  80)
C_LEVEL_TEXT = (100, 255, 180)

# Cup geometry / physics
CUP_BOT_W   = 60        # bottom inner width
CUP_TOP_W   = 110       # mouth opening width
CUP_HEIGHT  = 55        # cup body height
CUP_RIM_H   = 8         # rim ellipse height
CUP_Y_OFF   = 80        # distance from bottom of window to cup base
CUP_COLOR_A = ( 60,  80, 160)
CUP_COLOR_B = (100, 130, 220)
CUP_RIM_COL = (200, 215, 255)

CUP_ACCEL   = 2200.0    # px/s²
CUP_FRIC    = 7.0       # friction coefficient (exp decay per second)
CUP_MAX_VEL = 550.0     # px/s
CUP_TILT_MAX = 0.18     # radians

# Ball
BALL_RADIUS  = 14
GRAVITY      = 380.0    # px/s²

# Ball type colours and point values
BALL_COLORS = {
    "normal": (220,  80,  80),
    "golden": (255, 210,   0),
    "bomb":   ( 40,  40,  40),
    "heart":  (255,  80, 120),
}
BALL_POINTS = {"normal": 10, "golden": 50, "bomb": 0, "heart": 0}

# Difficulty
SPAWN_INTERVAL_START = 1.2   # seconds
SPAWN_INTERVAL_MIN   = 0.38
SPAWN_SPEED_BASE     = 160.0 # initial ball fall speed (px/s at spawn)
SPAWN_SPEED_MAX      = 420.0
DIFFICULTY_RAMP      = 0.012 # speed added per catch

LEVEL_THRESHOLDS = [10, 20, 40, 65, 100, 150]  # catch milestones per level-up

# Combo multipliers  {min_combo: multiplier}
COMBO_RULES = {20: 4, 10: 3, 5: 2}

# Particles
PARTICLE_COUNT  = 18
PARTICLE_LIFE   = 0.55   # seconds
PARTICLE_SPEED  = 140.0

# Clouds
CLOUD_COUNT = 6
CLOUD_SPEED = 18.0       # px/s

# Screen shake
SHAKE_DURATION = 0.25    # s
SHAKE_AMPLITUDE = 5      # px

# Lives
MAX_LIVES = 5
START_LIVES = 3

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t

def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))

def load_high_score() -> int:
    try:
        with open(HIGH_SCORE_FILE, "r") as f:
            return int(json.load(f).get("high_score", 0))
    except Exception:
        return 0

def save_high_score(score: int) -> None:
    try:
        with open(HIGH_SCORE_FILE, "w") as f:
            json.dump({"high_score": score}, f)
    except Exception:
        pass

def draw_text_shadow(surf: pygame.Surface, text: str, font: pygame.font.Font,
                     color: tuple, x: int, y: int,
                     center: bool = False, shadow_offset: int = 2) -> None:
    shadow = font.render(text, True, (0, 0, 0))
    main   = font.render(text, True, color)
    if center:
        rect = main.get_rect(center=(x, y))
        surf.blit(shadow, (rect.x + shadow_offset, rect.y + shadow_offset))
        surf.blit(main, rect)
    else:
        surf.blit(shadow, (x + shadow_offset, y + shadow_offset))
        surf.blit(main, (x, y))

# ---------------------------------------------------------------------------
# Ball
# ---------------------------------------------------------------------------

class BallType(Enum):
    NORMAL = auto()
    GOLDEN = auto()
    BOMB   = auto()
    HEART  = auto()

@dataclass
class Ball:
    """A single falling ball."""
    x: float
    y: float
    vy: float
    kind: BallType
    radius: int = BALL_RADIUS

    # trail: list of (x, y, alpha) snapshots
    trail: list = field(default_factory=list)
    _trail_timer: float = 0.0

    @property
    def color(self) -> tuple:
        return BALL_COLORS[self.kind.name.lower()]

    @property
    def points(self) -> int:
        return BALL_POINTS[self.kind.name.lower()]

    def update(self, dt: float) -> None:
        self.vy += GRAVITY * dt
        self.y  += self.vy * dt
        self.x  += 0.0   # horizontal drift could be added here

        # Trail snapshots every ~30 ms
        self._trail_timer += dt
        if self._trail_timer >= 0.03:
            self._trail_timer = 0.0
            self.trail.append([self.x, self.y, 1.0])
        # Fade trail
        for t in self.trail:
            t[2] -= dt * 3.5
        self.trail = [t for t in self.trail if t[2] > 0]

    def draw(self, surf: pygame.Surface, offset: tuple = (0, 0)) -> None:
        ox, oy = offset

        # Trail
        for tx, ty, alpha in self.trail:
            a = int(clamp(alpha * 120, 0, 120))
            radius = max(2, int(self.radius * alpha * 0.7))
            s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            r, g, b = self.color
            pygame.draw.circle(s, (r, g, b, a), (radius, radius), radius)
            surf.blit(s, (int(tx - radius + ox), int(ty - radius + oy)))

        cx, cy = int(self.x + ox), int(self.y + oy)
        r, g, b = self.color

        # Main circle
        pygame.draw.circle(surf, self.color, (cx, cy), self.radius)

        # Glossy highlight
        hl_x = cx - self.radius // 3
        hl_y = cy - self.radius // 3
        hl_r = max(2, self.radius // 3)
        hl_col = (min(255, r + 80), min(255, g + 80), min(255, b + 80))
        pygame.draw.circle(surf, hl_col, (hl_x, hl_y), hl_r)

        # Special decorations
        if self.kind == BallType.BOMB:
            # Fuse / spike lines
            for i in range(6):
                angle = math.radians(i * 60)
                ex = cx + int(math.cos(angle) * (self.radius + 5))
                ey = cy + int(math.sin(angle) * (self.radius + 5))
                pygame.draw.line(surf, (200, 150, 50), (cx, cy), (ex, ey), 2)
            pygame.draw.circle(surf, (220, 80, 0),
                               (cx - self.radius // 2, cy - self.radius // 2), 4)
        elif self.kind == BallType.HEART:
            # Tiny heart symbol
            hx, hy = cx, cy
            pygame.draw.circle(surf, C_WHITE, (hx - 4, hy - 2), 4)
            pygame.draw.circle(surf, C_WHITE, (hx + 4, hy - 2), 4)
            pts = [(hx - 8, hy - 2), (hx, hy + 7), (hx + 8, hy - 2)]
            pygame.draw.polygon(surf, C_WHITE, pts)
        elif self.kind == BallType.GOLDEN:
            # Star highlight
            pygame.draw.circle(surf, C_WHITE, (cx + self.radius // 3,
                                                cy + self.radius // 3), 3)

# ---------------------------------------------------------------------------
# Particle & FloatingText
# ---------------------------------------------------------------------------

@dataclass
class Particle:
    x: float; y: float
    vx: float; vy: float
    color: tuple
    life: float = PARTICLE_LIFE
    max_life: float = PARTICLE_LIFE

    def update(self, dt: float) -> bool:
        self.x  += self.vx * dt
        self.y  += self.vy * dt
        self.vy += 60 * dt   # slight gravity on particles
        self.life -= dt
        return self.life > 0

    def draw(self, surf: pygame.Surface, offset: tuple = (0, 0)) -> None:
        alpha = int(clamp(self.life / self.max_life * 220, 0, 220))
        size  = max(2, int(4 * self.life / self.max_life))
        s = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
        r, g, b = self.color
        pygame.draw.circle(s, (r, g, b, alpha), (size, size), size)
        surf.blit(s, (int(self.x - size + offset[0]),
                      int(self.y - size + offset[1])))


@dataclass
class FloatingText:
    text: str
    x: float; y: float
    color: tuple
    life: float = 1.0
    max_life: float = 1.0
    vy: float = -55.0

    def update(self, dt: float) -> bool:
        self.y   += self.vy * dt
        self.life -= dt
        return self.life > 0

    def draw(self, surf: pygame.Surface, font: pygame.font.Font,
             offset: tuple = (0, 0)) -> None:
        alpha = int(clamp(self.life / self.max_life * 255, 0, 255))
        rendered = font.render(self.text, True, self.color)
        s = pygame.Surface(rendered.get_size(), pygame.SRCALPHA)
        s.blit(rendered, (0, 0))
        s.set_alpha(alpha)
        surf.blit(s, (int(self.x - rendered.get_width() / 2 + offset[0]),
                      int(self.y + offset[1])))


class ParticleSystem:
    def __init__(self) -> None:
        self.particles: List[Particle] = []
        self.texts:     List[FloatingText] = []

    def burst(self, x: float, y: float, color: tuple,
              count: int = PARTICLE_COUNT) -> None:
        for _ in range(count):
            angle = random.uniform(0, math.pi * 2)
            speed = random.uniform(40, PARTICLE_SPEED)
            self.particles.append(Particle(
                x=x, y=y,
                vx=math.cos(angle) * speed,
                vy=math.sin(angle) * speed - 30,
                color=color,
                life=random.uniform(0.3, PARTICLE_LIFE),
                max_life=PARTICLE_LIFE,
            ))

    def add_text(self, text: str, x: float, y: float, color: tuple) -> None:
        self.texts.append(FloatingText(text=text, x=x, y=y, color=color))

    def update(self, dt: float) -> None:
        self.particles = [p for p in self.particles if p.update(dt)]
        self.texts     = [t for t in self.texts     if t.update(dt)]

    def draw(self, surf: pygame.Surface, font: pygame.font.Font,
             offset: tuple = (0, 0)) -> None:
        for p in self.particles:
            p.draw(surf, offset)
        for t in self.texts:
            t.draw(surf, font, offset)

# ---------------------------------------------------------------------------
# Cup
# ---------------------------------------------------------------------------

class Cup:
    """Wide-mouthed trapezoid cup with smooth physics."""

    def __init__(self) -> None:
        self.x:    float = WIN_W / 2          # center of cup
        self.vel:  float = 0.0
        self.tilt: float = 0.0               # radians, for visual lean
        self.squash: float = 0.0             # 0–1, for catch animation
        self._squash_vel: float = 0.0

        # Bottom of cup Y
        self.base_y: int = WIN_H - CUP_Y_OFF

    # -- geometry accessors --------------------------------------------------
    @property
    def mouth_y(self) -> float:
        return self.base_y - CUP_HEIGHT

    @property
    def left_edge(self) -> float:
        return self.x - CUP_TOP_W / 2

    @property
    def right_edge(self) -> float:
        return self.x + CUP_TOP_W / 2

    @property
    def inner_left(self) -> float:
        return self.left_edge + 8    # inside the rim

    @property
    def inner_right(self) -> float:
        return self.right_edge - 8

    # -- update --------------------------------------------------------------
    def update(self, dt: float, keys: pygame.key.ScancodeWrapper,
               mouse_x: Optional[int]) -> None:
        accel = 0.0
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            accel -= CUP_ACCEL
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            accel += CUP_ACCEL

        if mouse_x is not None:
            # Gentle mouse follow
            diff = mouse_x - self.x
            accel += clamp(diff * 8.0, -CUP_ACCEL, CUP_ACCEL)

        self.vel += accel * dt
        # Frame-rate independent friction: vel *= exp(-friction * dt)
        self.vel *= math.exp(-CUP_FRIC * dt)
        self.vel  = clamp(self.vel, -CUP_MAX_VEL, CUP_MAX_VEL)
        self.x   += self.vel * dt

        # Clamp to window
        half = CUP_TOP_W / 2
        self.x = clamp(self.x, half, WIN_W - half)

        # Visual tilt toward movement direction
        target_tilt = (self.vel / CUP_MAX_VEL) * CUP_TILT_MAX
        self.tilt += (target_tilt - self.tilt) * min(1.0, dt * 12)

        # Squash-stretch spring damper
        self._squash_vel -= (self.squash * 800 + self._squash_vel * 14) * dt
        self.squash = clamp(self.squash + self._squash_vel * dt, -0.3, 1.0)

    def trigger_squash(self) -> None:
        self._squash_vel = 12.0

    # -- draw ----------------------------------------------------------------
    def draw(self, surf: pygame.Surface, offset: tuple = (0, 0)) -> None:
        ox, oy = offset
        cx = int(self.x + ox)
        base_y = self.base_y + oy

        sq = 1.0 + self.squash * 0.15
        h  = int(CUP_HEIGHT * sq)
        tw = int(CUP_TOP_W / sq)
        bw = int(CUP_BOT_W / sq)

        mouth_y = base_y - h

        # Trapezoid points (rotated by tilt)
        def rot(px: float, py: float) -> tuple:
            # rotate around cup center
            rx = px - cx; ry = py - base_y
            cos_t = math.cos(self.tilt); sin_t = math.sin(self.tilt)
            return (cx + rx * cos_t - ry * sin_t + 0.5,
                    base_y + rx * sin_t + ry * cos_t + 0.5)

        tl = rot(cx - tw / 2, mouth_y)
        tr = rot(cx + tw / 2, mouth_y)
        br = rot(cx + bw / 2, base_y)
        bl = rot(cx - bw / 2, base_y)

        # Shadow on ground
        shadow_surf = pygame.Surface((tw + 20, 12), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (0, 0, 0, 50),
                            shadow_surf.get_rect())
        surf.blit(shadow_surf, (cx - (tw + 20) // 2, base_y - 4))

        # Body gradient: draw two layered polygons for gradient illusion
        pygame.draw.polygon(surf, CUP_COLOR_A, [tl, tr, br, bl])
        # Lighter inner highlight strip
        margin = 8
        tl2 = rot(cx - tw / 2 + margin, mouth_y + margin)
        tr2 = rot(cx + tw / 2 - margin, mouth_y + margin)
        br2 = rot(cx + bw / 2 - 4,     base_y  - 4)
        bl2 = rot(cx - bw / 2 + 4,     base_y  - 4)
        pygame.draw.polygon(surf, CUP_COLOR_B, [tl2, tr2, br2, bl2])

        # Rim ellipse
        rim_rect = pygame.Rect(cx - tw // 2, mouth_y - CUP_RIM_H // 2,
                               tw, CUP_RIM_H * 2)
        rim_surf = pygame.Surface((tw, CUP_RIM_H * 2 + 4), pygame.SRCALPHA)
        pygame.draw.ellipse(rim_surf, (*CUP_RIM_COL, 220),
                            (0, 0, tw, CUP_RIM_H * 2))
        # Apply tilt to rim by rotating the surface
        rotated_rim = pygame.transform.rotate(rim_surf,
                                              -math.degrees(self.tilt))
        rim_blit = rotated_rim.get_rect(center=(cx, int(mouth_y + ox * 0)))
        rim_blit.center = (cx, mouth_y)
        surf.blit(rotated_rim, rim_blit)

# ---------------------------------------------------------------------------
# Spawner
# ---------------------------------------------------------------------------

class Spawner:
    """Manages timed ball spawning with difficulty scaling."""

    def __init__(self, rng: random.Random) -> None:
        self.rng       = rng
        self.timer     = 0.0
        self.interval  = SPAWN_INTERVAL_START
        self.speed     = SPAWN_SPEED_BASE
        self.catches   = 0
        self.level     = 1

    def update(self, dt: float) -> Optional[Ball]:
        self.timer += dt
        if self.timer < self.interval:
            return None
        self.timer = 0.0
        return self._spawn()

    def _spawn(self) -> Ball:
        x   = self.rng.uniform(BALL_RADIUS + 20, WIN_W - BALL_RADIUS - 20)
        vy  = self.rng.uniform(self.speed * 0.8, self.speed * 1.2)
        roll = self.rng.random()

        if roll < 0.04:
            kind = BallType.HEART
        elif roll < 0.10:
            kind = BallType.BOMB
        elif roll < 0.22:
            kind = BallType.GOLDEN
            vy  *= 1.35
        else:
            kind = BallType.NORMAL

        return Ball(x=x, y=-BALL_RADIUS * 2, vy=vy, kind=kind)

    def on_catch(self) -> bool:
        """Call when a ball is caught. Returns True if level-up occurred."""
        self.catches += 1
        # Increase speed gradually
        self.speed = min(SPAWN_SPEED_MAX,
                         SPAWN_SPEED_BASE + self.catches * DIFFICULTY_RAMP * 10)
        # Shrink spawn interval
        progress = self.catches / 100.0
        self.interval = max(SPAWN_INTERVAL_MIN,
                            SPAWN_INTERVAL_START - progress * 0.8)

        # Level up?
        if (self.level - 1 < len(LEVEL_THRESHOLDS) and
                self.catches >= LEVEL_THRESHOLDS[self.level - 1]):
            self.level += 1
            return True
        return False

# ---------------------------------------------------------------------------
# Cloud
# ---------------------------------------------------------------------------

@dataclass
class Cloud:
    x: float; y: float
    w: float; h: float
    speed: float

    def update(self, dt: float) -> None:
        self.x += self.speed * dt
        if self.x > WIN_W + self.w:
            self.x = -self.w

    def draw(self, surf: pygame.Surface) -> None:
        cx, cy = int(self.x), int(self.y)
        color = (220, 230, 255)
        pygame.draw.ellipse(surf, color,
                            (cx, cy, int(self.w), int(self.h)))
        pygame.draw.ellipse(surf, color,
                            (cx + int(self.w * 0.2), cy - int(self.h * 0.4),
                             int(self.w * 0.6), int(self.h * 0.8)))
        pygame.draw.ellipse(surf, color,
                            (cx + int(self.w * 0.5), cy - int(self.h * 0.2),
                             int(self.w * 0.45), int(self.h * 0.65)))


# ---------------------------------------------------------------------------
# HUD
# ---------------------------------------------------------------------------

class HUD:
    def __init__(self, fonts: dict) -> None:
        self.fonts = fonts

    def draw(self, surf: pygame.Surface, score: int, high_score: int,
             lives: int, level: int, combo: int,
             cup_x: float, level_banner: float) -> None:
        f_main  = self.fonts["main"]
        f_big   = self.fonts["big"]
        f_small = self.fonts["small"]

        # Score
        draw_text_shadow(surf, f"Score: {score}", f_main,
                         C_HUD_TEXT, 16, 10)
        # High score
        hs_text = f"Best: {high_score}"
        draw_text_shadow(surf, hs_text, f_main, C_HUD_TEXT,
                         WIN_W // 2, 10, center=True)
        # Level
        draw_text_shadow(surf, f"Lv {level}", f_small,
                         C_LEVEL_TEXT, WIN_W // 2 - 28, 38, center=True)

        # Lives (hearts)
        heart_x = WIN_W - 20
        for i in range(MAX_LIVES):
            filled = i < lives
            hx = heart_x - i * 28
            self._draw_heart(surf, hx, 20, filled)

        # Combo
        mult = self._combo_mult(combo)
        if mult > 1:
            txt = f"x{mult} combo!"
            draw_text_shadow(surf, txt, f_small, C_COMBO_TEXT,
                             int(cup_x), WIN_H - CUP_Y_OFF - CUP_HEIGHT - 28,
                             center=True)

        # Level-up banner
        if level_banner > 0:
            alpha = int(clamp(level_banner * 255, 0, 255))
            s = pygame.Surface((WIN_W, 60), pygame.SRCALPHA)
            s.fill((0, 0, 0, 60))
            surf.blit(s, (0, WIN_H // 2 - 30))
            ba = font_render_alpha(f_big, f"LEVEL {level}!", C_LEVEL_TEXT, alpha)
            rect = ba.get_rect(center=(WIN_W // 2, WIN_H // 2))
            surf.blit(ba, rect)

    def _combo_mult(self, combo: int) -> int:
        for threshold in sorted(COMBO_RULES.keys(), reverse=True):
            if combo >= threshold:
                return COMBO_RULES[threshold]
        return 1

    def _draw_heart(self, surf: pygame.Surface, cx: int, cy: int,
                    filled: bool) -> None:
        color = (220, 60, 80) if filled else (80, 80, 100)
        pygame.draw.circle(surf, color, (cx - 5, cy), 6)
        pygame.draw.circle(surf, color, (cx + 5, cy), 6)
        pygame.draw.polygon(surf, color,
                            [(cx - 11, cy + 2), (cx, cy + 13), (cx + 11, cy + 2)])


def font_render_alpha(font: pygame.font.Font, text: str,
                      color: tuple, alpha: int) -> pygame.Surface:
    s = font.render(text, True, color)
    s.set_alpha(alpha)
    return s

# ---------------------------------------------------------------------------
# Game
# ---------------------------------------------------------------------------

class GameState(Enum):
    TITLE    = auto()
    PLAYING  = auto()
    PAUSED   = auto()
    GAME_OVER = auto()


class Game:
    """Main game controller: loop, state machine, and coordination."""

    def __init__(self, seed: Optional[int] = None) -> None:
        pygame.init()
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption("Ball-in-Cup Catch")
        self.clock = pygame.time.Clock()

        # Fonts
        self.fonts = {
            "main":  pygame.font.SysFont("segoeui", 22, bold=True),
            "big":   pygame.font.SysFont("segoeui", 42, bold=True),
            "small": pygame.font.SysFont("segoeui", 17, bold=True),
            "title": pygame.font.SysFont("segoeui", 56, bold=True),
        }

        self.high_score: int = load_high_score()
        self.seed = seed

        # Pre-render sky gradient
        self._sky = self._make_sky()

        # Clouds (shared across game sessions)
        rng0 = random.Random(42)
        self.clouds = [
            Cloud(
                x=rng0.uniform(-100, WIN_W),
                y=rng0.uniform(20, 220),
                w=rng0.uniform(80, 160),
                h=rng0.uniform(28, 50),
                speed=rng0.uniform(8, CLOUD_SPEED),
            )
            for _ in range(CLOUD_COUNT)
        ]

        self.state = GameState.TITLE
        self._reset()

    # -- Setup ---------------------------------------------------------------
    def _reset(self) -> None:
        rng = random.Random(self.seed)
        self.cup             = Cup()
        self.balls: List[Ball]= []
        self.particles       = ParticleSystem()
        self.spawner         = Spawner(rng)
        self.hud             = HUD(self.fonts)

        self.score:    int   = 0
        self.lives:    int   = START_LIVES
        self.combo:    int   = 0
        self.shake_t:  float = 0.0
        self.flash_t:  float = 0.0   # red edge flash
        self.level_banner: float = 0.0   # countdown timer for banner

        self.use_mouse: bool = False   # toggled by mouse movement

    # -- Sky gradient --------------------------------------------------------
    @staticmethod
    def _make_sky() -> pygame.Surface:
        sky = pygame.Surface((WIN_W, WIN_H))
        for y in range(WIN_H):
            t = y / WIN_H
            r = int(lerp(C_SKY_TOP[0], C_SKY_BOT[0], t))
            g = int(lerp(C_SKY_TOP[1], C_SKY_BOT[1], t))
            b = int(lerp(C_SKY_TOP[2], C_SKY_BOT[2], t))
            pygame.draw.line(sky, (r, g, b), (0, y), (WIN_W, y))
        return sky

    # -- Combo multiplier ----------------------------------------------------
    def _combo_mult(self) -> int:
        for threshold in sorted(COMBO_RULES.keys(), reverse=True):
            if self.combo >= threshold:
                return COMBO_RULES[threshold]
        return 1

    # -- Main loop -----------------------------------------------------------
    def run(self) -> None:
        running = True
        while running:
            dt = min(self.clock.tick(FPS_TARGET) / 1000.0, MAX_DT)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    running = self._handle_key(event.key)
                elif event.type == pygame.MOUSEMOTION:
                    self.use_mouse = True

            self._update(dt)
            self._draw()
            pygame.display.flip()

        self._quit()

    # -- Event handling ------------------------------------------------------
    def _handle_key(self, key: int) -> bool:
        if key == pygame.K_ESCAPE:
            return False  # quit

        if self.state == GameState.TITLE:
            if key == pygame.K_SPACE:
                self._reset()
                self.state = GameState.PLAYING

        elif self.state == GameState.PLAYING:
            if key == pygame.K_p:
                self.state = GameState.PAUSED

        elif self.state == GameState.PAUSED:
            if key == pygame.K_p or key == pygame.K_SPACE:
                self.state = GameState.PLAYING

        elif self.state == GameState.GAME_OVER:
            if key == pygame.K_SPACE:
                self._reset()
                self.state = GameState.PLAYING

        return True

    # -- Update --------------------------------------------------------------
    def _update(self, dt: float) -> None:
        # Update clouds always
        for c in self.clouds:
            c.update(dt)

        if self.state != GameState.PLAYING:
            return

        keys = pygame.key.get_pressed()
        mouse_x = pygame.mouse.get_pos()[0] if self.use_mouse else None
        # Reset mouse flag each frame; re-set when motion event arrives
        self.use_mouse = False

        self.cup.update(dt, keys, mouse_x)

        # Spawn
        new_ball = self.spawner.update(dt)
        if new_ball:
            self.balls.append(new_ball)

        # Update balls and check collisions
        survived = []
        for ball in self.balls:
            ball.update(dt)
            result = self._check_ball(ball)
            if result == "caught":
                pass   # removed, handled inside _check_ball
            elif result == "missed":
                pass   # removed
            else:
                survived.append(ball)
        self.balls = survived

        self.particles.update(dt)

        # Timers
        if self.shake_t > 0:
            self.shake_t = max(0.0, self.shake_t - dt)
        if self.flash_t > 0:
            self.flash_t = max(0.0, self.flash_t - dt)
        if self.level_banner > 0:
            self.level_banner = max(0.0, self.level_banner - dt)

        # Game over?
        if self.lives <= 0:
            if self.score > self.high_score:
                self.high_score = self.score
                save_high_score(self.high_score)
            self.state = GameState.GAME_OVER

    def _check_ball(self, ball: Ball) -> str:
        """
        Returns 'caught', 'missed', or '' (still in play).
        Applies side effects (score, lives, particles).
        """
        cup  = self.cup

        # Below bottom of screen → definite miss
        if ball.y - ball.radius > WIN_H + 20:
            if ball.kind != BallType.BOMB:
                self._on_miss()
            return "missed"

        # Has ball reached the mouth line?
        if ball.y + ball.radius < cup.mouth_y:
            return ""   # still falling

        # Ball center past mouth plane
        bx = ball.x
        inside = cup.inner_left <= bx <= cup.inner_right

        if inside:
            self._on_catch(ball)
            return "caught"

        # Passed below the cup without being caught
        if ball.y - ball.radius > cup.mouth_y + 10:
            if ball.kind != BallType.BOMB:
                self._on_miss()
            else:
                # Bomb safely dodged — no penalty
                pass
            return "missed"

        return ""

    def _on_catch(self, ball: Ball) -> None:
        if ball.kind == BallType.BOMB:
            # Caught a bomb → lose life
            self.combo = 0
            self.lives -= 1
            self.shake_t = SHAKE_DURATION
            self.flash_t = 0.4
            self.particles.burst(ball.x, ball.y, (200, 80, 0), count=10)
            self.particles.add_text("BOMB!", ball.x, ball.y - 20, C_RED)
            self.cup.trigger_squash()
            return

        if ball.kind == BallType.HEART:
            self.lives = min(MAX_LIVES, self.lives + 1)
            self.particles.burst(ball.x, ball.y, C_PINK, count=12)
            self.particles.add_text("+❤", ball.x, ball.y - 20, C_PINK)
            self.cup.trigger_squash()
            return

        # Normal / Golden
        self.combo += 1
        mult  = self._combo_mult()
        pts   = ball.points * mult
        self.score += pts

        level_up = self.spawner.on_catch()
        if level_up:
            self.level_banner = 2.0

        label = f"+{pts}" + (f" x{mult}" if mult > 1 else "")
        color = C_GOLD if ball.kind == BallType.GOLDEN else C_HUD_TEXT
        self.particles.burst(ball.x, ball.y, ball.color)
        self.particles.add_text(label, ball.x, ball.y - 20, color)
        self.cup.trigger_squash()

    def _on_miss(self) -> None:
        self.lives -= 1
        self.combo  = 0
        self.shake_t = SHAKE_DURATION
        self.flash_t = 0.35

    # -- Draw ----------------------------------------------------------------
    def _draw(self) -> None:
        # Screen shake offset
        shake_off = (0, 0)
        if self.shake_t > 0:
            amp = int(SHAKE_AMPLITUDE * self.shake_t / SHAKE_DURATION)
            shake_off = (random.randint(-amp, amp), random.randint(-amp, amp))

        self.screen.blit(self._sky, shake_off)

        # Clouds
        for c in self.clouds:
            c.draw(self.screen)

        if self.state == GameState.TITLE:
            self._draw_title()
        elif self.state in (GameState.PLAYING, GameState.PAUSED):
            self._draw_game(shake_off)
            if self.state == GameState.PAUSED:
                self._draw_pause()
        elif self.state == GameState.GAME_OVER:
            self._draw_game(shake_off)
            self._draw_game_over()

        # Red edge flash on miss
        if self.flash_t > 0:
            alpha = int(clamp(self.flash_t / 0.35 * 140, 0, 140))
            flash = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
            border = 28
            pygame.draw.rect(flash, (220, 30, 30, alpha),
                             (0, 0, WIN_W, border))
            pygame.draw.rect(flash, (220, 30, 30, alpha),
                             (0, WIN_H - border, WIN_W, border))
            pygame.draw.rect(flash, (220, 30, 30, alpha),
                             (0, 0, border, WIN_H))
            pygame.draw.rect(flash, (220, 30, 30, alpha),
                             (WIN_W - border, 0, border, WIN_H))
            self.screen.blit(flash, (0, 0))

    def _draw_game(self, offset: tuple) -> None:
        # Ground line
        pygame.draw.line(self.screen, (60, 100, 160),
                         (0, WIN_H - CUP_Y_OFF + 8),
                         (WIN_W, WIN_H - CUP_Y_OFF + 8), 2)

        # Cup
        self.cup.draw(self.screen, offset)

        # Balls
        for ball in self.balls:
            ball.draw(self.screen, offset)

        # Particles & floating text
        self.particles.draw(self.screen, self.fonts["small"], offset)

        # HUD
        self.hud.draw(
            self.screen,
            score=self.score,
            high_score=self.high_score,
            lives=self.lives,
            level=self.spawner.level,
            combo=self.combo,
            cup_x=self.cup.x,
            level_banner=self.level_banner,
        )

    def _draw_title(self) -> None:
        f_title = self.fonts["title"]
        f_main  = self.fonts["main"]
        f_small = self.fonts["small"]

        # Semi-transparent panel
        panel = pygame.Surface((500, 300), pygame.SRCALPHA)
        panel.fill((0, 0, 40, 160))
        self.screen.blit(panel, (WIN_W // 2 - 250, WIN_H // 2 - 160))

        draw_text_shadow(self.screen, "Ball-in-Cup Catch",
                         f_title, C_YELLOW, WIN_W // 2, WIN_H // 2 - 120,
                         center=True)
        draw_text_shadow(self.screen, "Press SPACE to start",
                         f_main, C_WHITE, WIN_W // 2, WIN_H // 2 - 20,
                         center=True)
        draw_text_shadow(self.screen, "← → / A D  or  Mouse  :  move cup",
                         f_small, (180, 200, 230),
                         WIN_W // 2, WIN_H // 2 + 26, center=True)
        draw_text_shadow(self.screen, "P = Pause     Esc = Quit",
                         f_small, (180, 200, 230),
                         WIN_W // 2, WIN_H // 2 + 54, center=True)
        draw_text_shadow(self.screen,
                         "Catch balls  ·  Dodge bombs  ·  Grab hearts",
                         f_small, (160, 230, 160),
                         WIN_W // 2, WIN_H // 2 + 90, center=True)
        if self.high_score:
            draw_text_shadow(self.screen, f"Best: {self.high_score}",
                             f_main, C_GOLD,
                             WIN_W // 2, WIN_H // 2 + 120, center=True)

    def _draw_pause(self) -> None:
        overlay = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 110))
        self.screen.blit(overlay, (0, 0))
        draw_text_shadow(self.screen, "PAUSED",
                         self.fonts["big"], C_WHITE,
                         WIN_W // 2, WIN_H // 2 - 30, center=True)
        draw_text_shadow(self.screen, "Press P or SPACE to resume",
                         self.fonts["main"], (180, 200, 230),
                         WIN_W // 2, WIN_H // 2 + 24, center=True)

    def _draw_game_over(self) -> None:
        overlay = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        self.screen.blit(overlay, (0, 0))
        f_big   = self.fonts["big"]
        f_main  = self.fonts["main"]
        f_small = self.fonts["small"]

        draw_text_shadow(self.screen, "GAME OVER",
                         f_big, C_RED, WIN_W // 2, WIN_H // 2 - 90,
                         center=True)
        draw_text_shadow(self.screen, f"Score: {self.score}",
                         f_big, C_WHITE, WIN_W // 2, WIN_H // 2 - 28,
                         center=True)
        draw_text_shadow(self.screen, f"Best:  {self.high_score}",
                         f_main, C_GOLD, WIN_W // 2, WIN_H // 2 + 32,
                         center=True)
        draw_text_shadow(self.screen, "Press SPACE to play again",
                         f_main, (180, 200, 230),
                         WIN_W // 2, WIN_H // 2 + 76, center=True)
        draw_text_shadow(self.screen, "Esc to quit",
                         f_small, (140, 160, 190),
                         WIN_W // 2, WIN_H // 2 + 108, center=True)

    # -- Cleanup -------------------------------------------------------------
    def _quit(self) -> None:
        pygame.quit()
        sys.exit()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Ball-in-Cup Catch")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed for reproducible spawning")
    args = parser.parse_args()

    Game(seed=args.seed).run()

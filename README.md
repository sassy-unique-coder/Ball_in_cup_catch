# Ball-in-Cup Catch 🎯

A polished single-file arcade game built with **Python 3** and **Pygame**.
Catch coloured balls falling from the sky, dodge bombs, collect hearts, and
chase your personal high score — all drawn with pure Pygame primitives.

---

## Quick Start

### 1. Install dependencies

```bash
pip install pygame
```

Python ≥ 3.8 is required.

### 2. Run the game

```bash
python main.py
```

### Optional: reproducible spawning (useful for testing)

```bash
python main.py --seed 42
```

The `--seed` flag fixes the random number generator so every run produces
identical ball positions and timing.

---

## Controls

| Key / Input | Action |
|---|---|
| `← →` or `A` / `D` | Move the cup left / right |
| Mouse movement | Cup tracks cursor (auto-enabled on first move) |
| `SPACE` | Start / restart the game |
| `P` | Pause / resume |
| `Esc` | Quit |

---

## Gameplay

| Ball | Points | Notes |
|---|---|---|
| 🔴 Normal | 10 | Standard falling ball |
| 🟡 Golden | 50 | Faster, rarer — worth chasing |
| 💣 Bomb | −1 life | Catch it and you lose a life; dodge it safely |
| ❤ Heart | +1 life | Restores one life (max 5) |

**Combo multiplier** — consecutive catches without a miss build a streak:

| Streak | Multiplier |
|---|---|
| 5 | ×2 |
| 10 | ×3 |
| 20 | ×4 |

Missing any ball (or catching a bomb) resets the combo to zero.

---

## Files

```
Ball_in_cup_Catch/
├── main.py          # Complete game — run this
├── README.md        # This file
└── highscore.json   # Auto-created on first run; stores session best score
```

---

## Architecture Overview

```
Game (state machine)
 ├── GameState: TITLE | PLAYING | PAUSED | GAME_OVER
 ├── Cup            – trapezoid shape, smooth accel/friction/tilt/squash
 ├── Ball           – BallType enum (NORMAL / GOLDEN / BOMB / HEART)
 │    └── trail     – fading position snapshots for motion trail
 ├── Spawner        – timed spawning, difficulty scaling, level-up events
 ├── ParticleSystem – burst particles + floating score text
 ├── Cloud          – slow-drifting background clouds
 └── HUD            – score, hearts, combo label, level banner
```

Physics run on **delta time** (capped at 50 ms) so the game behaves correctly
regardless of frame rate. Cup friction uses exponential decay
(`vel *= exp(−friction × dt)`) for frame-rate-independent drag.

---

## Tuning Difficulty

All difficulty constants live at the top of `main.py` under the
`# Difficulty` section:

| Constant | Default | Effect |
|---|---|---|
| `SPAWN_INTERVAL_START` | 1.2 s | How often balls spawn initially |
| `SPAWN_INTERVAL_MIN` | 0.38 s | Maximum spawn rate reached over time |
| `SPAWN_SPEED_BASE` | 160 px/s | Starting fall speed |
| `SPAWN_SPEED_MAX` | 420 px/s | Maximum fall speed ever reached |
| `DIFFICULTY_RAMP` | 0.012 | Speed added per catch (× 10 internally) |
| `LEVEL_THRESHOLDS` | `[10,20,40,65,100,150]` | Catch milestones for "LEVEL UP" |
| `GRAVITY` | 380 px/s² | Gravitational acceleration on every ball |

**Easier:** raise `SPAWN_INTERVAL_START`, lower `SPAWN_SPEED_BASE` / `GRAVITY`.  
**Harder:** lower `SPAWN_INTERVAL_MIN`, raise `DIFFICULTY_RAMP`.

---

## Extending the Game

### Sound effects
Pygame's `pygame.mixer` module is already available.  Load a short `.wav` or
`.ogg` file and call `sound.play()` inside `_on_catch` / `_on_miss`.  Add an
`M` key toggle bound to `pygame.mixer.pause()` / `pygame.mixer.unpause()`.

### Power-ups
Add new `BallType` members (e.g. `SLOWMO`, `WIDE_CUP`) and handle them in
`Spawner._spawn()` and `Game._on_catch()`.  A `slow_mo_timer` on `Game` can
temporarily multiply all `ball.vy` by 0.4.

### Moving obstacles
Introduce an `Obstacle` class (horizontal bar) that drifts left and right.
Add it to the update loop and check for collisions with balls (deflect them)
or the cup (stun the player briefly).

### Two-player mode
Split the window vertically into two 400 × 600 panes.  Each pane has its own
`Cup` instance driven by different key bindings (`A/D` vs `←/→`) and its own
`Spawner`.  A shared `Spawner` can drop balls toward both sides to create
competition.

### Online leaderboard
Replace the local `highscore.json` read/write with a `requests.post` to a
simple REST API (Flask / FastAPI).  Run the request in a background thread so
it does not block the game loop.

### Animated sprites / spritesheets
Swap `Ball.draw()` for a `pygame.sprite.Sprite` subclass that cycles through
a spritesheet.  The rest of the collision and scoring logic is unchanged.

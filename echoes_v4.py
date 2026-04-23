"""
╔══════════════════════════════════════════════════════════════════╗
║         ECHOES OF THE DAMNED  — v4.0  REMASTER                  ║
║         pip install pygame  then  python echoes_v4.py            ║
╚══════════════════════════════════════════════════════════════════╝

CONTROLS
  W / S / A / D   Move
  Mouse            Look (captured)
  F                Toggle torch
  E                Interact / pick up
  M                Toggle minimap
  TAB              Guide
  ESC              Release mouse / quit
"""

import pygame, math, random, time, sys, array as arr, os

# ── window & render ──────────────────────────────────────────────
W, H        = 1280, 720
HALF_H      = H // 2
NUM_RAYS    = W
FOV         = math.radians(66)
PROJ_DIST   = (W / 2) / math.tan(FOV / 2)
MAX_DEPTH   = 30
FPS         = 60

# ── player ───────────────────────────────────────────────────────
MOVE_SPEED   = 3.5
STRAFE_SPEED = 3.0
ROT_SPEED    = 0.0020
WALL_MARGIN  = 0.28
BOB_SPEED    = 6.0
BOB_AMOUNT   = 4.0

# ── torch ────────────────────────────────────────────────────────
TORCH_VIEW_ON   = 16.0
TORCH_VIEW_OFF  =  1.2
TORCH_BATTERY   = 100.0
TORCH_DRAIN     = 0.010

# ── colors ───────────────────────────────────────────────────────
BLACK   = (0,   0,   0)
CEIL_C  = (6,   4,   8)
FLOOR_C = (12,  8,   10)

# ── map ──────────────────────────────────────────────────────────
MAP = [
    "##############################",
    "#............................#",
    "#....#####.....#####.........#",
    "#....#.............#.........#",
    "#....#...#######...#.........#",
    "#....#...#.....#...#.........#",
    "#....#...#..9..#...#.........#",
    "#........#.....#.............#",
    "#........#######.............#",
    "#............................#",
    "#....##########..............#",
    "#....#.................#.....#",
    "#....#....####.........#.....#",
    "#....#....#..#.........#.....#",
    "#....#....#..#.........######",
    "#....#....#..#...............#",
    "#.........#..#...............#",
    "#.........####...............#",
    "#............................#",
    "#########....................#",
    "#............................#",
    "#....####...####.............#",
    "#....#..#...#..#.............#",
    "#....#..#...#..#.............#",
    "#....####...####.............#",
    "#............................#",
    "##############################",
]
MAP_W = max(len(r) for r in MAP)
MAP_H = len(MAP)
MAP   = [r.ljust(MAP_W, '#') for r in MAP]

def cell_at(x, y):
    mx, my = int(x), int(y)
    if 0 <= mx < MAP_W and 0 <= my < MAP_H:
        return MAP[my][mx]
    return '#'

def is_wall(x, y):
    return cell_at(x, y) not in ('.', ' ')

# ── items ─────────────────────────────────────────────────────────
ITEM_DEFS = [
    (3.5,  2.5,  "CANDLE",     "A wax candle, still warm. Someone was here recently.",    (220,160,40)),
    (9.5,  5.5,  "NOTE",       "A torn note: 'Stay in the light. Do not let it die.'",    (200,180,130)),
    (20.5, 10.5, "IRON KEY",   "An iron key. It vibrates in your grip.",                  (180,180,90)),
    (5.5,  20.5, "SKULL",      "A skull. The teeth are clenched around something soft.",  (200,185,165)),
    (25.5, 22.5, "PHOTOGRAPH", "Your face stares back. You don't remember this.",         (160,130,110)),
]

ENEMY_SPAWNS = [
    (12.5, 4.5, 0),
    (22.5, 8.5, 1),
    (8.5,  15.5, 0),
    (26.5, 18.5, 2),
    (15.5, 22.5, 1),
]

EXIT_WORLD = (5.5, 6.5)

# ── textures ─────────────────────────────────────────────────────
TEX_SZ = 128

def make_texture(br, bg, bb, seed=0, grain=24, crack=0.02, blood=False):
    rng  = random.Random(seed)
    surf = pygame.Surface((TEX_SZ, TEX_SZ))
    for y in range(TEX_SZ):
        for x in range(TEX_SZ):
            n   = rng.randint(-grain, grain)
            crk = -50 if rng.random() < crack else 0
            mrt = -18 if (y % 16) < 2 else 0
            row = y // 16
            col_off = 0 if row % 2 == 0 else 12
            vrt = -14 if ((x + col_off) % 24) < 2 else 0
            # blood drips on wall
            bld = 0
            if blood and rng.random() < 0.003:
                bld = rng.randint(20,60)
            r = max(0, min(255, br + n + crk + mrt + vrt + bld))
            g = max(0, min(255, bg + n//2 + crk + mrt + vrt - bld//2))
            b = max(0, min(255, bb + n//2 + crk + mrt + vrt - bld//2))
            surf.set_at((x, y), (r, g, b))
    return surf

# ── audio ─────────────────────────────────────────────────────────
def _pcm(samples):
    raw = arr.array('h', samples)
    snd = pygame.mixer.Sound(buffer=bytes(raw))
    return snd

def _env(t, dur, attack=0.01, release=0.3):
    if t < attack:          return t / attack
    elif t > dur - release: return max(0.0, (dur - t) / release)
    return 1.0

def make_jumpscare_snd():
    sr, dur = 22050, 1.1
    buf = []
    for i in range(int(sr*dur)):
        t = i/sr
        e = _env(t, dur, 0.003, 0.5)
        f = 1100 - t*800
        v = math.sin(2*math.pi*f*t)*e + 0.6*random.uniform(-1,1)*e
        buf.append(int(max(-32000, min(32000, v*32000*0.8))))
    return _pcm(buf)

def make_footstep_snd(pitch=1.0):
    sr, dur = 22050, 0.12
    buf = []
    for i in range(int(sr*dur)):
        t = i/sr
        v = random.uniform(-1,1)*math.exp(-t*30*pitch)
        buf.append(int(max(-32000, min(32000, v*32000*0.25))))
    return _pcm(buf)

def make_heartbeat_snd():
    sr, dur = 22050, 0.5
    buf = []
    for i in range(int(sr*dur)):
        t = i/sr
        def b(offset, s):
            d = t-offset
            return math.sin(2*math.pi*50*d)*math.exp(-d*18)*s if d>=0 else 0
        v = b(0.0,1.0)+b(0.20,0.7)
        buf.append(int(max(-32000, min(32000, v*32000*0.6))))
    return _pcm(buf)

def make_pickup_snd():
    sr, dur = 22050, 0.3
    buf = []
    for i in range(int(sr*dur)):
        t = i/sr
        e = _env(t, dur, 0.01, 0.2)
        v = math.sin(2*math.pi*(550+t*400)*t)*e*0.45
        buf.append(int(max(-32000, min(32000, v*32000))))
    return _pcm(buf)

def make_door_snd():
    sr, dur = 22050, 0.6
    buf = []
    for i in range(int(sr*dur)):
        t = i/sr
        v = (math.sin(2*math.pi*80*t)*0.4 + random.uniform(-0.3,0.3))*math.exp(-t*4)
        buf.append(int(max(-32000, min(32000, v*32000*0.5))))
    return _pcm(buf)

def make_growl_snd():
    sr, dur = 22050, 0.8
    buf = []
    for i in range(int(sr*dur)):
        t = i/sr
        e = _env(t, dur, 0.05, 0.35)
        f = 90 + 20*math.sin(t*8)
        v = (math.sin(2*math.pi*f*t)*0.5 + 0.5*random.uniform(-1,1))*e
        buf.append(int(max(-32000, min(32000, v*32000*0.55))))
    return _pcm(buf)

# ── enemy ─────────────────────────────────────────────────────────
class Enemy:
    PATROL_SPD = 0.9
    CHASE_SPD  = 2.2
    DETECT_R   = 8.0
    ATTACK_R   = 0.70

    COLORS = [
        (220, 20,  20),   # red demon
        (140, 20, 180),   # purple wraith
        (20,  180, 160),  # teal specter
    ]

    def __init__(self, x, y, etype=0):
        self.x = float(x)
        self.y = float(y)
        self.etype       = etype
        self.color       = self.COLORS[etype % len(self.COLORS)]
        self.active      = True
        self.alerted     = False
        self.alert_cd    = 0
        self.wander_ang  = random.uniform(0, math.pi*2)
        self.wander_t    = 0.0
        self.growl_cd    = random.randint(200, 600)
        self.phase       = random.uniform(0, math.pi*2)

    def update(self, px, py, dt):
        if not self.active:
            return False
        self.phase += dt * 2.5
        d = math.hypot(px-self.x, py-self.y)
        if d < self.DETECT_R:
            self.alerted  = True
            self.alert_cd = int(FPS*10)
        if self.alert_cd > 0:
            self.alert_cd -= 1
            if self.alert_cd == 0:
                self.alerted = False

        spd_mult = 1.0 + 0.3*math.sin(self.phase)

        if self.alerted and d > self.ATTACK_R:
            ang = math.atan2(py-self.y, px-self.x)
            spd = self.CHASE_SPD * dt * spd_mult
            nx  = self.x + math.cos(ang)*spd
            ny  = self.y + math.sin(ang)*spd
            if not is_wall(nx + math.copysign(0.22, math.cos(ang)), self.y): self.x = nx
            if not is_wall(self.x, ny + math.copysign(0.22, math.sin(ang))): self.y = ny
        else:
            self.wander_t -= dt
            if self.wander_t <= 0:
                self.wander_ang = random.uniform(0, math.pi*2)
                self.wander_t   = random.uniform(1.0, 3.5)
            spd = self.PATROL_SPD * dt * 0.5
            nx  = self.x + math.cos(self.wander_ang)*spd
            ny  = self.y + math.sin(self.wander_ang)*spd
            if not is_wall(nx, self.y): self.x = nx
            else: self.wander_ang += math.pi + random.uniform(-0.6,0.6)
            if not is_wall(self.x, ny): self.y = ny

        self.growl_cd -= 1
        return d < self.ATTACK_R

# ── particle ───────────────────────────────────────────────────────
class Particle:
    def __init__(self, x, y, vx, vy, life, color, size=2):
        self.x = x; self.y = y
        self.vx = vx; self.vy = vy
        self.life = life; self.max_life = life
        self.color = color; self.size = size

    def update(self, dt):
        self.x  += self.vx * dt
        self.y  += self.vy * dt
        self.vy += 80 * dt  # gravity
        self.life -= dt
        return self.life > 0

    def draw(self, surf):
        a = self.life / self.max_life
        c = tuple(int(v*a) for v in self.color)
        s = max(1, int(self.size * a))
        pygame.draw.circle(surf, c, (int(self.x), int(self.y)), s)

# ════════════════════════════════════════════════════════════════
#   GAME
# ════════════════════════════════════════════════════════════════
class Game:
    def __init__(self):
        pygame.init()
        pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
        self.screen = pygame.display.set_mode((W, H), pygame.DOUBLEBUF | pygame.HWSURFACE)
        pygame.display.set_caption("ECHOES OF THE DAMNED  v4.0")
        pygame.mouse.set_visible(False)
        pygame.event.set_grab(True)
        self.clock      = pygame.time.Clock()
        self.mouse_grab = True

        # player state
        self.px    = 1.8
        self.py    = 1.8
        self.pa    = 0.4
        self.bob_t = 0.0
        self.bob_y = 0.0
        self.moving = False

        # torch
        self.torch_on  = True
        self.torch_bat = TORCH_BATTERY
        self.flicker   = 1.0

        # sanity
        self.sanity    = 100.0
        self.insanity_effects = False

        # game state
        self.world_items = list(ITEM_DEFS)
        self.found       = []
        self.enemies     = [Enemy(x,y,t) for x,y,t in ENEMY_SPAWNS]
        self.particles   = []
        self.won   = False
        self.dead  = False
        self.show_guide   = False
        self.show_minimap = True
        self.frame   = 0
        self.move_acc = 0.0
        self.start_time = time.time()

        # effects
        self.shake_x = 0; self.shake_y = 0; self.shake_t = 0
        self.blood_drips  = []   # list of (x, y, speed, alpha)
        self.static_t     = 0
        self.js_active    = False
        self.js_timer     = 0
        self.js_face      = ""
        self.narration    = ""
        self.narr_timer   = 0
        self.heartbeat_t  = 0
        self.vhs_offset   = 0
        self.aberr_t      = 0
        self.breathing_t  = 0
        self.last_footstep_alt = False

        # surfaces
        self.render_surf  = pygame.Surface((W, H))
        self.effect_surf  = pygame.Surface((W, H), pygame.SRCALPHA)
        self.hud_surf     = pygame.Surface((W, H), pygame.SRCALPHA)
        self.z_buf        = [MAX_DEPTH] * W

        # fonts
        for fn in ["couriernew", "lucidaconsole", "consolas", "monospace"]:
            try:
                self.f_big   = pygame.font.SysFont(fn, 42, bold=True)
                self.f_title = pygame.font.SysFont(fn, 64, bold=True)
                self.f_med   = pygame.font.SysFont(fn, 20)
                self.f_sm    = pygame.font.SysFont(fn, 14)
                self.f_tiny  = pygame.font.SysFont(fn, 12)
                break
            except:
                pass
        else:
            self.f_title = pygame.font.Font(None, 70)
            self.f_big   = pygame.font.Font(None, 46)
            self.f_med   = pygame.font.Font(None, 24)
            self.f_sm    = pygame.font.Font(None, 18)
            self.f_tiny  = pygame.font.Font(None, 14)

        # textures
        print("Building textures…", end="", flush=True)
        self.tex = {
            '#': make_texture(44, 30, 24, seed=1, blood=True),
            'A': make_texture(32, 18, 12, seed=2),
            '9': make_texture(15, 45, 15, seed=4),
            'B': make_texture(28, 18, 22, seed=5, blood=True),
        }
        print(" done.")
        self.vignette = self._bake_vignette()
        self.grain    = self._bake_grain()

        # sounds
        self.sounds = {}
        try:
            self.sounds['jump']     = make_jumpscare_snd()
            self.sounds['step0']    = make_footstep_snd(1.0)
            self.sounds['step1']    = make_footstep_snd(0.85)
            self.sounds['heart']    = make_heartbeat_snd()
            self.sounds['pick']     = make_pickup_snd()
            self.sounds['door']     = make_door_snd()
            self.sounds['growl']    = make_growl_snd()
        except Exception as e:
            print("Audio error:", e)

        self.narratives = [
            "Something scrapes the ceiling above you.",
            "The walls are wet. They weren't before.",
            "A child laughed somewhere behind you.",
            "Do not look behind you.",
            "The torch battery is running low.",
            "It knows you're here now.",
            "The exit is close. So is something else.",
            "The air is thick with old rot.",
            "A shadow passed the left corridor just now.",
            "Your hands will not stop shaking.",
            "You can hear breathing that isn't yours.",
            "Something moved in the darkness ahead.",
            "The temperature drops suddenly.",
            "You hear a voice whispering your name.",
        ]
        self._narrate("You enter The Hollow.  The door seals behind you.")

    # ── bake effects ──────────────────────────────────────────────
    def _bake_vignette(self):
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = W//2, H//2
        for y in range(0, H, 2):
            for x in range(0, W, 2):
                dx = (x-cx)/cx; dy = (y-cy)/cy
                d  = math.sqrt(dx*dx + dy*dy)
                a  = int(max(0, min(200, (d-0.4)*260)))
                if a:
                    s.set_at((x,   y),   (0,0,0,a))
                    s.set_at((x+1, y),   (0,0,0,a))
                    s.set_at((x,   y+1), (0,0,0,a))
                    s.set_at((x+1, y+1), (0,0,0,a))
        return s

    def _bake_grain(self):
        s = pygame.Surface((W//4, H//4), pygame.SRCALPHA)
        for y in range(H//4):
            for x in range(W//4):
                v = random.randint(0, 30)
                s.set_at((x, y), (v, v, v, random.randint(0, 18)))
        return pygame.transform.scale(s, (W, H))

    def _play(self, name, volume=1.0):
        snd = self.sounds.get(name)
        if snd:
            try:
                snd.set_volume(volume)
                snd.play()
            except: pass

    def _narrate(self, txt):
        self.narration  = txt
        self.narr_timer = FPS * 5

    def _jumpscare(self, intensity=1.0):
        if self.js_active: return
        self.js_active = True
        self.js_timer  = int(FPS * 0.65)
        self.js_face   = random.choice([
            "☠  ☠", "◉_◉", "▓▓▓", "X_X", "҉  ҉",
            "⸸  ⸸", "☾_☾", "⊗_⊗", "⚀_⚀"
        ])
        self.shake_t      = int(45 * intensity)
        self.blood_drips  = [(random.randint(0, W), 0,
                               random.uniform(1.5, 4.0),
                               220) for _ in range(35)]
        self.sanity       = max(0, self.sanity - 18*intensity)
        self.aberr_t      = 45
        self._play('jump', 0.9)
        # spawn blood particles on screen
        for _ in range(20):
            self.particles.append(Particle(
                random.randint(0,W), random.randint(0,H//2),
                random.uniform(-60,60), random.uniform(20,120),
                random.uniform(0.5,1.5),
                (180,0,0), random.randint(2,5)
            ))

    def _get_tex(self, ch):
        return self.tex.get(ch, self.tex['#'])

    # ════════════════════════════════════════════════════════════
    #   RAYCASTER
    # ════════════════════════════════════════════════════════════
    def _cast(self):
        w_vis = TORCH_VIEW_ON if (self.torch_on and self.torch_bat > 0) else TORCH_VIEW_OFF
        flk   = self.flicker if self.torch_on else 0.12

        # breathing effect when low sanity
        breath_offset = 0.0
        if self.sanity < 40:
            self.breathing_t += 0.04
            breath_offset = math.sin(self.breathing_t) * (0.008 * (1 - self.sanity/40))

        half  = FOV / 2
        cols  = []

        for col in range(NUM_RAYS):
            ray_a = self.pa + breath_offset - half + (col / NUM_RAYS) * FOV
            cos_a = math.cos(ray_a)
            sin_a = math.sin(ray_a)

            mx, my = int(self.px), int(self.py)
            ddx    = abs(1/cos_a) if cos_a != 0 else 1e18
            ddy    = abs(1/sin_a) if sin_a != 0 else 1e18
            step_x = 1 if cos_a > 0 else -1
            step_y = 1 if sin_a > 0 else -1
            side_x = (mx+1-self.px)*ddx if cos_a > 0 else (self.px-mx)*ddx
            side_y = (my+1-self.py)*ddy if sin_a > 0 else (self.py-my)*ddy
            side   = 0
            wall_ch= '#'

            for _ in range(MAX_DEPTH*3):
                if side_x < side_y:
                    side_x += ddx; mx += step_x; side = 0
                else:
                    side_y += ddy; my += step_y; side = 1
                if not (0 <= mx < MAP_W and 0 <= my < MAP_H): break
                c = MAP[my][mx]
                if c not in ('.', ' '):
                    wall_ch = c; break

            if side == 0:
                perp   = (mx - self.px + (1-step_x)/2) / cos_a if cos_a != 0 else 1e9
                wall_x = self.py + perp * sin_a
            else:
                perp   = (my - self.py + (1-step_y)/2) / sin_a if sin_a != 0 else 1e9
                wall_x = self.px + perp * cos_a

            perp   = max(0.05, perp)
            wall_h = int(PROJ_DIST / perp)
            tx     = int((wall_x % 1) * TEX_SZ) % TEX_SZ

            bright = max(0.0, 1.0 - perp / w_vis) * flk
            if side == 1: bright *= 0.60
            # distance fog
            bright *= max(0.0, 1.0 - (perp / MAX_DEPTH)**0.6)

            self.z_buf[col] = perp
            cols.append((col, wall_h, bright, wall_ch, tx))

        return cols

    def _draw_3d(self, cols):
        s = self.render_surf
        # gradient ceiling and floor
        for y in range(HALF_H):
            t = y / HALF_H
            r = int(CEIL_C[0] * (1-t) + 3*t)
            g = int(CEIL_C[1] * (1-t) + 2*t)
            b = int(CEIL_C[2] * (1-t) + 4*t)
            pygame.draw.line(s, (r,g,b), (0,y), (W,y))
        for y in range(HALF_H, H):
            t = (y-HALF_H) / HALF_H
            r = int(FLOOR_C[0] + 8*t)
            g = int(FLOOR_C[1] + 5*t)
            b = int(FLOOR_C[2] + 6*t)
            pygame.draw.line(s, (r,g,b), (0,y), (W,y))

        bob_offset = int(self.bob_y)

        for (col, wh, bright, wch, tx) in cols:
            if wh <= 0: continue
            tex = self._get_tex(wch)
            top      = HALF_H - wh//2 + bob_offset
            draw_top = max(0, top)
            draw_bot = min(H, top + wh)
            if draw_top >= draw_bot: continue

            col_strip = tex.subsurface(pygame.Rect(tx % TEX_SZ, 0, 1, TEX_SZ))
            col_strip = pygame.transform.scale(col_strip, (1, max(1, wh)))

            clip_top = draw_top - top
            vis_h    = draw_bot - draw_top
            if vis_h <= 0: continue

            vis = col_strip.subsurface(pygame.Rect(0, clip_top, 1, vis_h)).copy()
            bv  = int(bright * 255)
            dark = pygame.Surface((1, vis_h))
            dark.fill((bv, bv, bv))
            vis.blit(dark, (0,0), special_flags=pygame.BLEND_MULT)
            s.blit(vis, (col, draw_top))

    def _draw_sprites(self):
        s     = self.render_surf
        w_vis = TORCH_VIEW_ON if (self.torch_on and self.torch_bat > 0) else TORCH_VIEW_OFF
        flk   = self.flicker if self.torch_on else 0.12
        bob   = int(self.bob_y)

        sprites = []
        for item in self.world_items:
            ix,iy,itype,_,icolor = item
            d = math.hypot(self.px-ix, self.py-iy)
            sprites.append((d, ix, iy, itype, False, icolor))
        for e in self.enemies:
            if e.active:
                d = math.hypot(self.px-e.x, self.py-e.y)
                sprites.append((d, e.x, e.y, "ENTITY", True, e.color))
        sprites.sort(reverse=True)

        prompt_shown = False
        for (d, sx, sy, stype, is_enemy, scolor) in sprites:
            if d < 0.3: continue
            dx = sx - self.px
            dy = sy - self.py

            cos_pa = math.cos(self.pa); sin_pa = math.sin(self.pa)
            # correct camera transform
            inv_det = 1.0 / (cos_pa * (-sin_pa) - sin_pa * cos_pa + 1e-9)
            tx_cam  = inv_det * (-sin_pa * dx + cos_pa * dy)
            tz_cam  = inv_det * ( cos_pa * dx + sin_pa * dy)

            if tz_cam <= 0.15: continue

            sp_x = int((W/2) * (1 + tx_cam/tz_cam))
            sp_h = abs(int(PROJ_DIST / tz_cam))
            sp_w = sp_h

            bright = max(0.0, 1.0 - d/w_vis) * flk
            if is_enemy:
                bright = max(bright, 0.12)  # enemies always somewhat visible
            if bright < 0.015: continue

            c_start = sp_x - sp_w//2
            c_end   = sp_x + sp_w//2

            bc = tuple(int(c*bright) for c in scolor)

            if is_enemy:
                # draw enemy as eerie shape
                for sc in range(max(0,c_start), min(W,c_end)):
                    if sc >= W or self.z_buf[sc] < tz_cam: continue
                    prog = (sc - c_start) / max(1, sp_w)
                    wave = int(math.sin(prog*math.pi*3 + self.frame*0.1)*sp_h*0.08)
                    top_s = HALF_H - sp_h//2 + wave + bob
                    bot_s = HALF_H + sp_h//2 + wave + bob
                    pygame.draw.line(s, bc, (sc,max(0,top_s)), (sc,min(H,bot_s)))
                # glowing eyes
                if d < 10 and bright > 0.05:
                    eye_y = HALF_H - sp_h//4 + bob
                    eye_r = max(1, sp_h//12)
                    ex1 = sp_x - sp_w//6
                    ex2 = sp_x + sp_w//6
                    glow = tuple(min(255,c+80) for c in bc)
                    for ex in [ex1, ex2]:
                        if 0 <= ex < W:
                            pygame.draw.circle(s, glow, (ex, eye_y), eye_r)
            else:
                for sc in range(max(0,c_start), min(W,c_end)):
                    if sc >= W or self.z_buf[sc] < tz_cam: continue
                    top_s = HALF_H - sp_h//2 + bob
                    bot_s = HALF_H + sp_h//2 + bob
                    # pulsing glow
                    pulse = 0.8 + 0.2*math.sin(self.frame*0.08 + sc*0.1)
                    pc = tuple(int(c*pulse) for c in bc)
                    pygame.draw.line(s, pc, (sc,max(0,top_s)), (sc,min(H,bot_s)))

            if d < 3.5 and bright > 0.08:
                lbl = self.f_tiny.render(stype, True, bc)
                s.blit(lbl, (sp_x - lbl.get_width()//2, max(0, HALF_H-sp_h//2-18+bob)))

            if not is_enemy and d < 1.5 and bright > 0.1 and not prompt_shown:
                pr = self.f_sm.render(" [ E ] PICK UP ", True, (230,210,130))
                bg = pygame.Surface((pr.get_width()+6, pr.get_height()+4), pygame.SRCALPHA)
                bg.fill((0,0,0,180))
                s.blit(bg, (W//2-pr.get_width()//2-3, H//2+32+bob))
                s.blit(pr, (W//2-pr.get_width()//2,   H//2+34+bob))
                prompt_shown = True

    def _draw_darkness(self):
        if self.torch_on and self.torch_bat > 0:
            cx, cy = W//2, H//2+70
            bat_factor = (self.torch_bat/100)**0.3
            radius = int(min(W,H)*0.72 * self.flicker * bat_factor)
            radius = max(80, radius)

            dark = pygame.Surface((W, H), pygame.SRCALPHA)
            dark.fill((0,0,0,200))
            # soft gradient hole
            for r in range(radius, max(0, radius-80), -4):
                alpha = int(200 * (1 - (r/radius)**1.5))
                pygame.draw.circle(dark, (0,0,0,alpha), (cx,cy), r)
            pygame.draw.circle(dark, (0,0,0,0), (cx,cy), max(0, radius-80))
            self.render_surf.blit(dark, (0,0))

            # warm torch halo
            warm = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.circle(warm, (60,28,0,22), (cx,cy), radius)
            self.render_surf.blit(warm, (0,0))
        else:
            dark = pygame.Surface((W, H), pygame.SRCALPHA)
            dark.fill((0,0,0,248))
            cx, cy = W//2, H//2+70
            for r in range(90, 0, -5):
                a = int(248 * (r/90))
                pygame.draw.circle(dark, (0,0,0,a), (cx,cy), r)
            self.render_surf.blit(dark, (0,0))

    def _draw_particles(self):
        self.particles = [p for p in self.particles if p.update(1/FPS)]
        for p in self.particles:
            p.draw(self.screen)

    def _draw_blood_drips(self):
        alive = []
        for (x, y, spd, alpha) in self.blood_drips:
            if alpha <= 0: continue
            ny = y + spd
            na = max(0, alpha - 1.5)
            length = random.randint(15, 55)
            r = int(130*(na/220))
            pygame.draw.line(self.screen, (r,0,0), (int(x),int(ny)), (int(x),int(ny+length)), 2)
            alive.append((x, ny, spd, na))
        self.blood_drips = alive

    def _draw_static(self):
        if self.static_t <= 0: return
        ns = pygame.Surface((W//6, H//6), pygame.SRCALPHA)
        for y in range(H//6):
            for x in range(W//6):
                v = random.randint(0,70)
                ns.set_at((x,y),(v,v,v,min(80,self.static_t*4)))
        ns = pygame.transform.scale(ns,(W,H))
        self.screen.blit(ns,(0,0))
        self.static_t = max(0, self.static_t-5)

    def _draw_chromatic_aberration(self):
        if self.aberr_t <= 0: return
        strength = min(8, int(self.aberr_t * 0.25))
        frame_copy = self.screen.copy()
        r_surf = pygame.Surface((W,H), pygame.SRCALPHA)
        r_surf.blit(frame_copy, (strength, 0))
        r_surf.fill((255,0,0,60), special_flags=pygame.BLEND_RGBA_MULT)
        b_surf = pygame.Surface((W,H), pygame.SRCALPHA)
        b_surf.blit(frame_copy, (-strength, 0))
        b_surf.fill((0,0,255,60), special_flags=pygame.BLEND_RGBA_MULT)
        self.screen.blit(r_surf, (0,0), special_flags=pygame.BLEND_ADD)
        self.screen.blit(b_surf, (0,0), special_flags=pygame.BLEND_ADD)
        self.aberr_t = max(0, self.aberr_t - 1)

    def _draw_vhs(self):
        # scanlines
        scan = pygame.Surface((W, H), pygame.SRCALPHA)
        for y in range(0, H, 3):
            pygame.draw.line(scan, (0,0,0,22), (0,y), (W,y))
        # occasional horizontal glitch line
        if random.random() < 0.02:
            gy = random.randint(0, H)
            gh = random.randint(1,4)
            offset = random.randint(-15,15)
            strip = self.screen.subsurface(pygame.Rect(0,gy,W,min(gh,H-gy))).copy()
            self.screen.blit(strip, (offset, gy))
        self.screen.blit(scan,(0,0))

    def _draw_minimap(self):
        if not self.show_minimap: return
        MM_SCALE = 6
        MM_W = MAP_W * MM_SCALE
        MM_H = MAP_H * MM_SCALE
        mm = pygame.Surface((MM_W, MM_H), pygame.SRCALPHA)
        mm.fill((0,0,0,140))

        for my in range(MAP_H):
            for mx in range(MAP_W):
                c = MAP[my][mx]
                if c == '#':
                    pygame.draw.rect(mm,(55,35,28,200),(mx*MM_SCALE,my*MM_SCALE,MM_SCALE,MM_SCALE))
                elif c == '9':
                    pygame.draw.rect(mm,(30,120,30,200),(mx*MM_SCALE,my*MM_SCALE,MM_SCALE,MM_SCALE))

        # items
        for item in self.world_items:
            ix,iy,_,_,ic = item
            pygame.draw.circle(mm,(*ic[:3],200),(int(ix*MM_SCALE),int(iy*MM_SCALE)),3)

        # enemies
        for e in self.enemies:
            if e.active:
                pulse = int(180 + 75*math.sin(self.frame*0.1))
                pygame.draw.circle(mm,(*e.color,pulse),
                    (int(e.x*MM_SCALE),int(e.y*MM_SCALE)),4)

        # player dot + direction
        ppx = int(self.px*MM_SCALE); ppy = int(self.py*MM_SCALE)
        pygame.draw.circle(mm,(220,220,200,255),(ppx,ppy),4)
        dpx = ppx + int(math.cos(self.pa)*MM_SCALE*1.5)
        dpy = ppy + int(math.sin(self.pa)*MM_SCALE*1.5)
        pygame.draw.line(mm,(220,220,200,255),(ppx,ppy),(dpx,dpy),2)

        # blit minimap top-right
        border = pygame.Surface((MM_W+4, MM_H+4), pygame.SRCALPHA)
        border.fill((80,40,20,180))
        mm_x = W - MM_W - 16
        mm_y = 16
        self.screen.blit(border,(mm_x-2,mm_y-2))
        self.screen.blit(mm,(mm_x,mm_y))
        lbl = self.f_tiny.render("MAP [M]", True, (80,55,35))
        self.screen.blit(lbl,(mm_x,mm_y+MM_H+3))

    def _draw_hud(self):
        h = self.hud_surf
        h.fill((0,0,0,0))

        def bar(x, y, val, ww=155, clr=(200,140,20), lbl=""):
            # background
            bg = pygame.Surface((ww+2, 12), pygame.SRCALPHA)
            bg.fill((20,8,8,200))
            h.blit(bg,(x-1,y-1))
            # fill
            fw = int(ww*max(0,val)/100)
            if fw > 0:
                fs = pygame.Surface((fw, 10), pygame.SRCALPHA)
                fs.fill((*clr,230))
                h.blit(fs,(x,y))
            # border
            pygame.draw.rect(h,(80,40,20,200),(x-1,y-1,ww+2,12),1,border_radius=2)
            if lbl:
                ls = self.f_tiny.render(lbl, True,(130,90,45))
                h.blit(ls,(x,y-15))

        bat_col = (200,140,20) if self.torch_bat>30 else (220,40,20)
        bar(16, H-56, self.torch_bat, 155, bat_col,
            f"TORCH {'ON' if self.torch_on else 'OFF'} {int(self.torch_bat)}%")

        san_col = (30,170,30) if self.sanity>50 else (200,30,30) if self.sanity>25 else (255,0,0)
        bar(W-172, H-56, self.sanity, 155, san_col,
            f"SANITY {int(self.sanity)}%")

        # item counter
        ic = self.f_sm.render(f"COLLECTED  {len(self.found)} / 5", True,(110,80,45))
        h.blit(ic,(W//2-ic.get_width()//2, H-24))

        # crosshair
        cx,cy = W//2, H//2
        col = (180,60,60,200)
        for dx,dy in [(-12,0),(12,0),(0,-12),(0,12)]:
            sx,sy = cx+dx//3,cy+dy//3
            ex,ey = cx+dx,cy+dy
            pygame.draw.line(h,col,(sx,sy),(ex,ey),1)
        pygame.draw.circle(h,col,(cx,cy),2,1)

        # control hint
        hint = self.f_tiny.render(
            "WASD·Move  Mouse·Look  F·Torch  E·Pickup  M·Map  TAB·Guide", True,(50,35,25))
        h.blit(hint,(W//2-hint.get_width()//2, H-44))

        # narration
        if self.narr_timer > 0:
            a = min(255, self.narr_timer*3)
            words = self.narration.split()
            lines = []; cur = []
            for w in words:
                if len(' '.join(cur+[w])) > 52: lines.append(' '.join(cur)); cur=[w]
                else: cur.append(w)
            if cur: lines.append(' '.join(cur))
            ny = H//2 + 115
            for ln in lines:
                ts = self.f_med.render(ln, True,(220,175,120))
                ts.set_alpha(a)
                h.blit(ts,(W//2-ts.get_width()//2, ny)); ny+=26

        self.screen.blit(h,(0,0))

    def _draw_insanity(self):
        if self.sanity > 50: return
        # red pulsing border
        intensity = (50 - self.sanity) / 50
        pulse = 0.5 + 0.5*math.sin(self.frame*0.08)
        a = int(intensity * 120 * pulse)
        border = pygame.Surface((W,H), pygame.SRCALPHA)
        for thick in range(1, int(30*intensity), 3):
            pygame.draw.rect(border,(180,0,0,max(0,a-thick*3)),(thick,thick,W-thick*2,H-thick*2),1)
        self.screen.blit(border,(0,0))

    def _draw_guide(self):
        ov = pygame.Surface((W,H), pygame.SRCALPHA)
        ov.fill((0,0,0,225))
        self.screen.blit(ov,(0,0))

        def row(txt, y, color=(190,150,100), font=None):
            f = font or self.f_med
            s = f.render(txt, True, color)
            self.screen.blit(s,(W//2-s.get_width()//2,y))

        row("ECHOES OF THE DAMNED", 40, (200,25,25), self.f_big)
        row("FIELD GUIDE  v4.0", 90, (100,60,30), self.f_sm)

        sections = [
            ("── CONTROLS ──", (150,95,50), [
                ("W/A/S/D",      "Walk & strafe"),
                ("Mouse",        "Look left/right (captured)"),
                ("F",            "Toggle torch"),
                ("E",            "Pick up item"),
                ("M",            "Toggle minimap"),
                ("TAB",          "Guide"),
                ("ESC",          "Release mouse / quit"),
            ]),
            ("── OBJECTIVE ──", (150,95,50), [
                ("",             "Collect all 5 items hidden through The Hollow."),
                ("",             "Then reach the EXIT door (green glow, top area)."),
            ]),
            ("── ITEMS ──", (150,95,50), [
                ("Candle",       "Near entrance hallway — warm amber glow"),
                ("Note",         "East corridor past the first corner"),
                ("Iron Key",     "Deep in the south rooms"),
                ("Skull",        "Basement passage — follow the drips"),
                ("Photograph",   "Far west wing — you'll know it"),
            ]),
            ("── SURVIVAL ──", (150,95,50), [
                ("Torch ON",     "Normal visibility — keep it on"),
                ("Torch OFF",    "Nearly blind, sanity drains faster"),
                ("Red shapes",   "Entities — they chase, avoid them"),
                ("Sanity<50%",   "Screen bleeds red at the edges"),
                ("Sanity<30%",   "Heartbeat. Hallucinations follow."),
                ("Sanity=0",     "You are lost. Game over."),
            ]),
        ]

        y = 120
        lx = W//2 - 370
        for (title, tcol, items) in sections:
            row(title, y, tcol); y += 26
            for (k, v) in items:
                if k:
                    ks = self.f_sm.render(f"{k:<14}", True,(210,165,80))
                    vs = self.f_sm.render(v, True,(155,125,85))
                    self.screen.blit(ks,(lx,y))
                    self.screen.blit(vs,(lx+160,y))
                else:
                    vs = self.f_sm.render(v, True,(155,125,85))
                    self.screen.blit(vs,(lx+160,y))
                y += 20
            y += 10

        row("[ TAB to close ]", y+6, (65,45,22))

    def _draw_jumpscare(self):
        if not self.js_active: return
        phase = self.js_timer / int(FPS*0.65)
        a = int(240 * phase)

        fl = pygame.Surface((W,H), pygame.SRCALPHA)
        fl.fill((180,0,0,a))
        self.screen.blit(fl,(0,0))

        if self.js_face:
            sc = 1.0 + (1.0-phase)*1.4
            fs = self.f_big.render(self.js_face, True,(255,255,255))
            fs = pygame.transform.scale(fs,(int(fs.get_width()*sc*2.8),
                                            int(fs.get_height()*sc*2.8)))
            ox = random.randint(-25,25); oy = random.randint(-15,15)
            self.screen.blit(fs,(W//2-fs.get_width()//2+ox,
                                  H//2-fs.get_height()//2+oy))

    # ════════════════════════════════════════════════════════════
    #   INPUT
    # ════════════════════════════════════════════════════════════
    def handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: return False
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    if self.mouse_grab:
                        pygame.event.set_grab(False)
                        pygame.mouse.set_visible(True)
                        self.mouse_grab = False
                    else:
                        return False
                if ev.key == pygame.K_f:
                    if self.torch_bat > 0:
                        self.torch_on = not self.torch_on
                        self._narrate("Torch " + ("on." if self.torch_on else "off. The dark closes in."))
                if ev.key == pygame.K_e:
                    self._try_interact()
                if ev.key == pygame.K_TAB:
                    self.show_guide = not self.show_guide
                if ev.key == pygame.K_m:
                    self.show_minimap = not self.show_minimap

            if ev.type == pygame.MOUSEBUTTONDOWN:
                if not self.mouse_grab:
                    pygame.event.set_grab(True)
                    pygame.mouse.set_visible(False)
                    self.mouse_grab = True
            if ev.type == pygame.MOUSEMOTION and self.mouse_grab:
                dx, _ = ev.rel
                self.pa += dx * ROT_SPEED
        return True

    def handle_movement(self, dt):
        keys   = pygame.key.get_pressed()
        moved  = False
        margin = WALL_MARGIN

        if keys[pygame.K_w] or keys[pygame.K_UP]:
            spd = MOVE_SPEED*dt
            nx  = self.px + math.cos(self.pa)*spd
            ny  = self.py + math.sin(self.pa)*spd
            if not is_wall(nx + math.copysign(margin,math.cos(self.pa)), self.py): self.px=nx
            if not is_wall(self.px, ny + math.copysign(margin,math.sin(self.pa))): self.py=ny
            moved=True
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            spd = MOVE_SPEED*dt
            nx  = self.px - math.cos(self.pa)*spd
            ny  = self.py - math.sin(self.pa)*spd
            if not is_wall(nx - math.copysign(margin,math.cos(self.pa)), self.py): self.px=nx
            if not is_wall(self.px, ny - math.copysign(margin,math.sin(self.pa))): self.py=ny
            moved=True
        sa = self.pa + math.pi/2
        if keys[pygame.K_a]:
            spd=STRAFE_SPEED*dt
            nx=self.px+math.cos(sa)*spd; ny=self.py+math.sin(sa)*spd
            if not is_wall(nx,self.py): self.px=nx
            if not is_wall(self.px,ny): self.py=ny
            moved=True
        if keys[pygame.K_d]:
            spd=STRAFE_SPEED*dt
            nx=self.px-math.cos(sa)*spd; ny=self.py-math.sin(sa)*spd
            if not is_wall(nx,self.py): self.px=nx
            if not is_wall(self.px,ny): self.py=ny
            moved=True

        self.moving = moved
        if moved:
            self.bob_t += dt * BOB_SPEED
            self.bob_y  = math.sin(self.bob_t) * BOB_AMOUNT
            self.move_acc += dt
            if self.move_acc >= 0.34:
                self.move_acc = 0
                alt = 'step1' if self.last_footstep_alt else 'step0'
                self.last_footstep_alt = not self.last_footstep_alt
                self._play(alt, 0.4)
        else:
            self.bob_y *= 0.85  # damp

    def _try_interact(self):
        for item in list(self.world_items):
            ix,iy,itype,hint,_ = item
            if math.hypot(self.px-ix, self.py-iy) < 1.5:
                self.world_items.remove(item)
                self.found.append(itype)
                self._narrate(hint)
                self.static_t  = 60
                self.aberr_t   = 30
                self._play('pick', 0.7)
                # spawn pickup particles
                for _ in range(12):
                    self.particles.append(Particle(
                        W//2+random.randint(-30,30), H//2+random.randint(-20,20),
                        random.uniform(-40,40), random.uniform(-80,-20),
                        random.uniform(0.4,1.0),
                        (220,180,60), random.randint(2,4)
                    ))
                return

        if len(self.found) >= 5:
            if cell_at(self.px,self.py)=='9' or \
               math.hypot(self.px-EXIT_WORLD[0], self.py-EXIT_WORLD[1]) < 1.6:
                self._play('door', 0.8)
                self.won = True
        else:
            if cell_at(self.px,self.py)=='9' or \
               math.hypot(self.px-EXIT_WORLD[0], self.py-EXIT_WORLD[1]) < 1.6:
                n = 5 - len(self.found)
                self._narrate(f"The door won't open. {n} item{'s' if n>1 else ''} still missing.")

    # ════════════════════════════════════════════════════════════
    #   UPDATE
    # ════════════════════════════════════════════════════════════
    def update(self, dt):
        self.frame += 1

        # torch
        if self.torch_on:
            self.torch_bat = max(0, self.torch_bat - TORCH_DRAIN)
            if self.torch_bat == 0:
                self.torch_on = False
                self._narrate("The torch dies. Darkness absolute.")
                self.blood_drips = [(random.randint(0,W),0,random.uniform(2,5),160)
                                    for _ in range(20)]
                self._jumpscare(0.5)

        # flicker
        if self.torch_on and self.torch_bat > 0:
            if self.torch_bat < 15 and random.random() < 0.12:
                self.flicker = random.uniform(0.08, 0.60)
            elif self.torch_bat < 30 and random.random() < 0.05:
                self.flicker = random.uniform(0.50, 0.90)
            elif random.random() < 0.018:
                self.flicker = random.uniform(0.82, 1.0)
            else:
                self.flicker = min(1.0, self.flicker + 0.09)
        else:
            self.flicker = 0.12

        # enemies
        for e in self.enemies:
            attacked = e.update(self.px, self.py, dt)
            if attacked:
                self._jumpscare(1.0)
                ang = math.atan2(self.py-e.y, self.px-e.x)
                e.x -= math.cos(ang)*1.4; e.y -= math.sin(ang)*1.4

            if e.active and math.hypot(self.px-e.x, self.py-e.y) < 5.0:
                self.sanity = max(0, self.sanity - 0.018)

            # growl when nearby
            if e.active and e.growl_cd <= 0:
                d = math.hypot(self.px-e.x, self.py-e.y)
                if d < 12:
                    self._play('growl', max(0.1, 0.6*(1-d/12)))
                e.growl_cd = random.randint(180, 500)

        if not self.torch_on:
            self.sanity = max(0, self.sanity - 0.010)

        # heartbeat
        if self.sanity < 30:
            self.heartbeat_t += 1
            interval = int(30 + self.sanity * 1.0)
            if self.heartbeat_t % interval == 0:
                self._play('heart', 0.7)
                self.blood_drips += [(random.randint(0,W),0,random.uniform(1,3),70)
                                     for _ in range(5)]
                self.shake_t = 8

        # random events
        if self.frame % (FPS*20) == 0:
            self._narrate(random.choice(self.narratives))
        if self.frame % (FPS*55) == 0 and random.random() < 0.55:
            self._jumpscare(random.uniform(0.5, 1.0))

        # shake
        if self.shake_t > 0:
            intensity = min(8, self.shake_t)
            self.shake_x = random.randint(-intensity, intensity)
            self.shake_y = random.randint(-intensity//2, intensity//2)
            self.shake_t -= 1
        else:
            self.shake_x = self.shake_y = 0

        if self.js_active:
            self.js_timer -= 1
            if self.js_timer <= 0: self.js_active = False

        if self.narr_timer > 0: self.narr_timer -= 1

        # win/lose
        if len(self.found) >= 5:
            if cell_at(self.px,self.py)=='9' or \
               math.hypot(self.px-EXIT_WORLD[0], self.py-EXIT_WORLD[1]) < 1.6:
                self.won = True
        if self.sanity <= 0:
            self.dead = True

    # ════════════════════════════════════════════════════════════
    #   DRAW
    # ════════════════════════════════════════════════════════════
    def draw(self):
        cols = self._cast()
        self._draw_3d(cols)
        self._draw_sprites()
        self._draw_darkness()
        self.render_surf.blit(self.vignette, (0,0))

        # grain overlay
        if self.sanity < 70:
            grain_alpha = int((70-self.sanity)*2.0)
            self.grain.set_alpha(grain_alpha)
            self.render_surf.blit(self.grain, (0,0))

        self.screen.blit(self.render_surf, (self.shake_x, self.shake_y))

        self._draw_insanity()
        self._draw_blood_drips()
        self._draw_static()
        self._draw_chromatic_aberration()
        self._draw_vhs()
        self._draw_particles()
        self._draw_minimap()
        self._draw_hud()
        self._draw_jumpscare()

        if self.show_guide:
            self._draw_guide()

        pygame.display.flip()

    def _end_screen(self, title, lines, col):
        for alpha in range(0, 220, 4):
            ov = pygame.Surface((W,H), pygame.SRCALPHA)
            ov.fill((0,0,0,alpha))
            self.screen.blit(ov,(0,0))
            pygame.display.flip()
            pygame.time.wait(16)

        ov = pygame.Surface((W,H),pygame.SRCALPHA)
        ov.fill((0,0,0,215))
        self.screen.blit(ov,(0,0))
        ts = self.f_big.render(title, True, col)
        self.screen.blit(ts,(W//2-ts.get_width()//2, H//2-120))
        for i,ln in enumerate(lines):
            s = self.f_med.render(ln, True,(150,110,70))
            self.screen.blit(s,(W//2-s.get_width()//2, H//2-40+i*32))
        pygame.display.flip()
        pygame.time.wait(5000)

    # ════════════════════════════════════════════════════════════
    #   MAIN LOOP
    # ════════════════════════════════════════════════════════════
    def run(self):
        prev    = time.time()
        running = True
        while running:
            now  = time.time()
            dt   = min(now-prev, 0.05)
            prev = now

            running = self.handle_events()
            if not running: break

            if not self.show_guide:
                self.handle_movement(dt)
                self.update(dt)

            self.draw()

            if self.dead:
                t = int(time.time()-self.start_time)
                self._end_screen("YOU ARE LOST",[
                    f"Sanity shattered after {t} seconds",
                    f"Items recovered: {len(self.found)} / 5",
                    "", "The house keeps you now."
                ],(200,15,15))
                break

            if self.won:
                t = int(time.time()-self.start_time)
                self._end_screen("YOU ESCAPED",[
                    f"Time inside: {t} seconds",
                    f"Items recovered: {len(self.found)} / 5",
                    f"Final sanity: {int(self.sanity)}%",
                    "", "But it remembers your face."
                ],(20,180,20))
                break

            self.clock.tick(FPS)

        pygame.event.set_grab(False)
        pygame.mouse.set_visible(True)
        pygame.quit()


# ════════════════════════════════════════════════════════════════
#   TITLE SCREEN
# ════════════════════════════════════════════════════════════════
def title_screen():
    pygame.init()
    pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
    screen = pygame.display.set_mode((W,H), pygame.DOUBLEBUF)
    pygame.display.set_caption("ECHOES OF THE DAMNED")
    pygame.mouse.set_visible(True)
    clock = pygame.time.Clock()

    for fn in ["couriernew","lucidaconsole","consolas"]:
        try:
            f_title = pygame.font.SysFont(fn, 62, bold=True)
            f_sub   = pygame.font.SysFont(fn, 22)
            f_med   = pygame.font.SysFont(fn, 18)
            f_sm    = pygame.font.SysFont(fn, 13)
            break
        except: pass
    else:
        f_title = pygame.font.Font(None, 66)
        f_sub   = pygame.font.Font(None, 26)
        f_med   = pygame.font.Font(None, 22)
        f_sm    = pygame.font.Font(None, 16)

    t = 0
    particles = []

    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: pygame.quit(); sys.exit()
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE: pygame.quit(); sys.exit()
                if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    pygame.quit(); return
            if ev.type == pygame.MOUSEBUTTONDOWN:
                pygame.quit(); return

        t += 1

        # background
        screen.fill((0,0,0))

        # animated blood drip columns
        for i in range(0, W, 48):
            phase = math.sin(t*0.022 + i*0.11)
            h2 = int(55 + 35*phase)
            c  = int(40 + 18*phase)
            pygame.draw.rect(screen,(c,0,0),(i,0,7,h2),border_radius=3)

        # floating particles
        if t % 8 == 0 and random.random() < 0.7:
            particles.append([random.randint(0,W), H+10,
                               random.uniform(-0.3,0.3),
                               random.uniform(-0.8,-0.3),
                               random.randint(160,255)])
        alive = []
        for p in particles:
            p[0]+=p[2]; p[1]+=p[3]
            if p[1] > 0:
                pygame.draw.circle(screen,(p[4],0,0),(int(p[0]),int(p[1])),1)
                alive.append(p)
        particles[:] = alive

        # title
        flicker_a = 200 + int(55*math.sin(t*0.07))
        if t % 120 < 4: flicker_a = 40

        # shadow
        shadow = f_title.render("ECHOES OF THE DAMNED", True,(30,0,0))
        screen.blit(shadow,(W//2-shadow.get_width()//2+3, H//2-158+3))
        ts = f_title.render("ECHOES OF THE DAMNED", True,(flicker_a,0,0))
        screen.blit(ts,(W//2-ts.get_width()//2, H//2-158))

        sub = f_sub.render("—  T H E   H O L L O W  —", True,(70,35,18))
        screen.blit(sub,(W//2-sub.get_width()//2, H//2-82))

        # separator line
        pygame.draw.line(screen,(50,20,10),(W//2-220,H//2-55),(W//2+220,H//2-55),1)

        info = [
            "Collect 5 hidden items, then find the EXIT door.",
            "",
            "W A S D  +  Mouse   —   Move & Look",
            "F  —  Torch           E  —  Pick up item",
            "M  —  Minimap         TAB  —  Field Guide",
        ]
        for i,ln in enumerate(info):
            c = (62,42,22) if ln else (0,0,0)
            s = f_med.render(ln, True, c)
            screen.blit(s,(W//2-s.get_width()//2, H//2-28+i*23))

        # blink start prompt
        blink = "[ PRESS ENTER OR CLICK TO ENTER THE HOLLOW ]" if (t//40)%2==0 else ""
        bs = f_sub.render(blink, True,(110,50,18))
        screen.blit(bs,(W//2-bs.get_width()//2, H//2+140))

        # version
        vs = f_sm.render("v4.0  REMASTER  |  pip install pygame", True,(24,14,8))
        screen.blit(vs,(W-vs.get_width()-10, H-16))

        # scanlines
        for y in range(0, H, 3):
            pygame.draw.line(screen,(0,0,0,18),(0,y),(W,y))

        pygame.display.flip()
        clock.tick(60)


if __name__ == "__main__":
    title_screen()
    g = Game()
    g.run()

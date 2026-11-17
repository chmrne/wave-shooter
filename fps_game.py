import array
import atexit
import webbrowser
import json
import os
import random
import shutil
import sys
import tempfile
import wave
from math import atan2, ceil, cos, degrees, exp, pi, radians, sin, sqrt, tan
from pathlib import Path
from urllib.parse import quote

from panda3d.core import (
    AmbientLight, AntialiasAttrib, Camera, CardMaker, ClockObject,
    DirectionalLight, Filename, Fog, Geom, GeomNode, GeomPoints, GeomTriangles,
    GeomVertexData, GeomVertexFormat, GeomVertexWriter, KeyboardButton,
    MouseButton, NodePath, PerspectiveLens, PNMImage, PointLight,
    SamplerState, Texture, TextNode, TextureStage, TransparencyAttrib, Vec2,
    Vec3, Vec4, WindowProperties, loadPrcFileData,
)

loadPrcFileData("", """
window-title Wave Shooter
win-size 1280 720
sync-video 1
framebuffer-multisample 1
multisamples 4
basic-shaders-only false
""")

from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
from direct.gui.DirectGui import DirectFrame, DirectButton, DirectSlider, DirectLabel
from direct.gui import DirectGuiGlobals as DGG

from panda3d.core import WindowProperties


globalClock = ClockObject.getGlobalClock()

ARENA_HALF = 25.0
PLAYER_RADIUS = 0.42
EYE_HEIGHT = 1.7
STEP_HEIGHT = 0.35

WALK_SPEED = 6.5
SPRINT_SPEED = 10.0
GROUND_ACCEL = 60.0
GROUND_FRICTION = 70.0
AIR_ACCEL = 14.0
GRAVITY = 26.0
JUMP_SPEED = 9.6

MAG_SIZE = 30
START_RESERVE = 120
FIRE_DELAY = 0.10
RELOAD_TIME = 1.5
BULLET_DAMAGE = 26
HEADSHOT_MULT = 3.0

SPAWN_TIME = 0.9
HORIZON = (0.07, 0.09, 0.17)

DIFFICULTY = {
    "Easy":   dict(hp=0.75, dmg=0.6, speed=0.9, count=0.8, money=0.8),
    "Normal": dict(hp=1.0, dmg=1.0, speed=1.0, count=1.0, money=1.0),
    "Hard":   dict(hp=1.3, dmg=1.4, speed=1.1, count=1.3, money=1.35),
}

INTRO_WAVES = {
    "Easy":   dict(grunt=1, runner=3, brute=5, spitter=7, exploder=9, armored=11),
    "Normal": dict(grunt=1, runner=2, brute=4, spitter=5, exploder=6, armored=8),
    "Hard":   dict(grunt=1, runner=2, brute=3, spitter=4, exploder=5, armored=6),
}
BOSS_EVERY = 5

ENEMY_TYPES = {
    "grunt": dict(name="Grunt", desc="Standard infantry", behavior="melee",
                  scale=0.85, hp=100, speed=3.3, dmg=10, windup=0.45, reach=1.9, turn=420,
                  color=(0.62, 0.14, 0.14, 1), skin=(0.78, 0.58, 0.46, 1), points=100, money=15),
    "runner": dict(name="Runner", desc="Fast and fragile", behavior="melee",
                   scale=0.70, hp=55, speed=5.8, dmg=6, windup=0.30, reach=1.7, turn=600,
                   color=(0.85, 0.45, 0.10, 1), skin=(0.85, 0.70, 0.50, 1), points=125, money=20),
    "brute": dict(name="Brute", desc="Slow, heavy hitter", behavior="melee",
                  scale=1.25, hp=320, speed=2.0, dmg=24, windup=0.70, reach=2.5, turn=220,
                  color=(0.45, 0.20, 0.60, 1), skin=(0.60, 0.50, 0.62, 1), points=300, money=55),
    "spitter": dict(name="Spitter", desc="Spits acid from a distance - keep moving", behavior="ranged",
                    scale=0.80, hp=70, speed=3.0, dmg=12, windup=0.60, reach=1.7, turn=360,
                    color=(0.20, 0.50, 0.18, 1), skin=(0.55, 0.80, 0.40, 1), points=200, money=30),
    "exploder": dict(name="Exploder", desc="Blows up near you - shoot it from afar", behavior="explode",
                     scale=0.85, hp=45, speed=4.6, dmg=40, windup=0.90, reach=2.8, turn=480,
                     color=(0.85, 0.55, 0.08, 1), skin=(0.85, 0.75, 0.45, 1), points=175, money=25),
    "armored": dict(name="Armored", desc="Body shots barely hurt - aim for the head", behavior="melee",
                    scale=1.00, hp=220, speed=2.6, dmg=16, windup=0.55, reach=2.1, turn=300,
                    color=(0.32, 0.34, 0.40, 1), skin=(0.70, 0.60, 0.55, 1), points=250, money=45,
                    armor=0.65),
    "titan": dict(name="TITAN", desc="Boss", behavior="melee",
                  scale=1.90, hp=1100, speed=2.2, dmg=35, windup=0.90, reach=3.3, turn=170,
                  color=(0.30, 0.10, 0.10, 1), skin=(0.55, 0.35, 0.30, 1), points=2000, money=500,
                  armor=0.2),
}

WEAPON_ORDER = ["rifle", "pistol", "smg", "shotgun", "sniper", "minigun"]
_WEAPON_DEFAULTS = dict(pellets=1, falloff=None, scope=False, ramp=0.0, hip_spread=None)
WEAPONS = {
    "rifle": dict(name="Assault Rifle", short="RIFLE", price=0, auto=True, damage=26, delay=0.10,
                  mag=30, reserve=120, reload=1.5, spread=0.25, recoil=0.65, zoom=0.62, move=1.0,
                  head=3.0, pitch=1.0, vol=0.9, flash=1.0, desc="Balanced all-rounder"),
    "pistol": dict(name="Pistol", short="PISTOL", price=0, auto=False, damage=38, delay=0.17,
                   mag=15, reserve=90, reload=1.0, spread=0.15, recoil=0.45, zoom=0.70, move=1.05,
                   head=3.0, pitch=1.3, vol=0.8, flash=0.6, desc="Accurate sidearm with a fast reload"),
    "smg": dict(name="SMG", short="SMG", price=500, auto=True, damage=15, delay=0.062,
                mag=40, reserve=200, reload=1.3, spread=0.55, recoil=0.35, zoom=0.80, move=1.08,
                head=2.5, pitch=1.4, vol=0.75, flash=0.8, desc="Huge fire rate, low damage, great mobility"),
    "shotgun": dict(name="Pump Shotgun", short="SHOTGUN", price=800, auto=False, damage=13, pellets=9,
                    delay=0.75, mag=6, reserve=36, reload=2.0, spread=3.2, recoil=1.7, zoom=0.85,
                    move=0.95, head=2.0, pitch=0.65, vol=1.1, flash=1.6, falloff=(8, 30),
                    desc="Nine pellets - devastating up close, weak at range"),
    "sniper": dict(name="Sniper Rifle", short="SNIPER", price=1400, auto=False, damage=140, delay=1.1,
                   mag=5, reserve=30, reload=2.2, spread=0.05, hip_spread=2.5, recoil=3.2, zoom=0.22,
                   move=0.9, head=3.0, pitch=0.5, vol=1.1, flash=1.4, scope=True,
                   desc="Scoped one-shot power. Right click to look through the scope"),
    "minigun": dict(name="Minigun", short="MINIGUN", price=2500, auto=True, damage=14, delay=0.04,
                    mag=120, reserve=360, reload=4.0, spread=1.0, recoil=0.22, zoom=0.85, move=0.78,
                    head=2.0, pitch=1.15, vol=0.7, flash=1.1, ramp=0.8,
                    desc="Spins up slowly, then shreds everything. Heavy and slow"),
}
for _k, _v in list(WEAPONS.items()):
    WEAPONS[_k] = dict(_WEAPON_DEFAULTS, **_v)

SKIN_ORDER = ["default", "desert", "arctic", "crimson", "carbon", "neon", "gold"]
SKINS = {
    "default": dict(name="Standard Issue", price=0, glow=False,
                    body=(0.22, 0.24, 0.27), dark=(0.15, 0.16, 0.19), metal=(0.42, 0.44, 0.48),
                    accent=(0.80, 0.45, 0.10), grip=(0.28, 0.19, 0.12), glove=(0.10, 0.10, 0.13)),
    "desert": dict(name="Desert Camo", price=300, glow=False,
                   body=(0.62, 0.52, 0.34), dark=(0.45, 0.37, 0.24), metal=(0.40, 0.34, 0.25),
                   accent=(0.32, 0.38, 0.20), grip=(0.42, 0.31, 0.20), glove=(0.35, 0.30, 0.20)),
    "arctic": dict(name="Arctic", price=300, glow=False,
                   body=(0.85, 0.88, 0.92), dark=(0.62, 0.67, 0.74), metal=(0.45, 0.50, 0.56),
                   accent=(0.30, 0.55, 0.85), grip=(0.55, 0.60, 0.66), glove=(0.30, 0.35, 0.42)),
    "crimson": dict(name="Crimson Fury", price=450, glow=False,
                    body=(0.60, 0.08, 0.09), dark=(0.28, 0.04, 0.05), metal=(0.30, 0.30, 0.33),
                    accent=(1.00, 0.75, 0.20), grip=(0.20, 0.06, 0.06), glove=(0.14, 0.06, 0.06)),
    "carbon": dict(name="Carbon Stealth", price=500, glow=False,
                   body=(0.08, 0.08, 0.10), dark=(0.04, 0.04, 0.05), metal=(0.20, 0.20, 0.23),
                   accent=(0.55, 0.55, 0.60), grip=(0.06, 0.06, 0.08), glove=(0.05, 0.05, 0.06)),
    "neon": dict(name="Neon Pulse", price=700, glow=True,
                 body=(0.10, 0.11, 0.18), dark=(0.05, 0.05, 0.10), metal=(0.25, 0.25, 0.36),
                 accent=(0.10, 0.95, 1.00), grip=(0.08, 0.08, 0.14), glove=(0.06, 0.06, 0.10)),
    "gold": dict(name="Royal Gold", price=1200, glow=False,
                 body=(0.95, 0.75, 0.20), dark=(0.72, 0.52, 0.10), metal=(1.00, 0.86, 0.45),
                 accent=(0.80, 0.10, 0.10), grip=(0.38, 0.22, 0.09), glove=(0.16, 0.11, 0.05)),
}


def optic(y, z0, w=0.064, h=0.07, depth=0.08):
    t = 0.008
    zc = z0 + 0.02 + h / 2
    parts = [
        ("metal", (w + 2 * t + 0.016, depth + 0.02, 0.02), (0, y, z0 + 0.01), None),
        ("metal", (t, depth, h), (-(w / 2 + t / 2), y, zc), None),
        ("metal", (t, depth, h), (w / 2 + t / 2, y, zc), None),
        ("metal", (w + 2 * t, depth, 0.01), (0, y, zc + h / 2 + 0.005), None),
    ]
    return parts, zc


def _spec_rifle():
    op, zc = optic(0.05, 0.05)
    parts = [
        ("body", (0.08, 0.50, 0.10), (0, 0, 0), None),
        ("dark", (0.075, 0.32, 0.085), (0, 0.38, -0.005), None),
        ("metal", (0.03, 0.28, 0.03), (0, 0.68, 0.01), None),
        ("metal", (0.045, 0.06, 0.045), (0, 0.84, 0.01), None),
        ("body", (0.06, 0.30, 0.12), (0, -0.38, -0.02), None),
        ("grip", (0.05, 0.08, 0.16), (0, -0.14, -0.12), (0, -15, 0)),
        ("accent", (0.05, 0.09, 0.20), (0, 0.06, -0.15), (0, 8, 0)),
        ("glove", (0.09, 0.15, 0.09), (-0.03, 0.42, -0.08), None),
        ("glove", (0.09, 0.10, 0.10), (0, -0.15, -0.20), None),
    ] + op
    return dict(parts=parts, muzzle=(0.92, 0.01), hip=(0.20, 0.55, -0.20), ads=(0.42, zc))


def _spec_pistol():
    op, zc = optic(0.03, 0.07, w=0.036, h=0.04, depth=0.06)
    parts = [
        ("dark", (0.05, 0.26, 0.06), (0, 0.05, 0.04), None),
        ("body", (0.045, 0.20, 0.04), (0, 0.02, 0.0), None),
        ("grip", (0.045, 0.07, 0.14), (0, -0.08, -0.08), (0, -12, 0)),
        ("metal", (0.022, 0.07, 0.022), (0, 0.20, 0.04), None),
        ("accent", (0.012, 0.05, 0.012), (0, 0.15, 0.078), None),
        ("glove", (0.08, 0.09, 0.10), (0, -0.09, -0.10), None),
        ("glove", (0.07, 0.10, 0.07), (-0.045, -0.03, -0.07), None),
    ] + op
    return dict(parts=parts, muzzle=(0.26, 0.04), hip=(0.17, 0.45, -0.16), ads=(0.30, zc))


def _spec_smg():
    op, zc = optic(0.0, 0.055, w=0.05, h=0.05, depth=0.07)
    parts = [
        ("body", (0.07, 0.34, 0.11), (0, 0, 0), None),
        ("dark", (0.05, 0.20, 0.05), (0, 0.27, 0.015), None),
        ("metal", (0.04, 0.16, 0.04), (0, 0.45, 0.015), None),
        ("metal", (0.03, 0.20, 0.05), (0, -0.26, 0.0), None),
        ("dark", (0.04, 0.05, 0.12), (0, 0.20, -0.10), None),
        ("accent", (0.04, 0.07, 0.22), (0, 0.0, -0.17), None),
        ("grip", (0.045, 0.07, 0.14), (0, -0.12, -0.12), (0, -12, 0)),
        ("glove", (0.09, 0.12, 0.09), (0, 0.20, -0.14), None),
        ("glove", (0.09, 0.10, 0.10), (0, -0.12, -0.20), None),
    ] + op
    return dict(parts=parts, muzzle=(0.56, 0.015), hip=(0.20, 0.50, -0.19), ads=(0.38, zc))


def _spec_shotgun():
    op, zc = optic(-0.02, 0.05, w=0.05, h=0.05, depth=0.07)
    parts = [
        ("dark", (0.07, 0.42, 0.10), (0, -0.05, 0), None),
        ("metal", (0.04, 0.70, 0.04), (0, 0.50, 0.025), None),
        ("metal", (0.035, 0.55, 0.035), (0, 0.45, -0.03), None),
        ("grip", (0.07, 0.18, 0.07), (0, 0.35, -0.08), None),
        ("grip", (0.06, 0.36, 0.13), (0, -0.42, -0.02), None),
        ("accent", (0.02, 0.60, 0.012), (0, 0.45, 0.05), None),
        ("glove", (0.09, 0.13, 0.09), (-0.02, 0.35, -0.09), None),
        ("glove", (0.09, 0.10, 0.10), (0, -0.15, -0.12), None),
    ] + op
    return dict(parts=parts, muzzle=(0.86, 0.025), hip=(0.20, 0.50, -0.20), ads=(0.40, zc))


def _spec_sniper():
    parts = [
        ("dark", (0.07, 0.55, 0.10), (0, 0, 0), None),
        ("metal", (0.028, 0.75, 0.028), (0, 0.62, 0.01), None),
        ("metal", (0.045, 0.07, 0.045), (0, 1.02, 0.01), None),
        ("body", (0.06, 0.40, 0.14), (0, -0.48, -0.02), None),
        ("grip", (0.05, 0.08, 0.16), (0, -0.17, -0.12), (0, -15, 0)),
        ("accent", (0.045, 0.08, 0.14), (0, 0.08, -0.13), None),
        ("dark", (0.055, 0.30, 0.055), (0, 0.05, 0.115), None),
        ("dark", (0.075, 0.07, 0.075), (0, 0.22, 0.115), None),
        ("dark", (0.065, 0.06, 0.065), (0, -0.12, 0.115), None),
        ("metal", (0.03, 0.04, 0.025), (0, 0.05, 0.06), None),
        ("metal", (0.02, 0.06, 0.02), (0.06, -0.05, 0.03), None),
        ("glove", (0.09, 0.14, 0.09), (-0.02, 0.40, -0.07), None),
        ("glove", (0.09, 0.10, 0.10), (0, -0.17, -0.20), None),
    ]
    return dict(parts=parts, muzzle=(1.10, 0.01), hip=(0.20, 0.50, -0.20), ads=(0.40, 0.115))


def _spec_minigun():
    op, zc = optic(-0.05, 0.07, w=0.06, h=0.06, depth=0.07)
    parts = [
        ("dark", (0.12, 0.40, 0.14), (0, 0, 0), None),
        ("metal", (0.03, 0.62, 0.03), (0.032, 0.55, 0.03), None),
        ("metal", (0.03, 0.62, 0.03), (-0.032, 0.55, 0.03), None),
        ("metal", (0.03, 0.62, 0.03), (0.0, 0.55, -0.03), None),
        ("body", (0.11, 0.06, 0.11), (0, 0.42, 0.0), None),
        ("body", (0.11, 0.06, 0.11), (0, 0.82, 0.0), None),
        ("accent", (0.10, 0.22, 0.18), (0.13, -0.02, -0.10), None),
        ("grip", (0.05, 0.08, 0.16), (0, -0.14, -0.14), (0, -15, 0)),
        ("glove", (0.09, 0.15, 0.09), (0, 0.18, -0.12), None),
        ("glove", (0.09, 0.10, 0.10), (0, -0.15, -0.22), None),
    ] + op
    return dict(parts=parts, muzzle=(0.88, 0.0), hip=(0.20, 0.55, -0.22), ads=(0.40, zc))


WEAPON_MODELS = {
    "rifle": _spec_rifle(), "pistol": _spec_pistol(), "smg": _spec_smg(),
    "shotgun": _spec_shotgun(), "sniper": _spec_sniper(), "minigun": _spec_minigun(),
}


def weapon_stats(wid):
    w = WEAPONS[wid]
    dmg = "%d" % w["damage"] if w["pellets"] == 1 else "%dx%d" % (w["pellets"], w["damage"])
    return "DMG %s    RPM %d    MAG %d    %s" % (dmg, int(60.0 / w["delay"]), w["mag"],
                                                  "AUTO" if w["auto"] else "SEMI")


def scope_fn(nx, ny):
    d = sqrt(nx * nx + ny * ny)
    a = clamp((d - 0.80) / 0.04, 0.0, 1.0)
    a = max(a, clamp((d - 0.55) / 0.25, 0.0, 1.0) ** 2 * 0.35)
    return 0.0, 0.0, 0.0, a


SHOP_W = 1.75
SHOP_TABS = ["Weapons", "Skins", "Supplies"]

MAPS = [
    dict(
        name="Neon Yard", desc="Medium night arena. Scattered crates, neon walls, warm lamps.",
        half=25.0, floor="tile", wall="panel", stars=True,
        horizon=(0.07, 0.09, 0.17), zenith=(0.005, 0.01, 0.045), fog=0.016,
        ambient=(0.34, 0.36, 0.46), sun_color=(0.85, 0.88, 1.0), sun_pos=(28, -28, 48),
        disc_color=(0.9, 0.93, 1.0), disc_size=34,
        wall_tint=(1, 1, 1), crate_tint=(1, 1, 1), pillar_color=(0.85, 0.85, 0.9),
        lamp_color=(1.5, 1.0, 0.55),
        lamps=[(-10, 16), (10, -18), (-20, 0), (20, 18)],
        neon=[(0.1, 0.85, 1.0), (1.0, 0.2, 0.7), (1.0, 0.65, 0.15), (0.3, 1.0, 0.4)],
        spawns=[(0, 0), (3, 3), (-3, 3), (0, -4)],
        blocks=[
            (-8, 6, 3, 3, 2.0, "crate"), (-8, 3.2, 2.2, 2.2, 1.0, "crate"),
            (7, -9, 2.4, 2.4, 1.5, "crate"), (5, -6.6, 1.8, 1.8, 0.8, "crate"),
            (12, 10, 4, 2, 2.5, "crate"), (9.2, 10, 1.6, 1.6, 1.2, "crate"),
            (-14, -10, 3, 3, 2.0, "crate"), (-11.3, -10, 1.6, 1.6, 1.0, "crate"),
            (0, 14, 6, 1, 3.0, "crate"), (-6, -4, 2, 2, 1.5, "crate"),
            (16, -3, 2, 6, 3.0, "crate"), (-18, 12, 2, 2, 2.0, "crate"),
            (-16.2, 10.6, 1.6, 1.6, 1.0, "crate"), (3, -3, 1.6, 1.6, 0.8, "crate"),
            (-10, 16, 1.5, 1.5, 4.0, "pillar"), (10, -18, 1.5, 1.5, 4.0, "pillar"),
            (-20, 0, 1.5, 1.5, 4.0, "pillar"), (20, 18, 1.5, 1.5, 4.0, "pillar"),
        ]),
    dict(
        name="Dusty Outpost", desc="Large daytime arena. A walled compound in the middle, open desert around it.",
        half=32.0, floor="sand", wall="stone", stars=False,
        horizon=(0.80, 0.68, 0.50), zenith=(0.28, 0.48, 0.80), fog=0.007,
        ambient=(0.55, 0.52, 0.48), sun_color=(1.0, 0.92, 0.78), sun_pos=(30, -20, 55),
        disc_color=(1.0, 0.92, 0.65), disc_size=46,
        wall_tint=(1, 1, 1), crate_tint=(0.95, 0.85, 0.7), pillar_color=(0.82, 0.72, 0.58),
        lamp_color=(1.0, 0.8, 0.5),
        lamps=[], neon=[],
        spawns=[(0, 4), (0, -4), (4, 0), (-4, 0)],
        blocks=[
            (-4.5, 7, 5, 1, 3.0, "wall"), (4.5, 7, 5, 1, 3.0, "wall"),
            (-4.5, -7, 5, 1, 3.0, "wall"), (4.5, -7, 5, 1, 3.0, "wall"),
            (-7, 4.5, 1, 5, 3.0, "wall"), (-7, -4.5, 1, 5, 3.0, "wall"),
            (7, 4.5, 1, 5, 3.0, "wall"), (7, -4.5, 1, 5, 3.0, "wall"),
            (0, 0, 2, 2, 1.5, "crate"), (1.9, 0, 1.4, 1.4, 0.8, "crate"),
            (20, 0, 3, 3, 5.0, "pillar"), (-20, 0, 3, 3, 5.0, "pillar"),
            (0, 22, 4, 2.5, 4.0, "pillar"), (0, -22, 4, 2.5, 4.0, "pillar"),
            (16, 16, 3, 3, 2.0, "crate"), (13.2, 16, 1.6, 1.6, 1.0, "crate"),
            (-16, 16, 3, 3, 2.0, "crate"), (-13.2, 16, 1.6, 1.6, 1.0, "crate"),
            (16, -16, 3, 3, 2.0, "crate"), (16, -13.2, 1.6, 1.6, 1.0, "crate"),
            (-16, -16, 3, 3, 2.0, "crate"), (-16, -13.2, 1.6, 1.6, 1.0, "crate"),
            (10, 11, 4, 0.8, 1.4, "wall"), (-10, -11, 4, 0.8, 1.4, "wall"),
            (11, -9, 0.8, 4, 1.4, "wall"), (-11, 9, 0.8, 4, 1.4, "wall"),
            (25, 10, 2, 2, 1.5, "crate"), (-25, -10, 2, 2, 1.5, "crate"),
            (26, -12, 2, 2, 1.5, "crate"), (-26, 12, 2, 2, 1.5, "crate"),
        ]),
    dict(
        name="Toxic Foundry", desc="Small, foggy and tight. Long walls make lanes - watch every corner.",
        half=20.0, floor="grate", wall="foundry", stars=False,
        horizon=(0.05, 0.10, 0.07), zenith=(0.01, 0.03, 0.02), fog=0.03,
        ambient=(0.27, 0.36, 0.30), sun_color=(0.55, 0.90, 0.65), sun_pos=(-20, 25, 45),
        disc_color=(0.6, 1.0, 0.7), disc_size=26,
        wall_tint=(0.9, 1.0, 0.9), crate_tint=(0.7, 1.0, 0.75), pillar_color=(0.6, 0.78, 0.62),
        lamp_color=(0.5, 1.4, 0.6),
        lamps=[(-13, -13), (13, 13), (-13, 13), (13, -13)],
        neon=[(0.3, 1.0, 0.4), (0.9, 1.0, 0.2), (0.3, 1.0, 0.4), (0.9, 1.0, 0.2)],
        spawns=[(0, 2), (0, -2), (2, 0), (-2, 0)],
        blocks=[
            (-6, 0, 1, 22, 3.5, "wall"), (6, 0, 1, 22, 3.5, "wall"),
            (-13, 8, 8, 1, 3.5, "wall"), (13, -8, 8, 1, 3.5, "wall"),
            (0, 6, 2.5, 2.5, 1.5, "crate"), (0, -6, 2.5, 2.5, 1.5, "crate"),
            (3, 8, 2, 2, 1.0, "crate"), (-3, -8, 2, 2, 1.0, "crate"),
            (-14, -3, 2.5, 2.5, 1.5, "crate"), (-11.5, -3, 1.4, 1.4, 0.8, "crate"),
            (14, 3, 2.5, 2.5, 1.5, "crate"), (11.5, 3, 1.4, 1.4, 0.8, "crate"),
            (-13, -13, 2, 2, 4.0, "pillar"), (13, 13, 2, 2, 4.0, "pillar"),
            (-13, 13, 2, 2, 4.0, "pillar"), (13, -13, 2, 2, 4.0, "pillar"),
        ]),
]


def map_boxes(M):
    h = M["half"]
    L = h * 2 + 2
    out = [(-L / 2, L / 2, h, h + 1, 4.0), (-L / 2, L / 2, -h - 1, -h, 4.0),
           (h, h + 1, -L / 2, L / 2, 4.0), (-h - 1, -h, -L / 2, L / 2, 4.0)]
    for x, y, sx, sy, hh, _style in M["blocks"]:
        out.append((x - sx / 2, x + sx / 2, y - sy / 2, y + sy / 2, hh))
    return out


PAYPAL_ME_USER = ""
PAYPAL_CURRENCY = "USD"
DONATION_TIERS = [
    ("Buy me a coffee", 3, "A small thank-you for the game"),
    ("Supporter", 10, "Helps me keep adding maps, guns and enemies"),
    ("Big supporter", 25, "You are amazing - thank you so much!"),
]


def clean_paypal_user(name):
    n = str(name).strip()
    for prefix in ("https://", "http://", "www.", "paypal.me/", "@"):
        if n.lower().startswith(prefix):
            n = n[len(prefix):]
    return n.strip("/ ").split("/")[0]


def paypal_url(user, amount, currency=None):
    user = clean_paypal_user(user)
    if not user:
        return None
    return "https://www.paypal.me/%s/%g%s" % (quote(user), amount, currency or PAYPAL_CURRENCY)


CROSSHAIR_COLORS = {
    "White": (1, 1, 1), "Green": (0.3, 1, 0.4), "Cyan": (0.3, 0.9, 1),
    "Red": (1, 0.3, 0.3), "Yellow": (1, 0.9, 0.3),
}

DEFAULTS = dict(
    sensitivity=1.0, ads_sens=0.6, smoothing=0.0, invert_y=False, fov=90.0,
    ads_mode="Hold", difficulty="Normal", head_bob=True, screen_shake=0.6,
    show_fps=False, crosshair="Green",
    shadows="High", bloom=True, aa=True, vignette=True, brightness=1.0,
    particles="High",
    sfx_volume=0.8, music_volume=0.45,
    high_score=0, last_map=0, show_intro=True,
)
SETTINGS_PATH = Path.home() / ".panda_fps_v3.json"
LEGACY_SETTINGS_PATH = Path.home() / ".panda_fps_settings.json"


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def smoothstep(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


PROFILE_DEFAULTS = dict(money=0, best_wave=0)


def load_data():
    cfg = dict(DEFAULTS)
    prof = dict(money=0, best_wave=0, owned=["rifle", "pistol"], skins=["default"],
                equipped="rifle", skin_of={})
    raw = None
    for path in (SETTINGS_PATH, LEGACY_SETTINGS_PATH):
        try:
            with open(path, "r") as f:
                raw = json.load(f)
            break
        except Exception:
            continue
    try:
        if isinstance(raw, dict):
            s = raw.get("settings", raw)
            for k, v in s.items():
                if k not in cfg:
                    continue
                if isinstance(cfg[k], bool):
                    if isinstance(v, bool):
                        cfg[k] = v
                elif isinstance(cfg[k], (int, float)):
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        cfg[k] = type(cfg[k])(v)
                elif isinstance(v, str):
                    cfg[k] = v
            p = raw.get("profile", {})
            if isinstance(p, dict):
                if isinstance(p.get("money"), int):
                    prof["money"] = max(0, p["money"])
                if isinstance(p.get("best_wave"), int):
                    prof["best_wave"] = max(0, p["best_wave"])
                owned = [w for w in p.get("owned", []) if w in WEAPONS]
                prof["owned"] = [w for w in WEAPON_ORDER if w in owned or w in ("rifle", "pistol")]
                skins = [x for x in p.get("skins", []) if x in SKINS]
                prof["skins"] = [x for x in SKIN_ORDER if x in skins or x == "default"]
                if p.get("equipped") in prof["owned"]:
                    prof["equipped"] = p["equipped"]
                so = p.get("skin_of", {})
                if isinstance(so, dict):
                    for w in WEAPON_ORDER:
                        if so.get(w) in prof["skins"]:
                            prof["skin_of"][w] = so[w]
    except Exception:
        pass
    for w in WEAPON_ORDER:
        prof["skin_of"].setdefault(w, "default")
    return cfg, prof


def save_data(cfg, prof):
    try:
        with open(SETTINGS_PATH, "w") as f:
            json.dump({"settings": cfg, "profile": prof}, f, indent=2)
    except Exception:
        pass


def make_box(sx, sy, sz, color=(1, 1, 1, 1), uv_scale=None):
    fmt = GeomVertexFormat.get_v3n3c4t2()
    vdata = GeomVertexData("box", fmt, Geom.UH_static)
    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [
        ((1, 0, 0),  [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)], (sy, sz)),
        ((-1, 0, 0), [(-hx, hy, -hz), (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz)], (sy, sz)),
        ((0, 1, 0),  [(hx, hy, -hz), (-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz)], (sx, sz)),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)], (sx, sz)),
        ((0, 0, 1),  [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)], (sx, sy)),
        ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)], (sx, sy)),
    ]
    tris = GeomTriangles(Geom.UH_static)
    for i, (n, verts, (w, h)) in enumerate(faces):
        u, v = (w * uv_scale, h * uv_scale) if uv_scale else (1.0, 1.0)
        uvs = [(0, 0), (u, 0), (u, v), (0, v)]
        for vert, uv in zip(verts, uvs):
            vw.addData3(*vert)
            nw.addData3(*n)
            cw.addData4(*color)
            tw.addData2(*uv)
        b = i * 4
        tris.addVertices(b, b + 1, b + 2)
        tris.addVertices(b, b + 2, b + 3)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode("box")
    node.addGeom(geom)
    return NodePath(node)


def ray_box(o, d, mn, mx):
    tmin, tmax = 0.0, 1e9
    for i in range(3):
        if abs(d[i]) < 1e-9:
            if o[i] < mn[i] or o[i] > mx[i]:
                return None
        else:
            t1 = (mn[i] - o[i]) / d[i]
            t2 = (mx[i] - o[i]) / d[i]
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin


def ray_sphere(o, d, c, r):
    oc = o - c
    b = oc.dot(d)
    cc = oc.dot(oc) - r * r
    disc = b * b - cc
    if disc < 0:
        return None
    t = -b - sqrt(disc)
    return t if t >= 0 else None


def resolve_circle_boxes(pos, radius, boxes, z=0.0):
    for x0, x1, y0, y1, h in boxes:
        if h <= z + STEP_HEIGHT:
            continue
        cx = min(max(pos.x, x0), x1)
        cy = min(max(pos.y, y0), y1)
        dx, dy = pos.x - cx, pos.y - cy
        d2 = dx * dx + dy * dy
        if d2 < radius * radius:
            if d2 > 1e-8:
                d = sqrt(d2)
                push = radius - d
                pos.x += dx / d * push
                pos.y += dy / d * push
            else:
                left, right = pos.x - x0, x1 - pos.x
                down, up = pos.y - y0, y1 - pos.y
                m = min(left, right, down, up)
                if m == left:
                    pos.x = x0 - radius
                elif m == right:
                    pos.x = x1 + radius
                elif m == down:
                    pos.y = y0 - radius
                else:
                    pos.y = y1 + radius


K256 = 2 * pi / 256


def make_texture(name, size, fn):
    img = PNMImage(size, size)
    for x in range(size):
        for y in range(size):
            r, g, b = fn(x, y)
            img.setXel(x, y, clamp(r, 0, 1), clamp(g, 0, 1), clamp(b, 0, 1))
    tex = Texture(name)
    tex.load(img)
    tex.setWrapU(SamplerState.WM_repeat)
    tex.setWrapV(SamplerState.WM_repeat)
    tex.setMinfilter(SamplerState.FT_linear_mipmap_linear)
    tex.setMagfilter(SamplerState.FT_linear)
    tex.setAnisotropicDegree(8)
    return tex


def make_rgba_texture(name, size, fn):
    img = PNMImage(size, size, 4)
    for x in range(size):
        for y in range(size):
            nx = x / (size - 1) * 2 - 1
            ny = y / (size - 1) * 2 - 1
            r, g, b, a = fn(nx, ny)
            img.setXelA(x, y, r, g, b, clamp(a, 0, 1))
    tex = Texture(name)
    tex.load(img)
    tex.setWrapU(SamplerState.WM_clamp)
    tex.setWrapV(SamplerState.WM_clamp)
    return tex


def floor_fn(x, y):
    tx, ty = x % 128, y % 128
    checker = ((x // 128) + (y // 128)) % 2
    v = 0.30 + 0.07 * checker
    v += 0.025 * sin(K256 * 6 * x) * sin(K256 * 4 * y) + random.uniform(-0.025, 0.025)
    if tx < 3 or ty < 3:
        v = 0.10
    elif tx < 5 or ty < 5:
        v += 0.07
    return v * 0.95, v, v * 1.1


def wall_fn(x, y):
    yy = 255 - y
    tx, ty = x % 128, yy % 128
    v = 0.34 + random.uniform(-0.02, 0.02) + 0.03 * sin(K256 * 3 * x) * sin(K256 * 2 * yy)
    if tx < 2 or ty < 2:
        v = 0.12
    elif tx < 4 or ty < 4:
        v += 0.06
    if (tx < 20 or tx > 108) and (ty < 20 or ty > 108):
        for cx, cy in ((12, 12), (116, 12), (12, 116), (116, 116)):
            if (tx - cx) ** 2 + (ty - cy) ** 2 < 12:
                v = 0.58
    if yy < 20:
        return (0.85, 0.65, 0.10) if ((x + yy) // 10) % 2 else (0.08, 0.08, 0.08)
    return v * 0.9, v * 0.97, v * 1.15


def crate_fn(x, y):
    edge = min(x, y, 127 - x, 127 - y)
    wood = 0.85 + 0.15 * sin(x * 0.7 + 2.0 * sin(y * 0.09)) + random.uniform(-0.04, 0.04)
    base = (0.55 * wood, 0.38 * wood, 0.20 * wood)
    if edge < 12:
        along = y if min(x, 127 - x) < min(y, 127 - y) else x
        f = 0.75 + 0.1 * sin(along * 0.8)
        base = (0.40 * f, 0.27 * f, 0.14 * f)
        if edge < 2:
            base = (0.15, 0.10, 0.05)
    elif abs(x - y) < 7 or abs(x + y - 127) < 7:
        base = (0.45 * wood, 0.30 * wood, 0.16 * wood)
    return base


def moon_fn(nx, ny):
    d = sqrt(nx * nx + ny * ny)
    if d < 0.33:
        shade = 0.92 + 0.08 * sin(nx * 25) * sin(ny * 21)
        return 0.9 * shade, 0.93 * shade, 1.0 * shade, 1.0
    return 0.7, 0.8, 1.0, exp(-(d - 0.33) * 7.0) * 0.55


def vignette_fn(color, power, strength):
    def fn(nx, ny):
        d = sqrt(nx * nx + ny * ny) / 1.4142
        a = clamp((d - 0.35) / 0.65, 0, 1) ** power * strength
        return color[0], color[1], color[2], a
    return fn


def sand_floor_fn(x, y):
    v = (0.62 + 0.06 * sin(K256 * 5 * x) * sin(K256 * 3 * y) + 0.04 * sin(K256 * (11 * x + 7 * y))
         + random.uniform(-0.03, 0.03))
    if random.random() < 0.004:
        v -= 0.18
    return v, v * 0.86, v * 0.62


def grate_floor_fn(x, y):
    tx, ty = x % 64, y % 64
    v = 0.18 + random.uniform(-0.02, 0.02)
    if 10 < tx < 54 and 10 < ty < 54:
        v = 0.06 if (tx % 8 < 5 and ty % 8 < 5) else 0.16
    if tx < 3 or ty < 3:
        v = 0.30
    return v * 0.8, v, v * 0.85


def stone_wall_fn(x, y):
    yy = 255 - y
    off = 16 if (yy // 32) % 2 else 0
    bx, by = (x + off) % 64, yy % 32
    v = 0.66 + random.uniform(-0.04, 0.04) + 0.05 * sin(K256 * 2 * x) * sin(K256 * 3 * yy)
    if bx < 2 or by < 2:
        v = 0.42
    return v, v * 0.86, v * 0.66


def foundry_wall_fn(x, y):
    yy = 255 - y
    tx, ty = x % 128, yy % 128
    v = 0.22 + random.uniform(-0.02, 0.02) + 0.04 * sin(K256 * 3 * x) * sin(K256 * 2 * yy)
    if tx < 2 or ty < 2:
        v = 0.08
    elif tx < 4 or ty < 4:
        v += 0.05
    if yy < 20:
        return (0.2, 0.9, 0.3) if ((x + yy) // 10) % 2 else (0.05, 0.08, 0.05)
    if sin(K256 * 5 * x + 1.0) * sin(K256 * 4 * yy + 2.0) > 0.6:
        return v * 1.5, v * 0.9, v * 0.6
    return v * 0.8, v, v * 0.85


FLOOR_FNS = {"tile": floor_fn, "sand": sand_floor_fn, "grate": grate_floor_fn}
WALL_FNS = {"panel": wall_fn, "stone": stone_wall_fn, "foundry": foundry_wall_fn}


def disc_fn(color):
    def fn(nx, ny):
        d = sqrt(nx * nx + ny * ny)
        if d < 0.33:
            shade_ = 0.94 + 0.06 * sin(nx * 25) * sin(ny * 21)
            return color[0] * shade_, color[1] * shade_, color[2] * shade_, 1.0
        return color[0] * 0.8, color[1] * 0.85, color[2], exp(-(d - 0.33) * 7.0) * 0.55
    return fn


INTRO_CREATOR = "ATMANI MEROUANE"
INTRO_STUDIO_TIME = 5.5
INTRO_SLIDE_TIME = 7.5
INTRO_TITLE_TIME = 6.0
INTRO_FADE = 0.9
INTRO_TYPE_SPEED = 32
INTRO_SLIDES = [
    ("city", "Three nights ago, the city went dark.\nThe last broadcast said only one thing: stay inside."),
    ("dead", "Then the dead began to rise. Zombies filled the streets,\nhungry, relentless and never tired."),
    ("horde", "Every night they return in waves: bigger, faster, deadlier.\nRunners. Brutes. Spitters. And something huge in the dark."),
    ("hero", "You are the last defender of the arena.\nEarn money, upgrade your weapons and hold the line."),
]


class Painter:
    def __init__(self, w=320, h=180, seed=1):
        self.w = w
        self.h = h
        self.img = PNMImage(w, h)
        self.img.fill(0.0, 0.0, 0.0)
        self.rng = random.Random(seed)

    def put(self, x, y, c, a=1.0):
        x = int(x)
        y = int(y)
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        im = self.img
        if a >= 0.999:
            im.setXel(x, y, c[0], c[1], c[2])
        elif a > 0.004:
            b = 1.0 - a
            im.setXel(x, y, im.getRed(x, y) * b + c[0] * a, im.getGreen(x, y) * b + c[1] * a,
                      im.getBlue(x, y) * b + c[2] * a)

    def gradient(self, y0, y1, top, bottom):
        im = self.img
        span = max(1, y1 - y0)
        for y in range(max(0, y0), min(self.h, y1)):
            t = (y - y0) / span
            r = top[0] + (bottom[0] - top[0]) * t
            g = top[1] + (bottom[1] - top[1]) * t
            b = top[2] + (bottom[2] - top[2]) * t
            for x in range(self.w):
                im.setXel(x, y, r, g, b)

    def rect(self, x0, y0, x1, y1, c, a=1.0):
        for y in range(max(0, int(y0)), min(self.h, int(y1))):
            for x in range(max(0, int(x0)), min(self.w, int(x1))):
                self.put(x, y, c, a)

    def disc(self, cx, cy, r, c, a=1.0):
        r2 = r * r
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                    self.put(x, y, c, a)

    def glow(self, cx, cy, r, c, strength=1.0):
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                d = sqrt((x - cx) ** 2 + (y - cy) ** 2)
                if d < r:
                    self.put(x, y, c, min(1.0, (1 - d / r) ** 2 * strength))

    def line(self, x0, y0, x1, y1, w, c, a=1.0):
        steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 1.5) + 1
        for i in range(steps + 1):
            t = i / steps
            self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, max(0.6, w / 2), c, a)

    def zombie(self, cx, by, h, c, eyes=False, dr=1):
        hx = cx + dr * 0.05 * h
        neck = by - 0.80 * h
        hip = by - 0.46 * h
        self.disc(hx, by - 0.90 * h, max(1.2, 0.085 * h), c)
        self.line(hx, neck, cx, hip, max(1.6, 0.13 * h), c)
        sy = neck + 0.05 * h
        self.line(hx, sy, hx + dr * 0.34 * h, sy - 0.03 * h, max(1.0, 0.05 * h), c)
        self.line(hx, sy + 0.05 * h, hx + dr * 0.28 * h, sy + 0.01 * h, max(1.0, 0.05 * h), c)
        self.line(cx, hip, cx - dr * 0.10 * h, by, max(1.1, 0.07 * h), c)
        self.line(cx, hip, cx + dr * 0.13 * h, by, max(1.1, 0.07 * h), c)
        if eyes:
            ex = hx + dr * 0.04 * h
            ey = by - 0.91 * h
            if h > 60:
                self.glow(ex, ey, 0.07 * h, (1.0, 0.45, 0.1), 0.9)
            self.put(ex, ey, (1.0, 0.9, 0.3))
            self.put(ex + dr * max(1.0, 0.04 * h), ey, (1.0, 0.9, 0.3))

    def texture(self, name):
        tex = Texture(name)
        tex.load(self.img)
        tex.setWrapU(SamplerState.WM_clamp)
        tex.setWrapV(SamplerState.WM_clamp)
        tex.setMinfilter(SamplerState.FT_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        return tex


def scene_city(p):
    r = p.rng
    p.gradient(0, 180, (0.03, 0.04, 0.14), (0.52, 0.15, 0.14))
    for _ in range(110):
        p.put(r.randrange(320), r.randrange(0, 95), (1, 1, 1), r.uniform(0.25, 0.9))
    p.glow(245, 40, 52, (0.7, 0.75, 1.0), 0.4)
    p.disc(245, 40, 14, (0.93, 0.95, 1.0))
    p.disc(240, 36, 3, (0.8, 0.82, 0.9), 0.5)
    p.disc(250, 45, 2, (0.8, 0.82, 0.9), 0.5)
    x = -6
    while x < 320:
        w = r.randrange(12, 26)
        h = r.randrange(38, 92)
        p.rect(x, 152 - h, x + w, 152, (0.13, 0.07, 0.16))
        for wy in range(152 - h + 5, 148, 9):
            for wx in range(x + 3, x + w - 3, 6):
                if r.random() < 0.10:
                    p.rect(wx, wy, wx + 2, wy + 3, (0.9, 0.6, 0.3), 0.6)
        x += w + r.randrange(0, 4)
    p.gradient(152, 180, (0.16, 0.05, 0.06), (0.02, 0.01, 0.03))
    p.glow(70, 150, 85, (1.0, 0.38, 0.1), 0.65)
    p.glow(250, 168, 55, (1.0, 0.3, 0.1), 0.25)
    for i in range(7):
        p.line(58 + i * 4, 150, 62 + i * 9 + r.randrange(-6, 6), 30, 7, (0.12, 0.08, 0.1), 0.10)
    x = -10
    while x < 320:
        w = r.randrange(22, 36)
        h = r.randrange(48, 104)
        p.rect(x, 180 - h, x + w, 180, (0.025, 0.025, 0.05))
        for wy in range(180 - h + 6, 172, 9):
            for wx in range(x + 4, x + w - 4, 7):
                q = r.random()
                if q < 0.20:
                    p.rect(wx, wy, wx + 3, wy + 5, (1.0, 0.78, 0.35), 0.9)
                elif q < 0.24:
                    p.rect(wx, wy, wx + 3, wy + 5, (0.95, 0.2, 0.15), 0.9)
        x += w + r.randrange(14, 34)


def scene_dead(p):
    r = p.rng
    p.gradient(0, 112, (0.16, 0.03, 0.06), (0.82, 0.30, 0.14))
    p.glow(205, 112, 100, (1.0, 0.4, 0.2), 0.55)
    p.disc(205, 104, 38, (0.96, 0.40, 0.2), 0.92)
    x = 0
    while x < 320:
        w = r.randrange(8, 20)
        h = r.randrange(6, 26)
        p.rect(x, 112 - h, x + w, 112, (0.10, 0.03, 0.05))
        x += w + r.randrange(0, 6)
    p.gradient(112, 180, (0.14, 0.05, 0.05), (0.02, 0.01, 0.02))
    for y in range(106, 128):
        p.rect(0, y, 320, y + 1, (0.65, 0.26, 0.18), 0.16 * (1 - abs(y - 116) / 12.0))
    for _ in range(14):
        x0 = r.randrange(0, 320)
        y0 = r.randrange(118, 178)
        p.line(x0, y0, x0 + r.randrange(-18, 18), y0 + r.randrange(2, 9), 1.0, (0.01, 0.0, 0.01), 0.6)
    figs = [(170, 138, 32, -1), (300, 142, 36, -1), (255, 146, 46, 1), (30, 150, 52, 1),
            (205, 152, 62, -1), (135, 161, 80, -1), (62, 176, 112, 1)]
    for cx, by, h, dr in sorted(figs, key=lambda f: f[1]):
        t = min(1.0, h / 112.0)
        col = (0.16 * (1 - t) + 0.015, 0.06 * (1 - t) + 0.01, 0.07 * (1 - t) + 0.015)
        p.zombie(cx, by, h, col, eyes=True, dr=dr)


def scene_horde(p):
    r = p.rng
    p.gradient(0, 118, (0.03, 0.04, 0.11), (0.20, 0.14, 0.30))
    for _ in range(70):
        p.put(r.randrange(320), r.randrange(0, 80), (1, 1, 1), r.uniform(0.25, 0.9))
    p.glow(52, 34, 42, (0.7, 0.8, 1.0), 0.35)
    p.disc(52, 34, 12, (0.93, 0.95, 1.0))
    p.rect(0, 92, 320, 122, (0.07, 0.08, 0.14))
    p.rect(0, 92, 320, 94, (0.20, 0.25, 0.40))
    p.rect(0, 100, 320, 102, (0.2, 0.9, 1.0), 0.9)
    for gx in range(10, 330, 40):
        p.glow(gx, 101, 24, (0.2, 0.9, 1.0), 0.20)
    for lx in (40, 270):
        p.rect(lx - 1, 60, lx + 1, 122, (0.05, 0.05, 0.08))
        p.glow(lx, 60, 52, (1.0, 0.65, 0.3), 0.55)
        p.disc(lx, 58, 4, (1.0, 0.82, 0.5))
    p.gradient(122, 180, (0.09, 0.08, 0.13), (0.01, 0.01, 0.02))
    for row, by in enumerate(range(126, 178, 7)):
        h = 14 + row * 5
        t = row / 7.0
        col = (0.01 + 0.07 * (1 - t), 0.01 + 0.03 * (1 - t), 0.02 + 0.06 * (1 - t))
        x = r.randrange(0, 12)
        while x < 330:
            hh = h * r.uniform(0.85, 1.2)
            p.zombie(x, by + r.randrange(-1, 2), hh, col, eyes=(r.random() < 0.7), dr=-1 if r.random() < 0.8 else 1)
            x += hh * r.uniform(0.45, 0.8)


def scene_hero(p):
    r = p.rng
    p.gradient(0, 120, (0.05, 0.03, 0.10), (0.32, 0.10, 0.12))
    p.glow(255, 112, 95, (1.0, 0.4, 0.15), 0.38)
    p.gradient(120, 180, (0.09, 0.05, 0.07), (0.01, 0.01, 0.02))
    for cx, w, h in ((178, 30, 14), (210, 20, 9), (250, 34, 16)):
        p.rect(cx, 122 - h, cx + w, 122, (0.04, 0.03, 0.05))
    for _ in range(30):
        ex = r.randrange(150, 318)
        ey = r.randrange(98, 128)
        p.glow(ex + 1, ey, 4, (1.0, 0.5, 0.1), 0.7)
        p.put(ex, ey, (1.0, 0.9, 0.3))
        p.put(ex + 3, ey, (1.0, 0.9, 0.3))
    cx, by, h = 62, 178, 140
    dark = (0.02, 0.02, 0.03)
    hip = by - 0.45 * h
    p.line(cx, hip, cx - 0.12 * h, by, 0.09 * h, dark)
    p.line(cx, hip, cx + 0.15 * h, by, 0.09 * h, dark)
    p.line(cx, by - 0.85 * h, cx, hip, 0.20 * h, dark)
    p.rect(cx - 0.17 * h, by - 0.83 * h, cx - 0.05 * h, by - 0.50 * h, dark)
    p.disc(cx + 0.02 * h, by - 0.93 * h, 0.085 * h, dark)
    p.rect(cx - 0.07 * h, by - 1.02 * h, cx + 0.11 * h, by - 0.96 * h, dark)
    mx, my = cx + 0.66 * h, by - 0.75 * h
    p.line(cx - 0.06 * h, by - 0.70 * h, mx, my, 0.05 * h, dark)
    p.line(cx + 0.03 * h, by - 0.82 * h, cx + 0.30 * h, by - 0.72 * h, 0.07 * h, dark)
    p.line(cx + 0.05 * h, by - 0.77 * h, cx + 0.48 * h, by - 0.74 * h, 0.06 * h, dark)
    rim = (0.95, 0.5, 0.3)
    p.line(cx + 0.10 * h, by - 0.85 * h, cx + 0.10 * h, by - 0.47 * h, 1.2, rim, 0.55)
    p.put(cx + 0.10 * h, by - 0.96 * h, rim, 0.7)
    p.glow(mx, my, 38, (1.0, 0.85, 0.4), 1.0)
    p.disc(mx, my, 5, (1.0, 1.0, 0.85))
    for ang in range(0, 360, 45):
        a = radians(ang)
        p.line(mx, my, mx + cos(a) * 17, my + sin(a) * 17, 1.4, (1.0, 0.9, 0.5), 0.85)
    p.line(mx, my, 318, my - 14, 1.4, (1.0, 0.92, 0.55), 0.9)
    for _ in range(14):
        sx = mx + r.randrange(-12, 40)
        sy = my + r.randrange(-26, 26)
        p.put(sx, sy, (1.0, 0.8, 0.3))
        p.put(sx + 1, sy, (1.0, 0.6, 0.2), 0.7)


def scene_title(p):
    r = p.rng
    p.gradient(0, 180, (0.0, 0.0, 0.02), (0.22, 0.03, 0.04))
    p.glow(160, 100, 150, (0.95, 0.22, 0.1), 0.6)
    x = -5
    while x < 320:
        w = r.randrange(14, 30)
        h = r.randrange(10, 46)
        p.rect(x, 180 - h, x + w, 180, (0.02, 0.01, 0.02))
        x += w + r.randrange(0, 4)
    for _ in range(50):
        p.put(r.randrange(320), r.randrange(0, 110), (1, 0.8, 0.6), r.uniform(0.1, 0.5))


INTRO_SCENES = {"city": scene_city, "dead": scene_dead, "horde": scene_horde, "hero": scene_hero,
                "title": scene_title}


class Sfx:
    RATE = 22050

    def __init__(self, base):
        self.base = base
        self.sounds = {}
        self.pools = {}
        self.pool_idx = {}
        self.music = None
        self.tmp = tempfile.mkdtemp(prefix="panda_fps_")
        atexit.register(shutil.rmtree, self.tmp, True)
        try:
            self.build()
        except Exception as exc:
            print("[audio] disabled:", exc)

    def _write(self, name, samples, rate):
        peak = max(1e-6, max(abs(s) for s in samples))
        gain = 0.92 / peak if peak > 0.92 else 1.0
        n = len(samples)
        fade = min(80, n // 4)
        data = array.array("h")
        for i, s in enumerate(samples):
            if i >= n - fade:
                s *= (n - i) / fade
            data.append(int(clamp(s * gain, -1.0, 1.0) * 32767))
        if sys.byteorder == "big":
            data.byteswap()
        path = os.path.join(self.tmp, name + ".wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(data.tobytes())
        return Filename.fromOsSpecific(path)

    def _make(self, name, dur, fn, copies=1):
        n = int(dur * self.RATE)
        fname = self._write(name, [fn(i / self.RATE) for i in range(n)], self.RATE)
        pool = [self.base.loader.loadSfx(fname) for _ in range(copies)]
        self.pools[name] = pool
        self.pool_idx[name] = 0
        self.sounds[name] = pool[0]

    def build(self):
        rng = random.Random(7)
        noise = lambda: rng.uniform(-1, 1)
        tau = 2 * pi
        self._make("shot", 0.35, lambda t: (noise() * exp(-t * 24) * 0.9 +
                   sin(tau * 140 * exp(-t * 9) * t) * exp(-t * 14) * 0.9), copies=4)
        self._make("hit", 0.12, lambda t: sin(tau * 900 * t) * exp(-t * 60) * 0.7 +
                   noise() * exp(-t * 80) * 0.3, copies=3)
        self._make("headshot", 0.22, lambda t: (sin(tau * 1500 * t) + 0.5 * sin(tau * 2250 * t))
                   * exp(-t * 32) * 0.6)
        self._make("kill", 0.4, lambda t: noise() * exp(-t * 10) * 0.5 +
                   sin(tau * 200 * exp(-t * 3) * t) * exp(-t * 6) * 0.8)
        self._make("hurt", 0.3, lambda t: sin(tau * 70 * t) * exp(-t * 10) * 0.9 +
                   noise() * exp(-t * 30) * 0.4)
        self._make("reload", 0.75, lambda t: (noise() * exp(-abs(t - 0.05) * 140) * 0.7 if t < 0.2 else 0) +
                   (noise() * exp(-(t - 0.55) * 120) * 0.8 + sin(tau * 90 * t) * exp(-(t - 0.55) * 40) * 0.6
                    if t >= 0.55 else 0))
        self._make("empty", 0.08, lambda t: noise() * exp(-t * 90) * 0.6)
        self._make("pickup", 0.3, lambda t: sin(tau * (660, 880, 1320)[min(2, int(t / 0.07))] * t)
                   * exp(-(t % 0.07) * 18) * 0.6)
        self._make("step", 0.12, lambda t: noise() * exp(-t * 50) * 0.35 +
                   sin(tau * 60 * t) * exp(-t * 40) * 0.6, copies=2)
        self._make("land", 0.22, lambda t: sin(tau * 50 * t) * exp(-t * 16) * 0.9 +
                   noise() * exp(-t * 40) * 0.4)
        self._make("wave", 1.0, lambda t: (sin(tau * 110 * t) + 0.5 * sin(tau * 220 * t) +
                   0.3 * sin(tau * 330 * t)) * min(1, t * 12) * exp(-t * 2.2) * 0.5)
        self._make("click", 0.05, lambda t: sin(tau * 1800 * t) * exp(-t * 90) * 0.5)
        self._make("hover", 0.04, lambda t: sin(tau * 1200 * t) * exp(-t * 110) * 0.25)
        self._make("boom", 0.9, lambda t: noise() * exp(-t * 5) * 0.8 +
                   sin(tau * 55 * exp(-t * 2) * t) * exp(-t * 4) * 1.0)
        self._make("spit", 0.25, lambda t: noise() * exp(-t * 14) * 0.4 +
                   sin(tau * (500 - 900 * t) * t) * exp(-t * 12) * 0.5)
        self._make("buy", 0.3, lambda t: sin(tau * (1040 if t < 0.1 else 1560) * t) *
                   exp(-(t % 0.1) * 14) * 0.5)
        self._make("deny", 0.2, lambda t: sin(tau * 140 * t) * exp(-t * 10) * 0.7 *
                   (1 if int(t * 20) % 2 == 0 else 0.4))

        rate = 16000
        notes = [220.0, 261.63, 329.63, 261.63, 220.0, 261.63, 392.0, 329.63] * 2
        samples = []
        for i in range(8 * rate):
            t = i / rate
            pad = (0.30 * sin(tau * 55 * t) + 0.20 * sin(tau * 82.5 * t) +
                   0.15 * sin(tau * 110 * t)) * (0.75 + 0.25 * sin(tau * t / 4))
            beat = t % 0.5
            pulse = sin(tau * 55 * beat) * exp(-beat * 9) * 0.45
            k = int(t / 0.5) % 16
            arp = sin(tau * notes[k] * beat) * exp(-beat * 6) * 0.12
            samples.append((pad + pulse + arp) * 0.5)
        fname = self._write("music", samples, rate)
        self.music = self.base.loader.loadMusic(fname)
        self.music.setLoop(True)
        self.music.play()

    def get(self, name):
        return self.sounds.get(name)

    def play(self, name, volume=1.0, rate=1.0):
        pool = self.pools.get(name)
        if not pool:
            return
        i = self.pool_idx[name]
        self.pool_idx[name] = (i + 1) % len(pool)
        snd = pool[i]
        snd.setVolume(volume)
        snd.setPlayRate(rate)
        snd.play()

    def set_volumes(self, sfx, music):
        try:
            self.base.sfxManagerList[0].setVolume(sfx)
            if self.base.musicManager:
                self.base.musicManager.setVolume(music)
        except Exception:
            pass


class Particle:
    __slots__ = ("node", "vel", "life", "max_life", "size", "grav")

    def __init__(self, node):
        self.node = node
        self.vel = Vec3(0, 0, 0)
        self.life = self.max_life = 1.0
        self.size = 0.05
        self.grav = 10.0


class Particles:
    def __init__(self, game, count=240):
        self.game = game
        self.free = []
        self.live = []
        for _ in range(count):
            n = make_box(1, 1, 1, (1, 1, 1, 1))
            n.reparentTo(game.render)
            n.setLightOff()
            n.setShaderOff()
            n.hide()
            self.free.append(Particle(n))

    def burst(self, pos, count, color, speed=4.0, size=0.07, life=0.5, gravity=12.0, direction=None):
        count = int(count * self.game.particle_scale)
        for _ in range(count):
            if not self.free:
                return
            p = self.free.pop()
            v = Vec3(random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-0.1, 1.2))
            if v.lengthSquared() < 1e-6:
                v = Vec3(0, 0, 1)
            v.normalize()
            v *= speed * random.uniform(0.25, 1.0)
            if direction is not None:
                v += direction * speed * 0.7
            p.vel = v
            p.life = p.max_life = life * random.uniform(0.6, 1.25)
            p.size = size * random.uniform(0.6, 1.5)
            p.grav = gravity
            p.node.setPos(pos)
            p.node.setScale(p.size)
            p.node.setColorScale(*color)
            p.node.show()
            self.live.append(p)

    def clear(self):
        for p in self.live:
            p.node.hide()
            self.free.append(p)
        self.live = []

    def update(self, dt):
        if not self.live:
            return
        keep = []
        for p in self.live:
            p.life -= dt
            if p.life <= 0:
                p.node.hide()
                self.free.append(p)
                continue
            p.vel.z -= p.grav * dt
            pos = p.node.getPos() + p.vel * dt
            if pos.z < 0.02:
                pos.z = 0.02
                p.vel.z *= -0.35
                p.vel.x *= 0.6
                p.vel.y *= 0.6
            p.node.setPos(pos)
            p.node.setScale(p.size * (p.life / p.max_life) ** 0.6)
            keep.append(p)
        self.live = keep


class Tracers:
    LIFE = 0.07

    def __init__(self, game, count=8):
        self.items = []
        self.idx = 0
        for _ in range(count):
            n = make_box(1, 1, 1, (1.0, 0.85, 0.45, 1))
            n.reparentTo(game.render)
            n.setLightOff()
            n.setShaderOff()
            n.hide()
            self.items.append([n, 0.0, 1.0])

    def fire(self, a, b):
        length = (b - a).length()
        if length < 0.2:
            return
        it = self.items[self.idx]
        self.idx = (self.idx + 1) % len(self.items)
        it[1] = self.LIFE
        it[2] = length
        n = it[0]
        mid = (a + b) * 0.5
        n.setPos(mid)
        n.lookAt(b.x, b.y, b.z)
        n.setScale(0.025, length, 0.025)
        n.show()

    def update(self, dt):
        for it in self.items:
            if it[1] > 0:
                it[1] -= dt
                if it[1] <= 0:
                    it[0].hide()
                else:
                    k = it[1] / self.LIFE
                    it[0].setScale(0.025 * k, it[2], 0.025 * k)


def shade(c, f):
    return (c[0] * f, c[1] * f, c[2] * f, c[3])


class Enemy:
    def __init__(self, game, kind, pos, diff):
        t = ENEMY_TYPES[kind]
        self.game = game
        self.kind = kind
        self.t = t
        self.scale = t["scale"]
        wave_scale = min(2.5, 1.0 + 0.07 * max(0, game.wave - 1))
        self.max_hp = t["hp"] * diff["hp"] * wave_scale
        self.hp = self.max_hp
        self.speed = t["speed"] * diff["speed"] * random.uniform(0.92, 1.08)
        self.damage = t["dmg"] * diff["dmg"]
        self.armor = t.get("armor", 0.0)
        self.radius = 0.45 * self.scale + 0.05
        self.state = "spawn"
        self.timer = 0.0
        self.phase = random.uniform(0, 6.28)
        self.heading = random.uniform(0, 360)
        self.flash = 0.0
        self.dying = False
        self.dead_t = 0.0
        self.fall_dir = 1
        self.exploded = False
        self.avoid_dir = None
        self.avoid_t = 0.0
        self.steer_cd = random.uniform(0, 0.1)
        self.arm_pitch = 0.0
        self.body_pitch = 0.0
        self.shoot_cd = random.uniform(0.8, 2.0)
        self.strafe = random.choice((-1, 1))
        self.strafe_t = random.uniform(1.5, 3.0)

        col, skin = t["color"], t["skin"]
        root = game.render.attachNewNode("enemy")
        root.setScale(self.scale)
        root.setH(self.heading)
        self.root = root
        body = root.attachNewNode("body")
        self.body = body

        def part(parent, size, p, color):
            b = make_box(size[0], size[1], size[2], color)
            b.reparentTo(parent)
            b.setPos(*p)
            return b

        part(body, (0.8, 0.45, 0.8), (0, 0, 1.3), col)
        part(body, (0.9, 0.5, 0.16), (0, 0, 1.64), shade(col, 0.7))
        part(body, (0.45, 0.45, 0.45), (0, 0, 1.97), skin)
        for ex in (-0.1, 0.1):
            eye = part(body, (0.1, 0.05, 0.08), (ex, 0.23, 2.0), (1.0, 0.9, 0.15, 1))
            eye.setLightOff()
        self.arms = []
        for sx in (-1, 1):
            pivot = body.attachNewNode("arm")
            pivot.setPos(sx * 0.56, 0, 1.62)
            part(pivot, (0.2, 0.2, 0.7), (0, 0, -0.32), shade(col, 0.85))
            part(pivot, (0.23, 0.23, 0.23), (0, 0, -0.75), skin)
            self.arms.append(pivot)
        self.legs = []
        for sx in (-1, 1):
            pivot = root.attachNewNode("leg")
            pivot.setPos(sx * 0.2, 0, 0.9)
            part(pivot, (0.3, 0.3, 0.9), (0, 0, -0.45), shade(col, 0.4))
            self.legs.append(pivot)
        self.decorate(part, body)

        self.bar = root.attachNewNode("hpbar")
        self.bar.setPos(0, 0, 2.7)
        self.bar.setBillboardPointEye()
        self.bar.setLightOff()
        self.bar.setShaderOff()
        self.bar.setTwoSided(True)
        self.bar.setDepthWrite(False)
        self.bar.setTransparency(TransparencyAttrib.M_alpha)
        cm = CardMaker("bg")
        cm.setFrame(-0.5, 0.5, -0.05, 0.05)
        bg = self.bar.attachNewNode(cm.generate())
        bg.setColor(0, 0, 0, 0.7)
        bg.setBin("fixed", 20)
        cm2 = CardMaker("fill")
        cm2.setFrame(0, 1, -0.035, 0.035)
        self.fill = self.bar.attachNewNode(cm2.generate())
        self.fill.setPos(-0.5, 0, 0)
        self.fill.setColor(0.9, 0.2, 0.2, 1)
        self.fill.setBin("fixed", 21)
        self.bar.hide()

        root.setPos(pos.x, pos.y, -2.6 * self.scale)

    def decorate(self, part, body):
        k = self.kind
        if k == "armored":
            steel = (0.62, 0.65, 0.70, 1)
            part(body, (0.88, 0.1, 0.7), (0, 0.28, 1.3), steel)
            for sx in (-1, 1):
                part(body, (0.34, 0.36, 0.14), (sx * 0.58, 0, 1.74), steel)
            part(body, (0.52, 0.52, 0.2), (0, 0, 2.17), steel)
            part(body, (0.46, 0.06, 0.1), (0, 0.27, 1.99), (0.05, 0.05, 0.06, 1))
        elif k == "spitter":
            sac = part(body, (0.5, 0.3, 0.55), (0, -0.32, 1.4), (0.35, 0.95, 0.2, 1))
            sac.setLightOff()
            part(body, (0.24, 0.1, 0.14), (0, 0.24, 1.86), (0.15, 0.4, 0.1, 1))
        elif k == "exploder":
            belly = part(body, (0.72, 0.42, 0.5), (0, 0.0, 1.22), (1.0, 0.65, 0.12, 1))
            belly.setLightOff()
            for x in (-0.25, 0.0, 0.25):
                part(body, (0.1, 0.1, 0.5), (x, 0.27, 1.3), (0.85, 0.1, 0.1, 1))
        elif k == "titan":
            for sx in (-1, 1):
                part(body, (0.2, 0.2, 0.6), (sx * 0.62, 0, 2.0), (0.35, 0.3, 0.3, 1))
                part(body, (0.1, 0.1, 0.4), (sx * 0.2, 0, 2.35), (0.85, 0.8, 0.7, 1))
            core = part(body, (0.3, 0.1, 0.3), (0, 0.25, 1.35), (1.0, 0.3, 0.1, 1))
            core.setLightOff()

    def hit_spheres(self):
        p = self.root.getPos()
        s = self.scale
        return (
            (Vec3(p.x, p.y, p.z + 1.3 * s), 0.58 * s, 1.0, "body"),
            (Vec3(p.x, p.y, p.z + 1.97 * s), 0.34 * s, 1.0, "head"),
            (Vec3(p.x, p.y, p.z + 0.45 * s), 0.42 * s, 0.7, "legs"),
        )

    def damage_by(self, amount, part="body"):
        if part != "head" and self.armor > 0:
            amount *= (1.0 - self.armor)
        self.hp -= amount
        self.flash = 0.1
        self.root.setColorScale(2.2, 1.6, 1.6, 1)
        self.bar.show()
        self.fill.setSx(max(0.001, self.hp / self.max_hp))
        return self.hp <= 0

    def die(self):
        self.dying = True
        self.dead_t = 0.0
        self.bar.hide()
        self.root.setColorScale(0.6, 0.55, 0.55, 1)
        self.fall_dir = random.choice((-1, 1))

    def update_dying(self, dt):
        self.dead_t += dt
        k = smoothstep(self.dead_t / 0.45)
        self.root.setP(85 * k)
        self.root.setR(self.fall_dir * 10 * k)
        for leg in self.legs:
            leg.setP(0)
        if self.dead_t > 2.0:
            self.root.setZ(-(self.dead_t - 2.0) * 0.9)
        return self.dead_t < 4.0

    def steer(self, d, pos, dt):
        g = self.game
        self.avoid_t -= dt
        self.steer_cd -= dt
        if self.avoid_t > 0 and self.avoid_dir is not None:
            return self.avoid_dir
        if self.steer_cd <= 0:
            self.steer_cd = 0.12
            ahead = 1.2 + self.radius
            if g.point_blocked(pos.x + d.x * ahead, pos.y + d.y * ahead, self.radius):
                angles = [40, -40, 80, -80, 125, -125]
                if random.random() < 0.5:
                    angles = [-a for a in angles]
                for ang in angles:
                    a = radians(ang)
                    c, s = cos(a), sin(a)
                    d2 = Vec2(d.x * c - d.y * s, d.x * s + d.y * c)
                    if not g.point_blocked(pos.x + d2.x * ahead, pos.y + d2.y * ahead, self.radius):
                        self.avoid_dir = d2
                        self.avoid_t = 0.45
                        return d2
        return d

    def update(self, dt):
        g = self.game
        if self.flash > 0:
            self.flash -= dt
            if self.flash <= 0 and not self.dying and self.state != "fuse":
                self.root.clearColorScale()
        if self.dying:
            return self.update_dying(dt)

        self.timer += dt
        pos = self.root.getPos()
        if self.state == "spawn":
            k = min(1.0, self.timer / SPAWN_TIME)
            self.root.setZ(-2.6 * self.scale * (1 - k) ** 2)
            if k >= 1.0:
                self.state = "chase"
                self.timer = 0.0
            return True

        pp = g.player_pos
        dx, dy = pp.x - pos.x, pp.y - pos.y
        dist = sqrt(dx * dx + dy * dy)
        d = Vec2(dx / dist, dy / dist) if dist > 1e-3 else Vec2(0, 0)
        if dist > 1e-3:
            target = degrees(atan2(-dx, dy))
            diff = (target - self.heading + 180) % 360 - 180
            turn = self.t["turn"] * dt
            self.heading += clamp(diff, -turn, turn)
            self.root.setH(self.heading)

        walking = False
        arm_t, body_t = 0.0, -6.0
        move = None
        speed_mult = 1.0
        beh = self.t["behavior"]
        st = self.state

        if beh == "ranged":
            self.shoot_cd -= dt
            self.strafe_t -= dt
            if self.strafe_t <= 0:
                self.strafe = -self.strafe
                self.strafe_t = random.uniform(1.5, 3.0)
            if st == "chase":
                if dist > 16:
                    move = self.steer(d, pos, dt)
                elif dist < 8:
                    move = Vec2(-d.x, -d.y)
                    speed_mult = 0.8
                else:
                    move = Vec2(-d.y * self.strafe, d.x * self.strafe)
                    speed_mult = 0.5
                if self.shoot_cd <= 0 and dist < 24 and g.player_alive:
                    self.state = "windup"
                    self.timer = 0.0
            elif st == "windup":
                k = min(1.0, self.timer / self.t["windup"])
                arm_t, body_t = 115.0 * k, 14.0 * k
                if self.timer >= self.t["windup"]:
                    g.spit(self, pos, dist)
                    self.state = "recover"
                    self.timer = 0.0
                    self.arm_pitch = 30.0
                    self.shoot_cd = random.uniform(1.8, 2.8)
            elif st == "recover":
                arm_t, body_t = 10.0, -16.0
                if self.timer > 0.5:
                    self.state = "chase"
                    self.timer = 0.0
        elif beh == "explode":
            if st == "chase":
                if dist < 2.6 and g.player_alive:
                    self.state = "fuse"
                    self.timer = 0.0
                    g.sfx.play("click", 0.9, 0.5)
                else:
                    move = self.steer(d, pos, dt)
            elif st == "fuse":
                move = d
                speed_mult = 0.5
                blink = 0.5 + 0.5 * sin(self.timer * 26)
                self.root.setColorScale(1.0 + 1.6 * blink, 1.0 + 0.5 * blink, 1.0, 1)
                arm_t = 100.0
                if self.timer >= self.t["windup"]:
                    g.detonate(self)
                    return True
        else:
            if st == "chase":
                if dist < self.t["reach"] * 0.8 and g.player_alive and pp.z < 1.6:
                    self.state = "windup"
                    self.timer = 0.0
                else:
                    move = self.steer(d, pos, dt)
            elif st == "windup":
                k = min(1.0, self.timer / self.t["windup"])
                arm_t, body_t = 115.0 * k, 12.0 * k
                if self.timer >= self.t["windup"]:
                    if dist < self.t["reach"] + 0.4 and g.player_alive and pp.z < 1.7:
                        g.hurt_player(self.damage)
                    pos.x += d.x * 0.45
                    pos.y += d.y * 0.45
                    self.state = "recover"
                    self.timer = 0.0
                    self.arm_pitch = 30.0
            elif st == "recover":
                arm_t, body_t = 10.0, -16.0
                if self.timer > 0.55:
                    self.state = "chase"
                    self.timer = 0.0

        if move is not None:
            ml = move.length()
            if ml > 1e-4:
                pos.x += move.x / ml * self.speed * speed_mult * dt
                pos.y += move.y / ml * self.speed * speed_mult * dt
                walking = True

        r2 = (self.radius * 2) ** 2
        for o in g.enemies:
            if o is not self and o.state != "spawn":
                op = o.root.getPos()
                ox, oy = pos.x - op.x, pos.y - op.y
                d2 = ox * ox + oy * oy
                if 1e-6 < d2 < r2:
                    dd = sqrt(d2)
                    push = (self.radius * 2 - dd) * 0.5
                    pos.x += ox / dd * push
                    pos.y += oy / dd * push
        resolve_circle_boxes(pos, self.radius, g.boxes, 0.0)
        self.root.setPos(pos.x, pos.y, 0)

        swinging = walking and self.state == "chase"
        if walking:
            self.phase += dt * self.speed * speed_mult * 3.0
            swing = sin(self.phase) * 38
            self.legs[0].setP(swing)
            self.legs[1].setP(-swing)
            if swinging:
                arm_t = -swing * 0.6
            self.body.setZ(abs(sin(self.phase)) * 0.07)
        else:
            for leg in self.legs:
                leg.setP(leg.getP() * 0.8)
            self.body.setZ(self.body.getZ() * 0.8)
        k = min(1.0, 16 * dt)
        self.arm_pitch += (arm_t - self.arm_pitch) * k
        self.body_pitch += (body_t - self.body_pitch) * k
        if swinging:
            self.arms[0].setP(self.arm_pitch)
            self.arms[1].setP(-self.arm_pitch)
        else:
            self.arms[0].setP(self.arm_pitch)
            self.arms[1].setP(self.arm_pitch)
        self.body.setP(self.body_pitch)
        return True


class Projectiles:

    def __init__(self, game, count=14):
        self.game = game
        self.items = []
        for _ in range(count):
            n = make_box(0.28, 0.28, 0.28, (0.45, 1.0, 0.2, 1))
            n.reparentTo(game.render)
            n.setLightOff()
            n.setShaderOff()
            n.hide()
            self.items.append(dict(node=n, vel=Vec3(0, 0, 0), life=0.0, dmg=0.0))

    def spawn(self, pos, vel, dmg):
        for it in self.items:
            if it["life"] <= 0:
                it["life"] = 4.0
                it["vel"] = vel
                it["dmg"] = dmg
                it["node"].setPos(pos)
                it["node"].show()
                return

    def clear(self):
        for it in self.items:
            it["life"] = 0.0
            it["node"].hide()

    def update(self, dt):
        g = self.game
        for it in self.items:
            if it["life"] <= 0:
                continue
            it["life"] -= dt
            n = it["node"]
            p = n.getPos() + it["vel"] * dt
            n.setPos(p)
            n.setH(n.getH() + 300 * dt)
            hit = p.z < 0.05
            if not hit:
                for x0, x1, y0, y1, h in g.boxes:
                    if x0 <= p.x <= x1 and y0 <= p.y <= y1 and p.z <= h:
                        hit = True
                        break
            if not hit and g.player_alive:
                pp = g.player_pos
                if ((p.x - pp.x) ** 2 + (p.y - pp.y) ** 2 < 0.55 ** 2
                        and pp.z - 0.1 <= p.z <= pp.z + 1.9):
                    g.hurt_player(it["dmg"])
                    hit = True
            if hit or it["life"] <= 0:
                if hit:
                    g.particles.burst(p, 8, (0.4, 1.0, 0.2, 1), speed=3, size=0.08, life=0.5, gravity=8)
                it["life"] = 0.0
                n.hide()


class Bar2D:
    def __init__(self, parent, x, z, w, h, color):
        cm = CardMaker("bar")
        cm.setFrame(0, 1, 0, 1)
        self.w, self.h = w, h
        self.root = parent.attachNewNode("bar")
        self.root.setPos(x, 0, z)
        self.root.setTransparency(TransparencyAttrib.M_alpha)
        self.bg = self.root.attachNewNode(cm.generate())
        self.bg.setPos(-0.006, 0, -0.006)
        self.bg.setScale(w + 0.012, 1, h + 0.012)
        self.bg.setColor(0, 0, 0, 0.55)
        self.fill = self.root.attachNewNode(cm.generate())
        self.fill.setScale(w, 1, h)
        self.fill.setColor(*color)

    def set(self, ratio, color=None):
        self.fill.setScale(max(0.0001, self.w * clamp(ratio, 0, 1)), 1, self.h)
        if color:
            self.fill.setColor(*color)


BTN_COLORS = ((0.12, 0.14, 0.22, 0.92), (0.35, 0.50, 0.90, 1), (0.22, 0.28, 0.50, 1), (0.10, 0.10, 0.10, 0.5))
TAB_SEL = ((0.30, 0.42, 0.80, 1), (0.35, 0.50, 0.90, 1), (0.35, 0.45, 0.85, 1), (0.1, 0.1, 0.1, 0.5))


class FPSGame(ShowBase):
    def __init__(self):
        super().__init__()
        props = WindowProperties()
        props.setIconFilename("Assets/logo_fixed.png")
        self.win.requestProperties(props)
        self.cfg, self.profile = load_data()
        atexit.register(lambda: save_data(self.cfg, self.profile))
        self.cur = self.profile["equipped"]
        self.ammo = {}
        self.loadout = []
        self.vm = None
        self.scoped = False
        self.shop_weapon = self.cur
        self.shop_skin = "default"
        self.shop_spin = 0.0
        self.shop_return = "main"
        self.settings_return = "main"
        self.sky = None
        self.world_root = None
        self.map_lamp_nps = []
        self.map_loaded = -1
        self.map = MAPS[0]
        self.tex_cache = {}
        self.disableMouse()
        self.setBackgroundColor(HORIZON[0], HORIZON[1], HORIZON[2], 1)
        self.camLens.setNearFar(0.1, 400)
        self.render.setShaderAuto()

        self.sfx = Sfx(self)
        self.boxes = []
        self.enemies = []
        self.corpses = []
        self.pickups = []
        self.particle_scale = 1.0

        self.build_lighting()
        self.load_map(self.cfg["last_map"])
        self.build_gun()
        self.particles = Particles(self)
        self.tracers = Tracers(self)
        self.projectiles = Projectiles(self)
        self.build_hud()
        self.build_menus()
        self.setup_filters()
        self.setup_input()

        self.mode = "menu"
        self.screen = None
        self.set_hud_visible(False)
        self.menu_angle = 0.0
        self.mouse_skip = 0
        self.mdx = self.mdy = 0.0
        self.reset_game()
        self.apply_settings()
        self.show_screen("main")
        if self.cfg["show_intro"]:
            self.intro_start()
        self.taskMgr.add(self.update, "update")

    def add_block(self, cx, cy, sx, sy, h, color, tex=None, uv=None):
        b = make_box(sx, sy, h, color, uv)
        if tex:
            b.setTexture(tex)
        b.reparentTo(self.world_root)
        b.setPos(cx, cy, h / 2)

    def build_lighting(self):
        self.fog = Fog("fog")
        self.fog.setColor(*HORIZON)
        self.fog.setExpDensity(0.016)
        self.render.setFog(self.fog)
        self.ambient = AmbientLight("ambient")
        self.render.setLight(self.render.attachNewNode(self.ambient))
        self.sun = DirectionalLight("sunlight")
        self.sun_np = self.render.attachNewNode(self.sun)
        self.sun_np.setPos(28, -28, 48)
        self.sun_np.lookAt(0, 0, 0)
        lens = self.sun.getLens()
        lens.setFilmSize(82, 82)
        lens.setNearFar(10, 140)
        self.render.setLight(self.sun_np)
        self.muzzle_light = PointLight("muzzle")
        self.muzzle_light.setColor(Vec4(0, 0, 0, 1))
        self.muzzle_light.setAttenuation(Vec3(1, 0.1, 0.05))
        self.muzzle_light_np = self.render.attachNewNode(self.muzzle_light)
        self.render.setLight(self.muzzle_light_np)

    def build_sky(self):
        M = self.map
        if self.sky is not None:
            self.sky.removeNode()
        self.sky = self.render.attachNewNode("sky")
        fmt = GeomVertexFormat.get_v3c4()
        vdata = GeomVertexData("dome", fmt, Geom.UH_static)
        vw = GeomVertexWriter(vdata, "vertex")
        cw = GeomVertexWriter(vdata, "color")
        R, rings, segs = 300.0, 14, 28
        hor, zen = M["horizon"], M["zenith"]
        for i in range(rings + 1):
            el = radians(-12 + 102 * i / rings)
            z, rr = R * sin(el), R * cos(el)
            t = clamp(sin(el), 0, 1) ** 0.55
            col = tuple(hor[k] * (1 - t) + zen[k] * t for k in range(3))
            for j in range(segs + 1):
                a = 2 * pi * j / segs
                vw.addData3(rr * cos(a), rr * sin(a), z)
                cw.addData4(col[0], col[1], col[2], 1)
        tris = GeomTriangles(Geom.UH_static)
        for i in range(rings):
            for j in range(segs):
                a = i * (segs + 1) + j
                b, c = a + 1, a + segs + 1
                d = c + 1
                tris.addVertices(a, b, d)
                tris.addVertices(a, d, c)
        geom = Geom(vdata)
        geom.addPrimitive(tris)
        node = GeomNode("dome")
        node.addGeom(geom)
        dome = self.sky.attachNewNode(node)
        dome.setTwoSided(True)

        if M["stars"]:
            rng = random.Random(11)
            sdata = GeomVertexData("stars", fmt, Geom.UH_static)
            sw = GeomVertexWriter(sdata, "vertex")
            sc = GeomVertexWriter(sdata, "color")
            n_stars = 420
            for _ in range(n_stars):
                a = rng.uniform(0, 2 * pi)
                el = asin_safe(rng.uniform(0.08, 1.0))
                sw.addData3(280 * cos(el) * cos(a), 280 * cos(el) * sin(a), 280 * sin(el))
                bb = rng.uniform(0.4, 1.0)
                sc.addData4(bb, bb, min(1, bb + 0.15), 1)
            pts = GeomPoints(Geom.UH_static)
            pts.addConsecutiveVertices(0, n_stars)
            pts.closePrimitive()
            sg = Geom(sdata)
            sg.addPrimitive(pts)
            snode = GeomNode("stars")
            snode.addGeom(sg)
            stars = self.sky.attachNewNode(snode)
            stars.setRenderModeThickness(2)

        cm = CardMaker("disc")
        cm.setFrame(-1, 1, -1, 1)
        disc = self.sky.attachNewNode(cm.generate())
        disc.setTexture(self.tex_rgba("disc_%d" % self.map_loaded, 128, disc_fn(M["disc_color"])))
        disc.setTransparency(TransparencyAttrib.M_alpha)
        disc.setScale(M["disc_size"])
        sp = M["sun_pos"]
        ln = sqrt(sp[0] ** 2 + sp[1] ** 2 + sp[2] ** 2)
        disc.setPos(sp[0] / ln * 250, sp[1] / ln * 250, sp[2] / ln * 250)
        disc.setBillboardPointEye()

        self.sky.setLightOff()
        self.sky.setFogOff()
        self.sky.setShaderOff()
        self.sky.setDepthWrite(False)
        self.sky.setDepthTest(False)
        self.sky.setBin("background", 0)

    def build_gun(self):
        self.gun_root = NodePath("gun_root")
        self.gun_root.setShaderAuto()
        amb = AmbientLight("gun_amb")
        amb.setColor(Vec4(0.65, 0.65, 0.7, 1))
        self.gun_root.setLight(self.gun_root.attachNewNode(amb))
        dl = DirectionalLight("gun_dir")
        dl.setColor(Vec4(0.9, 0.9, 0.95, 1))
        dln = self.gun_root.attachNewNode(dl)
        dln.setHpr(25, -35, 0)
        self.gun_root.setLight(dln)

        self.gun_lens = PerspectiveLens()
        self.gun_lens.setFov(58)
        self.gun_lens.setNearFar(0.02, 10)
        self.gun_lens.setAspectRatio(self.getAspectRatio())
        gcam = Camera("gun_cam")
        gcam.setLens(self.gun_lens)
        gcam.setScene(self.gun_root)
        gcam_np = self.gun_root.attachNewNode(gcam)
        self.gun_dr = self.win.makeDisplayRegion()
        self.gun_dr.setSort(5)
        self.gun_dr.setClearDepthActive(True)
        self.gun_dr.setCamera(gcam_np)
        self.gun_dr.setActive(False)
        self.accept("aspectRatioChanged", lambda: self.gun_lens.setAspectRatio(self.getAspectRatio()))

        self.gun = self.gun_root.attachNewNode("gun")
        self.muzzle_flash = self.gun.attachNewNode("flash")
        self.build_viewmodel(self.cur, self.profile["skin_of"].get(self.cur, "default"))

    def build_hud(self):
        self.hud_items = []

        def txt(parent, pos, scale, align, fg=(1, 1, 1, 1)):
            t = OnscreenText(text="", pos=pos, scale=scale, fg=fg, align=align,
                             mayChange=True, shadow=(0, 0, 0, 0.9), parent=parent)
            self.hud_items.append(t)
            return t

        self.hp_bar = Bar2D(self.a2dBottomLeft, 0.1, 0.1, 0.55, 0.035, (0.2, 0.85, 0.35, 1))
        self.hud_items.append(self.hp_bar.root)
        self.hp_text = txt(self.a2dBottomLeft, (0.1, 0.16), 0.07, TextNode.ALeft)
        self.ammo_text = txt(self.a2dBottomRight, (-0.1, 0.1), 0.12, TextNode.ARight)
        self.reserve_text = txt(self.a2dBottomRight, (-0.1, 0.045), 0.05, TextNode.ARight, (0.8, 0.8, 0.85, 1))
        self.score_text = txt(self.a2dTopRight, (-0.1, -0.11), 0.07, TextNode.ARight)
        self.money_text = txt(self.a2dTopRight, (-0.1, -0.19), 0.06, TextNode.ARight, (0.5, 1.0, 0.5, 1))
        self.combo_text = txt(self.a2dTopRight, (-0.1, -0.27), 0.055, TextNode.ARight, (1, 0.8, 0.3, 1))
        self.weapon_text = txt(self.a2dBottomRight, (-0.1, 0.21), 0.055, TextNode.ARight, (0.8, 0.85, 1.0, 1))
        self.loadout_text = txt(self.a2dBottomCenter, (0, 0.04), 0.045, TextNode.ACenter, (0.8, 0.8, 0.85, 1))
        self.wave_text = txt(self.a2dTopLeft, (0.1, -0.11), 0.07, TextNode.ALeft)
        self.enemy_text = txt(self.a2dTopLeft, (0.1, -0.18), 0.05, TextNode.ALeft, (0.85, 0.85, 0.9, 1))
        self.banner = txt(self.aspect2d, (0, 0.5), 0.13, TextNode.ACenter, (1, 0.9, 0.3, 1))
        self.sub_banner = txt(self.aspect2d, (0, 0.4), 0.06, TextNode.ACenter, (0.9, 0.9, 0.95, 1))

        self.reload_bar = Bar2D(self.aspect2d, -0.1, -0.2, 0.2, 0.012, (1, 1, 1, 0.9))
        self.hud_items.append(self.reload_bar.root)

        cm = CardMaker("xh")
        cm.setFrame(0, 1, 0, 1)
        self.xh_root = self.aspect2d.attachNewNode("crosshair")
        self.xh_root.setTransparency(TransparencyAttrib.M_alpha)
        self.xh_out = [self.xh_root.attachNewNode(cm.generate()) for _ in range(4)]
        self.xh_in = [self.xh_root.attachNewNode(cm.generate()) for _ in range(4)]
        for n in self.xh_out:
            n.setColor(0, 0, 0, 0.6)
        self.hud_items.append(self.xh_root)

        cm2 = CardMaker("hm")
        cm2.setFrame(-0.5, 0.5, -0.5, 0.5)
        self.hitmarker = self.aspect2d.attachNewNode("hitmarker")
        self.hitmarker.setTransparency(TransparencyAttrib.M_alpha)
        for ang in (45, -45):
            c = self.hitmarker.attachNewNode(cm2.generate())
            c.setScale(0.075, 1, 0.006)
            c.setR(ang)
        self.hitmarker.hide()
        self.hit_t = 0.0

        cm3 = CardMaker("ads")
        cm3.setFrame(-0.5, 0.5, -0.5, 0.5)
        self.ads_reticle = self.aspect2d.attachNewNode("ads_reticle")
        self.ads_reticle.setTransparency(TransparencyAttrib.M_alpha)
        self.ads_parts = []
        for (x, z, w, h) in ((0, 0, 0.010, 0.010), (0.03, 0, 0.014, 0.003), (-0.03, 0, 0.014, 0.003),
                             (0, 0.03, 0.003, 0.014), (0, -0.03, 0.003, 0.014)):
            c = self.ads_reticle.attachNewNode(cm3.generate())
            c.setPos(x, 0, z)
            c.setScale(w, 1, h)
            self.ads_parts.append(c)
        self.ads_reticle.hide()
        self.hud_items.append(self.ads_reticle)

        self.scope_node = self.aspect2d.attachNewNode("scope")
        self.scope_node.setTransparency(TransparencyAttrib.M_alpha)
        self.scope_node.setBin("background", 20)
        cms = CardMaker("scope_lens")
        cms.setFrame(-1, 1, -1, 1)
        lens_card = self.scope_node.attachNewNode(cms.generate())
        lens_card.setTexture(make_rgba_texture("scope", 256, scope_fn))
        for x0, x1 in ((-4.0, -0.999), (0.999, 4.0)):
            cmb = CardMaker("scope_bar")
            cmb.setFrame(x0, x1, -1, 1)
            sbar = self.scope_node.attachNewNode(cmb.generate())
            sbar.setColor(0, 0, 0, 1)
        cmc = CardMaker("scope_line")
        cmc.setFrame(-0.5, 0.5, -0.5, 0.5)
        for (lx, lz, lw, lh) in ((0.42, 0, 0.74, 0.004), (-0.42, 0, 0.74, 0.004),
                                 (0, 0.42, 0.004, 0.74), (0, -0.42, 0.004, 0.74)):
            ln = self.scope_node.attachNewNode(cmc.generate())
            ln.setPos(lx, 0, lz)
            ln.setScale(lw, 1, lh)
            ln.setColor(0, 0, 0, 0.95)
        self.scope_node.hide()

        self.vignette = self.make_overlay("vignette", vignette_fn((0, 0, 0), 2.0, 0.8), 5)
        self.hurt_overlay = self.make_overlay("hurt", vignette_fn((0.85, 0.0, 0.0), 1.3, 1.0), 6)
        self.hurt_overlay.setColorScale(1, 1, 1, 0)
        self.hurt_flash = 0.0

    def make_overlay(self, name, fn, sort):
        cm = CardMaker(name)
        cm.setFrame(-1, 1, -1, 1)
        n = self.render2d.attachNewNode(cm.generate())
        n.setTexture(make_rgba_texture(name, 128, fn))
        n.setTransparency(TransparencyAttrib.M_alpha)
        n.setBin("background", sort)
        return n

    def set_hud_visible(self, visible):
        for n in self.hud_items:
            n.show() if visible else n.hide()
        if not visible:
            self.hitmarker.hide()
            self.scope_node.hide()

    @staticmethod
    def set_text(t, s):
        if getattr(t, "_last", None) != s:
            t.setText(s)
            t._last = s

    def set_crosshair_color(self):
        c = CROSSHAIR_COLORS.get(self.cfg["crosshair"], (1, 1, 1))
        for n in self.xh_in + self.ads_parts:
            n.setColor(c[0], c[1], c[2], 1)

    def place_crosshair(self, gap, alpha):
        L, T, pad = 0.022, 0.004, 0.002
        specs = [
            (gap, -T / 2, L, T), (-gap - L, -T / 2, L, T),
            (-T / 2, gap, T, L), (-T / 2, -gap - L, T, L),
        ]
        for i, (x, z, w, h) in enumerate(specs):
            self.xh_in[i].setPos(x, 0, z)
            self.xh_in[i].setScale(w, 1, h)
            self.xh_out[i].setPos(x - pad, 0, z - pad)
            self.xh_out[i].setScale(w + 2 * pad, 1, h + 2 * pad)
        self.xh_root.setColorScale(1, 1, 1, alpha)

    def banner_msg(self, text, sub="", duration=2.0):
        self.banner_text = text
        self.banner_sub = sub
        self.banner_t = duration
        self.banner_dur = duration

    def mk_button(self, parent, text, pos, command, extra=(), width=0.42, size=0.055):
        return DirectButton(
            parent=parent, text=text, text_scale=size, text_fg=(1, 1, 1, 1),
            text_pos=(0, -size * 0.32), frameSize=(-width, width, -size * 0.95, size * 1.1),
            frameColor=BTN_COLORS, relief=DGG.FLAT, pos=(pos[0], 0, pos[1]),
            command=command, extraArgs=list(extra), pressEffect=1,
            rolloverSound=self.sfx.get("hover"), clickSound=self.sfx.get("click"))

    def mk_label(self, parent, text, pos, scale=0.05, align=TextNode.ALeft, fg=(0.9, 0.9, 0.96, 1)):
        return DirectLabel(parent=parent, text=text, text_scale=scale, text_fg=fg,
                           text_align=align, relief=None, pos=(pos[0], 0, pos[1]))

    def build_menus(self):
        self.screens = {}
        self._ui_building = True

        def screen(name):
            f = DirectFrame(parent=self.aspect2d, frameColor=(0, 0, 0, 0), frameSize=(-2, 2, -1, 1))
            f.hide()
            self.screens[name] = f
            return f

        m = screen("main")
        OnscreenText(text="Wave Shooter", pos=(0, 0.52), scale=0.2, fg=(1, 0.85, 0.3, 1),
                     shadow=(0, 0, 0, 1), parent=m, mayChange=False)
        OnscreenText(text="W A V E   S U R V I V A L", pos=(0, 0.40), scale=0.055,
                     fg=(0.85, 0.9, 1, 1), shadow=(0, 0, 0, 1), parent=m, mayChange=False)
        DirectFrame(parent=m, frameColor=(0, 0, 0, 0.5), frameSize=(-0.55, 0.55, -0.86, 0.38), pos=(0, 0, 0))
        self.map_btn = self.mk_button(m, "", (0, 0.26), self.cycle_map, width=0.5, size=0.05)
        self.mk_button(m, "PLAY", (0, 0.10), self.start_game)
        self.mk_button(m, "SHOP", (0, -0.06), self.open_shop, ["main"])
        self.mk_button(m, "SETTINGS", (0, -0.22), self.open_settings, ["main"])
        donate_btn = self.mk_button(m, "DONATE  <3", (0, -0.38), self.show_screen, ["donate"])
        donate_btn["frameColor"] = ((0.55, 0.36, 0.08, 0.95), (0.95, 0.68, 0.18, 1),
                                    (0.78, 0.52, 0.12, 1), (0.1, 0.1, 0.1, 0.5))
        self.mk_button(m, "QUIT", (0, -0.54), sys.exit)
        self.best_text = OnscreenText(text="", pos=(0, -0.7), scale=0.05, fg=(0.8, 0.85, 0.9, 1),
                                      shadow=(0, 0, 0, 1), parent=m, mayChange=True)
        self.map_desc = OnscreenText(text="", pos=(0, -0.94), scale=0.04, fg=(0.85, 0.9, 1, 1),
                                     shadow=(0, 0, 0, 1), parent=m, mayChange=True)
        self.refresh_map_ui()

        p = screen("pause")
        DirectFrame(parent=p, frameColor=(0, 0, 0, 0.55), frameSize=(-2, 2, -1, 1))
        OnscreenText(text="PAUSED", pos=(0, 0.45), scale=0.15, fg=(1, 1, 1, 1),
                     shadow=(0, 0, 0, 1), parent=p, mayChange=False)
        self.mk_button(p, "RESUME", (0, 0.26), self.resume_game)
        self.mk_button(p, "SHOP", (0, 0.10), self.open_shop, ["pause"])
        self.mk_button(p, "SETTINGS", (0, -0.06), self.open_settings, ["pause"])
        self.mk_button(p, "MAIN MENU", (0, -0.22), self.to_main_menu)
        self.mk_button(p, "QUIT", (0, -0.38), sys.exit)

        d = screen("dead")
        DirectFrame(parent=d, frameColor=(0.25, 0, 0, 0.6), frameSize=(-2, 2, -1, 1))
        OnscreenText(text="YOU DIED", pos=(0, 0.5), scale=0.17, fg=(1, 0.25, 0.25, 1),
                     shadow=(0, 0, 0, 1), parent=d, mayChange=False)
        self.dead_stats = OnscreenText(text="", pos=(0, 0.3), scale=0.07, fg=(1, 1, 1, 1),
                                       shadow=(0, 0, 0, 1), parent=d, mayChange=True)
        self.mk_button(d, "PLAY AGAIN", (0, 0.04), self.start_game)
        self.mk_button(d, "SHOP", (0, -0.12), self.open_shop, ["dead"])
        self.mk_button(d, "MAIN MENU", (0, -0.28), self.to_main_menu)

        s = screen("settings")
        DirectFrame(parent=s, frameColor=(0, 0, 0, 0.35), frameSize=(-2, 2, -1, 1))
        DirectFrame(parent=s, frameColor=(0.02, 0.03, 0.06, 0.92), frameSize=(-1.0, 1.0, -0.84, 0.88))
        OnscreenText(text="SETTINGS", pos=(0, 0.76), scale=0.09, fg=(1, 0.85, 0.3, 1),
                     shadow=(0, 0, 0, 1), parent=s, mayChange=False)
        self.refreshers = []
        self.pages = {}
        self.tab_buttons = {}
        tabs = ["Gameplay", "Graphics", "Audio", "Controls"]
        for i, name in enumerate(tabs):
            x = -0.72 + i * 0.48
            self.tab_buttons[name] = self.mk_button(s, name.upper(), (x, 0.63), self.show_tab, [name],
                                                    width=0.21, size=0.045)
            pg = DirectFrame(parent=s, frameColor=(0, 0, 0, 0))
            pg.hide()
            self.pages[name] = pg

        self.build_gameplay_page(self.pages["Gameplay"])
        self.build_graphics_page(self.pages["Graphics"])
        self.build_audio_page(self.pages["Audio"])
        self.build_controls_page(self.pages["Controls"])
        self.mk_button(s, "RESET DEFAULTS", (-0.45, -0.73), self.reset_settings, width=0.38, size=0.045)
        self.mk_button(s, "BACK", (0.45, -0.73), self.close_settings, width=0.38, size=0.045)
        self.show_tab("Gameplay")
        self._ui_building = False
        self.build_shop()
        self.build_donate_screen()

    def row_slider(self, page, y, label, key, lo, hi, fmt):
        self.mk_label(page, label, (-0.9, y - 0.015))
        val = self.mk_label(page, "", (0.92, y - 0.015), align=TextNode.ARight)
        holder = {}

        def on_change():
            if self._ui_building or "s" not in holder:
                return
            self.cfg[key] = type(DEFAULTS[key])(holder["s"]["value"])
            val["text"] = fmt(self.cfg[key])
            self.apply_settings()

        slider = DirectSlider(
            parent=page, pos=(0.35, 0, y), scale=0.36, range=(lo, hi), value=self.cfg[key],
            pageSize=(hi - lo) / 10.0, frameColor=(0.15, 0.17, 0.25, 1), relief=DGG.FLAT,
            frameSize=(-1, 1, -0.05, 0.05), thumb_frameColor=(0.55, 0.72, 1, 1),
            thumb_relief=DGG.FLAT, thumb_frameSize=(-0.06, 0.06, -0.14, 0.14),
            command=on_change)
        holder["s"] = slider

        def refresh():
            val["text"] = fmt(self.cfg[key])
            slider["value"] = self.cfg[key]

        self.refreshers.append(refresh)
        refresh()

    def row_cycle(self, page, y, label, key, options):
        self.mk_label(page, label, (-0.9, y - 0.015))
        btn = self.mk_button(page, "", (0.35, y), None, width=0.36, size=0.046)

        def show():
            v = self.cfg[key]
            btn["text"] = ("ON" if v else "OFF") if isinstance(v, bool) else str(v)

        def click():
            i = options.index(self.cfg[key]) if self.cfg[key] in options else -1
            self.cfg[key] = options[(i + 1) % len(options)]
            show()
            self.apply_settings()

        btn["command"] = click
        self.refreshers.append(show)
        show()

    def row_toggle(self, page, y, label, key):
        self.row_cycle(page, y, label, key, [True, False])

    def build_gameplay_page(self, p):
        y, dy = 0.47, -0.085
        rows = [
            ("slider", "Mouse sensitivity", "sensitivity", 0.2, 3.0, lambda v: "%.2f" % v),
            ("slider", "ADS sensitivity", "ads_sens", 0.2, 1.5, lambda v: "%.2fx" % v),
            ("slider", "Mouse smoothing", "smoothing", 0.0, 0.9, lambda v: "%d%%" % round(v * 100)),
            ("toggle", "Invert Y axis", "invert_y"),
            ("slider", "Field of view", "fov", 65.0, 120.0, lambda v: "%d" % round(v)),
            ("cycle", "Aim mode", "ads_mode", ["Hold", "Toggle"]),
            ("cycle", "Difficulty", "difficulty", ["Easy", "Normal", "Hard"]),
            ("toggle", "Head bob", "head_bob"),
            ("slider", "Screen shake", "screen_shake", 0.0, 1.0, lambda v: "%d%%" % round(v * 100)),
            ("toggle", "Show FPS", "show_fps"),
            ("toggle", "Show intro", "show_intro"),
            ("cycle", "Crosshair color", "crosshair", list(CROSSHAIR_COLORS)),
        ]
        self.build_rows(p, y, dy, rows)

    def build_graphics_page(self, p):
        rows = [
            ("cycle", "Shadows", "shadows", ["Off", "Medium", "High"]),
            ("toggle", "Bloom / glow", "bloom"),
            ("toggle", "Anti-aliasing", "aa"),
            ("toggle", "Vignette", "vignette"),
            ("slider", "Brightness", "brightness", 0.6, 1.6, lambda v: "%d%%" % round(v * 100)),
            ("cycle", "Particles", "particles", ["Low", "High"]),
        ]
        self.build_rows(p, 0.47, -0.095, rows)

    def build_audio_page(self, p):
        rows = [
            ("slider", "Effects volume", "sfx_volume", 0.0, 1.0, lambda v: "%d%%" % round(v * 100)),
            ("slider", "Music volume", "music_volume", 0.0, 1.0, lambda v: "%d%%" % round(v * 100)),
        ]
        self.build_rows(p, 0.47, -0.1, rows)

    def build_rows(self, page, y, dy, rows):
        for r in rows:
            if r[0] == "slider":
                self.row_slider(page, y, r[1], r[2], r[3], r[4], r[5])
            elif r[0] == "toggle":
                self.row_toggle(page, y, r[1], r[2])
            else:
                self.row_cycle(page, y, r[1], r[2], r[3])
            y += dy

    def build_controls_page(self, p):
        lines = [
            ("W A S D", "Move"), ("Mouse", "Look around"), ("Left click", "Fire (hold for automatic guns)"),
            ("Right click", "Aim down sights / sniper scope"), ("Shift", "Sprint"),
            ("Space", "Jump - works while sprinting"), ("R", "Reload"),
            ("1-6 / Wheel", "Switch weapon"), ("Q", "Previous weapon"),
            ("B", "Open the shop (pauses the game)"), ("Esc", "Pause / back"),
        ]
        y = 0.46
        for k, v in lines:
            self.mk_label(p, k, (-0.85, y), 0.05, fg=(1, 0.85, 0.3, 1))
            self.mk_label(p, v, (-0.2, y), 0.05)
            y -= 0.066
        self.mk_label(p, "Kill enemies to earn money, then buy new guns and skins in the shop.",
                      (-0.85, y - 0.03), 0.04, fg=(0.7, 0.8, 0.95, 1))
        self.mk_label(p, "New enemy types appear as waves go on - the difficulty changes when.",
                      (-0.85, y - 0.09), 0.04, fg=(0.7, 0.8, 0.95, 1))

    def show_tab(self, name):
        for n, pg in self.pages.items():
            pg.hide()
            self.tab_buttons[n]["frameColor"] = BTN_COLORS
        self.pages[name].show()
        self.tab_buttons[name]["frameColor"] = TAB_SEL

    def reset_settings(self):
        hs = self.cfg["high_score"]
        self.cfg.update(DEFAULTS)
        self.cfg["high_score"] = hs
        self._ui_building = True
        for r in self.refreshers:
            r()
        self._ui_building = False
        self.apply_settings()

    def show_screen(self, name):
        for f in self.screens.values():
            f.hide()
        self.screen = name
        if name:
            self.screens[name].show()
            self.capture_mouse(False)
        if name == "main":
            self.update_best_text()

    def capture_mouse(self, on):
        props = WindowProperties()
        props.setCursorHidden(on)
        props.setMouseMode(WindowProperties.M_confined if on else WindowProperties.M_absolute)
        self.win.requestProperties(props)
        if on:
            self.center_mouse()
            self.mouse_skip = 3

    def center_mouse(self):
        self.win.movePointer(0, self.win.getXSize() // 2, self.win.getYSize() // 2)

    def open_settings(self, came_from):
        self.settings_return = came_from
        self.show_screen("settings")

    def close_settings(self):
        self.save()
        self.show_screen(self.settings_return)

    def start_game(self):
        self.reset_game()
        self.mode = "play"
        self.show_screen(None)
        self.capture_mouse(True)
        self.set_hud_visible(True)
        self.gun_dr.setActive(True)
        self.fire_lock = True
        self.banner_msg("GET READY", self.map["name"], 2.5)

    def pause_game(self):
        self.mode = "paused"
        self.scoped = False
        self.scope_node.hide()
        self.gun_dr.setActive(True)
        self.show_screen("pause")

    def resume_game(self):
        self.mode = "play"
        self.show_screen(None)
        self.capture_mouse(True)
        self.fire_lock = True

    def to_main_menu(self):
        self.save()
        self.reset_game()
        self.mode = "menu"
        self.set_hud_visible(False)
        self.gun_dr.setActive(False)
        self.show_screen("main")

    def on_escape(self):
        if self.mode == "intro":
            self.intro_finish()
        elif self.mode == "play":
            self.pause_game()
        elif self.screen == "shop":
            self.close_shop()
        elif self.mode == "paused" and self.screen == "pause":
            self.resume_game()
        elif self.screen == "settings":
            self.close_settings()
        elif self.screen == "donate":
            self.show_screen("main")

    def setup_filters(self):
        self.filters = None
        self._bloom_on = None
        self._shadow_q = None
        try:
            from direct.filter.CommonFilters import CommonFilters
            self.filters = CommonFilters(self.win, self.cam)
        except Exception as exc:
            print("[graphics] post-processing unavailable:", exc)

    def apply_settings(self):
        c = self.cfg
        self.apply_map_lighting()

        q = c["shadows"]
        if q != self._shadow_q:
            self._shadow_q = q
            try:
                if q == "Off":
                    self.sun.setShadowCaster(False)
                else:
                    size = 1024 if q == "Medium" else 2048
                    self.sun.setShadowCaster(True, size, size)
            except Exception as exc:
                print("[graphics] shadows unavailable:", exc)

        self.render.setAntialias(AntialiasAttrib.MAuto if c["aa"] else AntialiasAttrib.MNone)

        if self.filters and c["bloom"] != self._bloom_on:
            self._bloom_on = c["bloom"]
            try:
                if c["bloom"]:
                    self.filters.setBloom(blend=(0.3, 0.4, 0.3, 0.0), mintrigger=0.55, maxtrigger=1.0,
                                          desat=0.5, intensity=0.9, size="medium")
                else:
                    self.filters.delBloom()
            except Exception as exc:
                print("[graphics] bloom unavailable:", exc)

        if c["vignette"]:
            self.vignette.show()
        else:
            self.vignette.hide()
        self.set_crosshair_color()
        self.sfx.set_volumes(c["sfx_volume"], c["music_volume"])
        self.setFrameRateMeter(bool(c["show_fps"]))
        self.particle_scale = 1.0 if c["particles"] == "High" else 0.4

    def setup_input(self):
        self.ads_held = False
        self.ads_toggled = False
        self.fire_lock = False
        self.jump_buf = 0.0
        self.prev_keys = {}
        self.accept("wheel_up", self.on_wheel, [-1])
        self.accept("wheel_down", self.on_wheel, [1])
        self.accept("b", self.on_shop_key)
        self.accept("escape", self.on_escape)
        self.accept("space", self.intro_next)
        self.accept("enter", self.intro_next)
        self.accept("mouse1", self.intro_next)
        self.accept("mouse3", self.on_ads, [True])
        self.accept("mouse3-up", self.on_ads, [False])

    def down(self, ch):
        return self.mouseWatcherNode.isButtonDown(KeyboardButton.asciiKey(ch))

    def on_jump(self):
        if self.mode == "play":
            self.jump_buf = 0.13

    def on_ads(self, pressed):
        if self.mode != "play":
            return
        if self.cfg["ads_mode"] == "Toggle":
            if pressed:
                self.ads_toggled = not self.ads_toggled
        else:
            self.ads_held = pressed

    def on_reload_key(self):
        if self.mode == "play" and self.player_alive:
            self.start_reload()

    def reset_game(self):
        for e in self.enemies + self.corpses:
            e.root.removeNode()
        for p in self.pickups:
            p["node"].removeNode()
        self.enemies, self.corpses, self.pickups = [], [], []
        self.particles.clear()
        self.projectiles.clear()
        for it in self.tracers.items:
            it[0].hide()

        sx, sy = self.map["spawns"][0]
        self.player_pos = Vec3(sx, sy, 0)
        self.vel = Vec2(0, 0)
        self.vz = 0.0
        self.on_ground = True
        self.coyote = 0.0
        self.jump_buf = 0.0
        self.heading = degrees(atan2(sx, -sy)) if (sx or sy) else 0.0
        self.pitch = 0.0
        self.eye_z = EYE_HEIGHT
        self.hspeed = 0.0
        self.bob_phase = 0.0
        self.bob_amp = 0.0
        self.step_accum = 0.0
        self.land_dip = 0.0
        self.lean = 0.0
        self.sprint_t = 0.0
        self.ads_t = 0.0
        self.ads_held = False
        self.ads_toggled = False
        self.shake = 0.0
        self.recoil_pitch = 0.0
        self.recoil_yaw = 0.0
        self.bloom_spread = 0.0
        self.gun_kick = 0.0
        self.flash_t = 0.0
        self.sway = Vec2(0, 0)
        self.death_roll = 0.0

        self.health = 100
        self.player_alive = True
        self.dead_timer = 0.0
        self.score = 0
        self.kills = 0
        self.combo = 0
        self.combo_timer = 0.0
        self.run_money = 0
        self.money_gain = 0
        self.money_gain_t = 0.0

        self.sync_loadout(fresh=True)
        self.reloading = False
        self.reload_t = 0.0
        self.fire_cd = 0.0
        self.fire_buf = 0.0
        self.prev_fire = False
        self.ramp_t = 0.0
        self.eff_delay = 0.1
        self.switching = False
        self.switch_t = 0.0
        self.pending = None
        self.swapped = False
        self.scoped = False
        self.gun.setScale(1.0)

        self.wave = 0
        self.wave_state = "countdown"
        self.wave_timer = 3.0
        self.spawn_queue = []
        self.spawn_cd = 0.0
        self.next_hint = ""

        self.banner_text = self.banner_sub = ""
        self.banner_t = 0.0
        self.banner_dur = 1.0
        self.hurt_flash = 0.0
        self.hit_t = 0.0

    def hurt_player(self, amount):
        if not self.player_alive:
            return
        self.health = max(0, self.health - amount)
        self.hurt_flash = 0.7
        self.shake = max(self.shake, 0.8)
        self.sfx.play("hurt", 0.9)
        if self.health <= 0:
            self.kill_player()

    def kill_player(self):
        self.player_alive = False
        self.mode = "dead"
        self.dead_timer = 1.6
        self.reloading = False
        self.scoped = False
        self.gun_dr.setActive(False)
        self.scope_node.hide()
        self.save()

    def point_blocked(self, x, y, r):
        for x0, x1, y0, y1, h in self.boxes:
            if h > STEP_HEIGHT and x0 - r < x < x1 + r and y0 - r < y < y1 + r:
                return True
        return False

    def ground_height(self, x, y, z):
        g = 0.0
        for x0, x1, y0, y1, h in self.boxes:
            if g < h <= z + STEP_HEIGHT and x0 - 0.15 <= x <= x1 + 0.15 and y0 - 0.15 <= y <= y1 + 0.15:
                g = h
        return g

    def compose_wave(self, w):
        d = self.diff()
        total = max(3, int((4 + w * 2.5) * d["count"]))
        if self.is_boss_wave(w):
            total = int(total * 0.7)
        avail = [k for k, v in self.intro_waves().items() if v <= w]
        base = dict(grunt=1.0, runner=0.5, brute=0.25, spitter=0.35, exploder=0.3, armored=0.3)
        weights = []
        for k in avail:
            wt = base[k]
            if k == "grunt":
                wt = max(0.3, 1.2 - 0.04 * w)
            weights.append(wt)
        q = random.choices(avail, weights, k=total)
        for k in self.new_types_for(w):
            q.extend([k] * 3)
        if self.is_boss_wave(w):
            q.extend(["titan"] * (1 + w // 10))
        random.shuffle(q)
        return q

    def spawn_enemy(self, kind):
        for _ in range(40):
            p = Vec3(random.uniform(-self.map["half"] + 2, self.map["half"] - 2),
                     random.uniform(-self.map["half"] + 2, self.map["half"] - 2), 0)
            if (p - self.player_pos).length() < 14:
                continue
            probe = Vec3(p)
            resolve_circle_boxes(probe, 1.0, self.boxes, 0.0)
            if (probe - p).length() > 0.01:
                continue
            self.enemies.append(Enemy(self, kind, p, DIFFICULTY.get(self.cfg["difficulty"], DIFFICULTY["Normal"])))
            self.particles.burst(Vec3(p.x, p.y, 0.1), 10, (0.55, 0.5, 0.45, 1), speed=2.5,
                                 size=0.12, life=0.7, gravity=3)
            return

    def drop_pickup(self, pos, kind=None):
        if kind is None:
            kind = random.choice(["health", "ammo"])
            if self.health < 40 and random.random() < 0.6:
                kind = "health"
        node = self.render.attachNewNode("pickup")
        if kind == "health":
            for sz in ((0.42, 0.14, 0.14), (0.14, 0.14, 0.42)):
                b = make_box(sz[0], sz[1], sz[2], (0.2, 1.0, 0.35, 1))
                b.reparentTo(node)
        else:
            b = make_box(0.34, 0.22, 0.22, (1.0, 0.85, 0.2, 1))
            b.reparentTo(node)
        node.setLightOff()
        node.setShaderOff()
        node.setPos(pos.x, pos.y, 0.6)
        self.pickups.append(dict(node=node, kind=kind))

    def update_waves(self, dt):
        if not self.player_alive:
            return
        if self.wave_state == "countdown":
            self.wave_timer -= dt
            if self.wave_timer <= 0:
                self.wave += 1
                if self.wave > self.profile["best_wave"]:
                    self.profile["best_wave"] = self.wave
                self.spawn_queue = self.compose_wave(self.wave)
                self.spawn_cd = 0.0
                self.wave_state = "active"
                new = self.new_types_for(self.wave)
                if self.is_boss_wave(self.wave):
                    self.banner_msg("BOSS WAVE %d" % self.wave, "A TITAN approaches!", 3.5)
                elif new:
                    t = ENEMY_TYPES[new[0]]
                    self.banner_msg("WAVE %d" % self.wave,
                                    "NEW ENEMY: %s - %s" % (t["name"].upper(), t["desc"]), 4.0)
                else:
                    self.banner_msg("WAVE %d" % self.wave, "%d enemies incoming" % len(self.spawn_queue), 2.2)
                self.sfx.play("wave", 0.8)
        else:
            if self.spawn_queue and len(self.enemies) < 22:
                self.spawn_cd -= dt
                if self.spawn_cd <= 0:
                    self.spawn_cd = 0.35
                    self.spawn_enemy(self.spawn_queue.pop())
            elif not self.spawn_queue and not self.enemies:
                self.wave_state = "countdown"
                self.wave_timer = 5.0
                self.health = min(100, self.health + 15)
                self.give_ammo(1.0)
                a = random.uniform(0, 6.28)
                for kind in ("ammo", "health"):
                    a += 2.2
                    p = Vec3(self.player_pos.x + cos(a) * 3, self.player_pos.y + sin(a) * 3, 0)
                    resolve_circle_boxes(p, 0.6, self.boxes, 0.0)
                    self.drop_pickup(p, kind)
                bonus = int((60 + 25 * self.wave) * self.diff()["money"])
                self.add_money(bonus)
                self.add_score(250 * self.wave)
                self.next_hint = self.next_wave_hint(self.wave + 1)
                self.banner_msg("WAVE %d CLEARED" % self.wave,
                                ("+$%d   +15 health   %s" % (bonus, self.next_hint)).strip(), 4.0)
                self.save()

    def update_pickups(self, dt):
        t = globalClock.getFrameTime()
        for p in list(self.pickups):
            n = p["node"]
            pos = n.getPos()
            dx, dy = self.player_pos.x - pos.x, self.player_pos.y - pos.y
            dist = sqrt(dx * dx + dy * dy)
            if self.player_alive and dist < 3.5 and abs(self.player_pos.z + 0.8 - pos.z) < 2.5:
                pull = (4.0 + (3.5 - dist) * 5.0) * dt
                n.setX(pos.x + dx / max(dist, 1e-3) * pull)
                n.setY(pos.y + dy / max(dist, 1e-3) * pull)
            n.setH(n.getH() + 140 * dt)
            n.setZ(0.65 + sin(t * 3 + pos.x) * 0.1)
            if self.player_alive and dist < 0.9:
                if p["kind"] == "health":
                    self.health = min(100, self.health + 25)
                else:
                    self.give_ammo(0.8)
                self.sfx.play("pickup", 0.8)
                n.removeNode()
                self.pickups.remove(p)

    def start_reload(self):
        W = self.W
        if self.reloading or self.switching or self.mag >= W["mag"] or self.reserve <= 0:
            return
        self.reloading = True
        self.reload_t = W["reload"]
        self.sfx.play("reload", 0.8, 1.0 if W["reload"] < 3 else 0.8)

    def current_spread(self):
        W = self.W
        s = W["spread"] + self.bloom_spread
        s += self.hspeed / SPRINT_SPEED * (2.5 if W["scope"] else 1.1)
        if not self.on_ground:
            s += 3.0 if W["scope"] else 1.6
        if W["hip_spread"]:
            s += W["hip_spread"] * (1 - self.ads_t)
        return s * (1 - 0.65 * self.ads_t)

    def fire(self):
        W = self.W
        self.mag -= 1
        self.fire_cd = self.eff_delay
        spread = self.current_spread()
        self.bloom_spread = min(2.2, self.bloom_spread + 0.10 + 0.10 * W["recoil"])

        o = self.camera.getPos(self.render)
        fwd = self.render.getRelativeVector(self.camera, Vec3(0, 1, 0))
        right = self.render.getRelativeVector(self.camera, Vec3(1, 0, 0))
        up = self.render.getRelativeVector(self.camera, Vec3(0, 0, 1))
        a = 1 - self.ads_t
        muzzle = o + fwd * (0.8 + self.vm["muzzle"][0] * 0.45) + right * (0.2 * a) - up * (0.13 * a)

        hit_any = head_any = kill_any = armor_any = False
        shown = 0
        for _ in range(W["pellets"]):
            local = Vec3(tan(radians(random.uniform(-spread, spread))), 1.0,
                         tan(radians(random.uniform(-spread, spread))))
            d = self.render.getRelativeVector(self.camera, local)
            d.normalize()
            best_t, hit, target, part, pm = self.cast_ray(o, d)
            end = o + d * best_t
            if shown < 4:
                self.tracers.fire(muzzle, end)
                shown += 1
            dmg = W["damage"]
            fo = W["falloff"]
            if fo:
                dmg *= clamp(1 - (best_t - fo[0]) / (fo[1] - fo[0]) * 0.75, 0.25, 1.0)
            if hit == "enemy":
                headshot = part == "head"
                dmg *= W["head"] if headshot else pm
                armored = target.armor > 0 and not headshot
                died = self.damage_enemy(target, dmg, part)
                hit_any = True
                head_any = head_any or headshot
                kill_any = kill_any or died
                armor_any = armor_any or armored
                if armored:
                    self.particles.burst(end, 5, (0.9, 0.9, 1.0, 1), speed=4, size=0.045, life=0.3,
                                         gravity=9, direction=-d)
                else:
                    n = 22 if died else (3 if W["pellets"] > 1 else 7)
                    self.particles.burst(end, n, (0.9, 0.12, 0.1, 1), speed=3.5, size=0.08, life=0.55,
                                         gravity=14, direction=-d)
            elif hit == "wall" and shown <= 3:
                self.particles.burst(end, 5, (1.0, 0.8, 0.3, 1), speed=3.0, size=0.045, life=0.35,
                                     gravity=9, direction=-d)
                self.particles.burst(end, 2, (0.5, 0.5, 0.52, 1), speed=1.2, size=0.1, life=0.5,
                                     gravity=1, direction=-d)

        self.sfx.play("shot", min(1.0, 0.9 * W["vol"]), W["pitch"] * random.uniform(0.95, 1.05))
        if hit_any:
            rate = random.uniform(0.95, 1.05) * (1.5 if armor_any and not head_any else 1.0)
            self.sfx.play("headshot" if head_any else "hit", 0.8, rate)
            self.hit_t = 0.18
            col = (1, 0.35, 0.3, 1) if kill_any else (1, 0.8, 0.3, 1) if head_any else (1, 1, 1, 1)
            self.hitmarker.setColorScale(*col)

        self.flash_t = 0.055
        self.muzzle_flash.setR(random.uniform(0, 360))
        self.muzzle_flash.setScale(W["flash"] * random.uniform(0.8, 1.3) * (1 - 0.6 * self.ads_t))
        self.muzzle_light_np.setPos(muzzle + fwd * 0.3)
        self.gun_kick = 1.0
        rp = W["recoil"] * random.uniform(0.8, 1.2) * (1 - 0.4 * self.ads_t)
        self.recoil_pitch = min(9.0, self.recoil_pitch + rp)
        self.recoil_yaw += random.uniform(-0.3, 0.3) * W["recoil"] * (1 - 0.4 * self.ads_t)
        self.shake = max(self.shake, 0.06 + 0.07 * W["recoil"])
        if self.mag <= 0:
            self.start_reload()

    def on_enemy_killed(self, e, headshot):
        d = self.diff()
        self.kills += 1
        self.combo += 1
        self.combo_timer = 3.0
        mult = min(1 + 0.25 * (self.combo - 1), 3.0)
        self.add_score(int((e.t["points"] + (50 if headshot else 0)) * mult))
        self.add_money(e.t["money"] * d["money"] + (10 if headshot else 0))
        self.sfx.play("kill", 0.8)
        pos = e.root.getPos()
        if e.kind == "titan":
            self.drop_pickup(Vec3(pos.x + 1.2, pos.y, 0), "health")
            self.drop_pickup(Vec3(pos.x - 1.2, pos.y, 0), "ammo")
        elif random.random() < 0.25:
            self.drop_pickup(Vec3(pos.x, pos.y, 0))
        if e in self.enemies:
            self.enemies.remove(e)
        if e.t["behavior"] == "explode":
            if not e.exploded:
                e.exploded = True
                self.explosion(pos, source=e)
            e.root.removeNode()
            return
        e.die()
        self.corpses.append(e)
        if len(self.corpses) > 10:
            self.corpses.pop(0).root.removeNode()

    def update(self, task):
        dt = min(globalClock.getDt(), 1 / 20)
        if self.screen == "shop":
            self.update_shop_preview(dt)
        mode = self.mode
        if mode == "play":
            if not self.win.getProperties().getForeground():
                self.pause_game()
            else:
                self.update_play(dt)
        elif mode == "dead":
            self.update_dead(dt)
        elif mode == "menu":
            self.update_menu(dt)
        elif mode == "intro":
            try:
                self.update_intro(dt)
            except Exception as exc:
                print("[intro] skipped after an error:", repr(exc))
                self.intro_finish()
        return task.cont

    def build_viewmodel(self, wid, skin_id):
        spec = WEAPON_MODELS[wid]
        skin = SKINS.get(skin_id, SKINS["default"])
        for c in list(self.gun.getChildren()):
            c.removeNode()
        for role, size, pos, hpr in spec["parts"]:
            c = skin[role]
            b = make_box(size[0], size[1], size[2], (c[0], c[1], c[2], 1))
            b.reparentTo(self.gun)
            b.setPos(*pos)
            if hpr:
                b.setHpr(*hpr)
            if role == "accent" and skin.get("glow"):
                b.setLightOff()
        flash = self.gun.attachNewNode("flash")
        flash.setPos(0, spec["muzzle"][0], spec["muzzle"][1])
        for size in ((0.24, 0.01, 0.05), (0.05, 0.01, 0.24), (0.1, 0.1, 0.1)):
            f = make_box(size[0], size[1], size[2], (1.0, 0.8, 0.3, 1))
            f.reparentTo(flash)
            f.setLightOff()
        flash.hide()
        self.muzzle_flash = flash
        self.vm = spec

    def build_shop(self):
        root = self.a2dTopLeft.attachNewNode("shop")
        root.hide()
        self.screens["shop"] = root
        DirectFrame(parent=root, frameColor=(0.02, 0.03, 0.06, 0.94), frameSize=(-0.6, SHOP_W, -2.3, 0.3))
        OnscreenText(text="SHOP", pos=(0.12, -0.2), scale=0.11, fg=(1, 0.85, 0.3, 1), align=TextNode.ALeft,
                     shadow=(0, 0, 0, 1), parent=root, mayChange=False)
        self.shop_money = OnscreenText(text="", pos=(SHOP_W - 0.1, -0.19), scale=0.08, fg=(0.5, 1, 0.5, 1),
                                       align=TextNode.ARight, shadow=(0, 0, 0, 1), parent=root,
                                       mayChange=True)
        self.shop_tabs, self.shop_pages = {}, {}
        for i, name in enumerate(SHOP_TABS):
            self.shop_tabs[name] = self.mk_button(root, name.upper(), (0.38 + i * 0.55, -0.36),
                                                  self.shop_show_tab, [name], width=0.24, size=0.045)
            pg = DirectFrame(parent=root, frameColor=(0, 0, 0, 0))
            pg.hide()
            self.shop_pages[name] = pg

        pg = self.shop_pages["Weapons"]
        self.shop_w_rows = {}
        y = -0.6
        for wid in WEAPON_ORDER:
            W = WEAPONS[wid]
            name = self.mk_label(pg, W["name"], (0.12, y), 0.058)
            self.mk_label(pg, weapon_stats(wid), (0.12, y - 0.055), 0.034, fg=(0.7, 0.8, 0.95, 1))
            self.mk_label(pg, W["desc"], (0.12, y - 0.1), 0.031, fg=(0.65, 0.65, 0.72, 1))
            self.mk_button(pg, "VIEW", (0.98, y - 0.03), self.shop_view_weapon, [wid], width=0.1, size=0.04)
            act = self.mk_button(pg, "", (1.42, y - 0.03), self.shop_weapon_action, [wid],
                                 width=0.27, size=0.042)
            self.shop_w_rows[wid] = (name, act)
            y -= 0.19

        pg = self.shop_pages["Skins"]
        self.mk_label(pg, "Skin for:", (0.12, -0.6), 0.05, fg=(0.8, 0.85, 1, 1))
        self.shop_skin_title = self.mk_label(pg, "", (0.45, -0.6), 0.055, fg=(1, 0.85, 0.3, 1))
        self.mk_button(pg, "<", (1.2, -0.58), self.shop_cycle_weapon, [-1], width=0.08, size=0.05)
        self.mk_button(pg, ">", (1.5, -0.58), self.shop_cycle_weapon, [1], width=0.08, size=0.05)
        self.shop_s_rows = {}
        y = -0.8
        for sid in SKIN_ORDER:
            S = SKINS[sid]
            DirectFrame(parent=pg, frameColor=(S["body"][0], S["body"][1], S["body"][2], 1),
                        frameSize=(0, 0.09, -0.03, 0.05), pos=(0.12, 0, y))
            DirectFrame(parent=pg, frameColor=(S["accent"][0], S["accent"][1], S["accent"][2], 1),
                        frameSize=(0, 0.05, -0.03, 0.05), pos=(0.22, 0, y))
            name = self.mk_label(pg, S["name"], (0.36, y), 0.05)
            self.mk_button(pg, "TRY", (0.98, y + 0.01), self.shop_view_skin, [sid], width=0.1, size=0.04)
            act = self.mk_button(pg, "", (1.42, y + 0.01), self.shop_skin_action, [sid],
                                 width=0.27, size=0.042)
            self.shop_s_rows[sid] = (name, act)
            y -= 0.145

        pg = self.shop_pages["Supplies"]
        self.shop_sup = {}
        y = -0.65
        for kind, title, desc, cost in (("ammo", "Ammo refill", "Refills every gun you carry", 150),
                                        ("health", "Medkit", "Restores your health to full", 200)):
            self.mk_label(pg, title, (0.12, y), 0.058)
            self.mk_label(pg, desc, (0.12, y - 0.055), 0.036, fg=(0.7, 0.8, 0.95, 1))
            act = self.mk_button(pg, "", (1.42, y - 0.02), self.shop_supply, [kind], width=0.27, size=0.042)
            self.shop_sup[kind] = (act, cost)
            y -= 0.2
        self.mk_label(pg, "Supplies can only be bought during a run (press B while playing).",
                      (0.12, y - 0.05), 0.036, fg=(0.65, 0.65, 0.72, 1))

        self.shop_status = self.mk_label(root, "", (0.12, -1.76), 0.045, fg=(1, 0.85, 0.3, 1))
        self.mk_button(root, "BACK", (SHOP_W / 2, -1.9), self.close_shop, width=0.3, size=0.045)
        self.shop_show_tab("Weapons", refresh=False)

    def shop_show_tab(self, name, refresh=True):
        self.shop_cur_tab = name
        for n, pg in self.shop_pages.items():
            pg.hide()
            self.shop_tabs[n]["frameColor"] = BTN_COLORS
        self.shop_pages[name].show()
        self.shop_tabs[name]["frameColor"] = TAB_SEL
        if refresh:
            if name == "Skins" and self.shop_weapon not in self.profile["owned"]:
                self.shop_weapon = self.profile["equipped"]
                self.shop_skin = self.profile["skin_of"].get(self.shop_weapon, "default")
                self.build_viewmodel(self.shop_weapon, self.shop_skin)
            self.refresh_shop()

    def shop_msg(self, text):
        self.shop_status["text"] = text

    def refresh_shop(self):
        p = self.profile
        self.set_text(self.shop_money, "$ %d" % p["money"])
        for wid, (name, act) in self.shop_w_rows.items():
            W = WEAPONS[wid]
            if wid in p["owned"]:
                eq = p["equipped"] == wid
                act["text"] = "EQUIPPED" if eq else "EQUIP"
                act["frameColor"] = TAB_SEL if eq else BTN_COLORS
                name["text_fg"] = (0.6, 1, 0.6, 1) if eq else (1, 1, 1, 1)
            else:
                act["text"] = "BUY  $%d" % W["price"]
                act["frameColor"] = BTN_COLORS
                name["text_fg"] = (0.7, 0.7, 0.75, 1) if p["money"] < W["price"] else (1, 0.85, 0.3, 1)
        wid = self.shop_weapon
        title = WEAPONS[wid]["name"] + ("" if wid in p["owned"] else "  (not owned)")
        self.shop_skin_title["text"] = title
        worn = p["skin_of"].get(wid, "default")
        for sid, (name, act) in self.shop_s_rows.items():
            S = SKINS[sid]
            if sid in p["skins"]:
                eq = worn == sid and wid in p["owned"]
                act["text"] = "EQUIPPED" if eq else "EQUIP"
                act["frameColor"] = TAB_SEL if eq else BTN_COLORS
                name["text_fg"] = (0.6, 1, 0.6, 1) if eq else (1, 1, 1, 1)
            else:
                act["text"] = "BUY  $%d" % S["price"]
                act["frameColor"] = BTN_COLORS
                name["text_fg"] = (0.7, 0.7, 0.75, 1) if p["money"] < S["price"] else (1, 0.85, 0.3, 1)
        run = getattr(self, "mode", None) in ("play", "paused") and getattr(self, "player_alive", False)
        for kind, (act, cost) in self.shop_sup.items():
            act["text"] = ("BUY  $%d" % cost) if run else "RUN ONLY"

    def shop_view_weapon(self, wid):
        self.shop_weapon = wid
        self.shop_skin = self.profile["skin_of"].get(wid, "default")
        self.build_viewmodel(wid, self.shop_skin)
        self.refresh_shop()

    def shop_view_skin(self, sid):
        self.shop_skin = sid
        self.build_viewmodel(self.shop_weapon, sid)
        self.refresh_shop()

    def shop_cycle_weapon(self, step):
        owned = [w for w in WEAPON_ORDER if w in self.profile["owned"]]
        i = owned.index(self.shop_weapon) if self.shop_weapon in owned else 0
        self.shop_view_weapon(owned[(i + step) % len(owned)])

    def shop_weapon_action(self, wid):
        p = self.profile
        W = WEAPONS[wid]
        if wid in p["owned"]:
            p["equipped"] = wid
            self.sfx.play("click", 0.8)
            self.shop_msg("%s is now your starting weapon" % W["name"])
        elif p["money"] >= W["price"]:
            p["money"] -= W["price"]
            p["owned"] = [w for w in WEAPON_ORDER if w in p["owned"] or w == wid]
            self.sfx.play("buy", 0.9)
            self.shop_msg("Purchased %s!" % W["name"])
        else:
            self.sfx.play("deny", 0.8)
            self.shop_msg("Not enough money for the %s" % W["name"])
        self.shop_view_weapon(wid)
        self.save()

    def shop_skin_action(self, sid):
        p = self.profile
        wid = self.shop_weapon
        S = SKINS[sid]
        if wid not in p["owned"]:
            self.sfx.play("deny", 0.8)
            self.shop_msg("Buy the %s first, then you can skin it" % WEAPONS[wid]["name"])
            return
        if sid not in p["skins"]:
            if p["money"] < S["price"]:
                self.sfx.play("deny", 0.8)
                self.shop_msg("Not enough money for %s" % S["name"])
                return
            p["money"] -= S["price"]
            p["skins"] = [x for x in SKIN_ORDER if x in p["skins"] or x == sid]
            self.sfx.play("buy", 0.9)
            self.shop_msg("Purchased %s!" % S["name"])
        else:
            self.sfx.play("click", 0.8)
            self.shop_msg("%s equipped on the %s" % (S["name"], WEAPONS[wid]["name"]))
        p["skin_of"][wid] = sid
        self.shop_skin = sid
        self.build_viewmodel(wid, sid)
        self.refresh_shop()
        self.save()

    def shop_supply(self, kind):
        cost = {"ammo": 150, "health": 200}[kind]
        run = self.mode in ("play", "paused") and self.player_alive
        if not run:
            self.sfx.play("deny", 0.8)
            self.shop_msg("Supplies can only be bought during a run")
        elif self.profile["money"] < cost:
            self.sfx.play("deny", 0.8)
            self.shop_msg("Not enough money")
        else:
            self.profile["money"] -= cost
            self.sfx.play("buy", 0.9)
            if kind == "ammo":
                for wid, a in self.ammo.items():
                    a[0] = WEAPONS[wid]["mag"]
                    a[1] = max(a[1], WEAPONS[wid]["reserve"])
                self.shop_msg("Ammo refilled")
            else:
                self.health = 100
                self.shop_msg("Health restored")
        self.refresh_shop()
        self.save()

    def open_shop(self, came_from):
        self.shop_return = came_from
        owned = self.profile["owned"]
        if self.mode in ("play", "paused") and self.cur in owned:
            self.shop_weapon = self.cur
        else:
            self.shop_weapon = self.profile["equipped"]
        self.shop_skin = self.profile["skin_of"].get(self.shop_weapon, "default")
        self.shop_spin = 0.0
        self.show_screen("shop")
        self.build_viewmodel(self.shop_weapon, self.shop_skin)
        self.gun_dr.setActive(True)
        self.scope_node.hide()
        self.shop_msg("")
        self.shop_show_tab("Weapons")

    def close_shop(self):
        self.save()
        self.gun.setScale(1.0)
        self.sync_loadout()
        self.gun_dr.setActive(self.mode in ("play", "paused"))
        self.show_screen(self.shop_return)

    def tex(self, key, size, fn):
        t = self.tex_cache.get(key)
        if t is None:
            random.seed(5)
            t = self.tex_cache[key] = make_texture(key, size, fn)
            random.seed()
        return t

    def tex_rgba(self, key, size, fn):
        t = self.tex_cache.get(key)
        if t is None:
            t = self.tex_cache[key] = make_rgba_texture(key, size, fn)
        return t

    def load_map(self, idx):
        idx = int(idx) % len(MAPS)
        if idx == self.map_loaded:
            return
        self.map_loaded = idx
        M = MAPS[idx]
        self.map = M
        if self.world_root is not None:
            self.world_root.removeNode()
        for ln in self.map_lamp_nps:
            self.render.clearLight(ln)
            ln.removeNode()
        self.map_lamp_nps = []
        self.world_root = self.render.attachNewNode("world")

        tex_floor = self.tex("floor_" + M["floor"], 256, FLOOR_FNS[M["floor"]])
        tex_wall = self.tex("wall_" + M["wall"], 256, WALL_FNS[M["wall"]])
        tex_crate = self.tex("crate", 128, crate_fn)
        half = M["half"]
        cm = CardMaker("floor")
        cm.setFrame(-half - 3, half + 3, -half - 3, half + 3)
        floor = self.world_root.attachNewNode(cm.generate())
        floor.setP(-90)
        floor.setTexture(tex_floor)
        floor.setTexScale(TextureStage.getDefault(), (half + 3) / 2, (half + 3) / 2)

        self.boxes = map_boxes(M)
        L = half * 2 + 2
        wt = M["wall_tint"]
        wc = (wt[0], wt[1], wt[2], 1)
        self.add_block(0, half + 0.5, L, 1, 4, wc, tex_wall, 0.25)
        self.add_block(0, -half - 0.5, L, 1, 4, wc, tex_wall, 0.25)
        self.add_block(half + 0.5, 0, 1, L, 4, wc, tex_wall, 0.25)
        self.add_block(-half - 0.5, 0, 1, L, 4, wc, tex_wall, 0.25)
        rng = random.Random(idx)
        for x, y, sx, sy, h, style in M["blocks"]:
            if style == "crate":
                f = rng.uniform(0.9, 1.1)
                ct = M["crate_tint"]
                self.add_block(x, y, sx, sy, h, (ct[0] * f, ct[1] * f, ct[2] * f, 1), tex_crate, 0.5)
            else:
                pc = M["pillar_color"]
                self.add_block(x, y, sx, sy, h, (pc[0], pc[1], pc[2], 1), tex_wall, 0.25)

        lc = M["lamp_color"]
        for lx, ly in M["lamps"]:
            head = make_box(1.1, 1.1, 0.25, (min(1, lc[0]), min(1, lc[1]), min(1, lc[2]), 1))
            head.reparentTo(self.world_root)
            head.setPos(lx, ly, 4.12)
            head.setLightOff()
            pl = PointLight("lamp")
            pl.setColor(Vec4(lc[0], lc[1], lc[2], 1))
            pl.setAttenuation(Vec3(1, 0.03, 0.012))
            np_ = self.render.attachNewNode(pl)
            np_.setPos(lx, ly, 3.4)
            self.render.setLight(np_)
            self.map_lamp_nps.append(np_)

        if M["neon"]:
            H = half - 0.06
            specs = [(0, H, 2 * H, 0.1), (0, -H, 2 * H, 0.1), (H, 0, 0.1, 2 * H), (-H, 0, 0.1, 2 * H)]
            for (cx, cy, sx, sy), c in zip(specs, M["neon"]):
                for z in (3.3, 0.25):
                    s_ = make_box(sx, sy, 0.14, (c[0], c[1], c[2], 1))
                    s_.reparentTo(self.world_root)
                    s_.setPos(cx, cy, z)
                    s_.setLightOff()

        self.fog.setColor(*M["horizon"])
        self.fog.setExpDensity(M["fog"])
        self.setBackgroundColor(M["horizon"][0], M["horizon"][1], M["horizon"][2], 1)
        self.sun_np.setPos(*M["sun_pos"])
        self.sun_np.lookAt(0, 0, 0)
        lens = self.sun.getLens()
        lens.setFilmSize(half * 3.3, half * 3.3)
        lens.setNearFar(10, 170)
        self.build_sky()
        self.apply_map_lighting()

    def apply_map_lighting(self):
        b = self.cfg["brightness"]
        a = self.map["ambient"]
        self.ambient.setColor(Vec4(a[0] * b, a[1] * b, a[2] * b, 1))
        c = self.map["sun_color"]
        self.sun.setColor(Vec4(c[0] * b, c[1] * b, c[2] * b, 1))

    def cycle_map(self):
        n = len(MAPS)
        self.cfg["last_map"] = (int(self.cfg["last_map"]) + 1) % n
        self.load_map(self.cfg["last_map"])
        self.refresh_map_ui()
        self.save()

    def refresh_map_ui(self):
        M = MAPS[self.map_loaded]
        self.map_btn["text"] = "MAP:  " + M["name"]
        self.map_desc.setText(M["desc"])

    def build_donate_screen(self):
        f = DirectFrame(parent=self.aspect2d, frameColor=(0, 0, 0, 0), frameSize=(-2, 2, -1, 1))
        f.hide()
        self.screens["donate"] = f
        DirectFrame(parent=f, frameColor=(0, 0, 0, 0.4), frameSize=(-2, 2, -1, 1))
        DirectFrame(parent=f, frameColor=(0.02, 0.03, 0.06, 0.94), frameSize=(-0.85, 0.85, -0.78, 0.76))
        OnscreenText(text="SUPPORT THE GAME", pos=(0, 0.6), scale=0.09, fg=(1, 0.85, 0.3, 1),
                     shadow=(0, 0, 0, 1), parent=f, mayChange=False)
        OnscreenText(text="This game is made by one person. If you enjoy it, you can say thanks\n"
                          "with a small donation. It opens PayPal in your browser.",
                     pos=(0, 0.48), scale=0.043, fg=(0.8, 0.88, 1, 1), parent=f, mayChange=False)
        tints = [((0.40, 0.26, 0.12, 0.95), (0.80, 0.55, 0.25, 1), (0.62, 0.42, 0.20, 1), (0.1, 0.1, 0.1, 0.5)),
                 ((0.18, 0.30, 0.50, 0.95), (0.40, 0.62, 0.95, 1), (0.28, 0.46, 0.75, 1), (0.1, 0.1, 0.1, 0.5)),
                 ((0.55, 0.36, 0.08, 0.95), (0.95, 0.68, 0.18, 1), (0.78, 0.52, 0.12, 1), (0.1, 0.1, 0.1, 0.5))]
        y = 0.26
        for i, (name, price, text) in enumerate(DONATION_TIERS):
            btn = self.mk_button(f, "%s   -   $%g" % (name.upper(), price), (0, y), self.donate_click, [i],
                                 width=0.66, size=0.055)
            btn["frameColor"] = tints[i % len(tints)]
            self.mk_label(f, text, (0, y - 0.1), 0.038, align=TextNode.ACenter, fg=(0.75, 0.82, 0.95, 1))
            y -= 0.23
        self.donate_status = OnscreenText(text="", pos=(0, -0.5), scale=0.04, fg=(1, 0.85, 0.5, 1),
                                          parent=f, mayChange=True)
        self.mk_button(f, "BACK", (0, -0.68), self.show_screen, ["main"], width=0.4)

    def donate_click(self, i):
        name, amount, _ = DONATION_TIERS[i]
        url = paypal_url(PAYPAL_ME_USER, amount)
        if url is None:
            self.sfx.play("deny", 0.8)
            self.donate_status.setText("Donations are not set up yet.\n"
                                       "Open the game file and set PAYPAL_ME_USER to your PayPal.me name.")
            return
        try:
            opened = webbrowser.open(url)
        except Exception:
            opened = False
        self.sfx.play("buy", 0.8)
        self.donate_status.setText("Opening PayPal... thank you!" if opened
                                   else "Could not open a browser. Copy this link:\n" + url)

    def paint_scene(self, key):
        p = Painter(seed=sum(ord(ch) for ch in key))
        INTRO_SCENES[key](p)
        return p.texture("intro_" + key)

    def intro_start(self):
        self.mode = "intro"
        self.show_screen(None)
        self.intro_index = -1
        self.intro_local = 0.0
        self.intro_dur = 1.0
        self.intro_tex = {}
        self.intro_keys = ["city", "dead", "horde", "hero", "title"]
        self.intro_slide_nodes = []
        self.intro_text_cache = ""
        self.intro_full = ""
        self.intro_pan = (0.0, 0.0)
        self.intro_letters = []
        self.intro_title_items = []
        card = CardMaker("intro_card")
        card.setFrame(-1, 1, -1, 1)
        self.intro_bg = self.render2d.attachNewNode(card.generate())
        self.intro_bg.setColor(0, 0, 0, 1)
        self.intro_bg.setBin("fixed", 90)
        layers = []
        for name, sort in (("pic", 100), ("embers", 105), ("band", 108), ("text", 110)):
            layer = self.aspect2d.attachNewNode("intro_" + name)
            layer.setBin("fixed", sort)
            layer.setDepthTest(False)
            layer.setDepthWrite(False)
            layer.setTransparency(TransparencyAttrib.M_alpha)
            layers.append(layer)
        self.intro_pic_layer, self.intro_ember_layer, self.intro_band_layer, self.intro_text_layer = layers
        self.intro_fade = self.render2d.attachNewNode(card.generate())
        self.intro_fade.setColor(0, 0, 0, 1)
        self.intro_fade.setBin("fixed", 130)
        self.intro_fade.setTransparency(TransparencyAttrib.M_alpha)

        bar = CardMaker("intro_bar")
        bar.setFrame(-4, 4, 0, 1)
        for z in (0.87, -1.07):
            b = self.intro_band_layer.attachNewNode(bar.generate())
            b.setPos(0, 0, z)
            b.setScale(1, 1, 0.2)
            b.setColor(0, 0, 0, 1)
        self.intro_band = self.intro_band_layer.attachNewNode(bar.generate())
        self.intro_band.setPos(0, 0, -0.84)
        self.intro_band.setScale(1, 1, 0.34)
        self.intro_band.setColor(0, 0, 0, 0.55)
        self.intro_band.hide()

        ember = CardMaker("intro_ember")
        ember.setFrame(-0.5, 0.5, -0.5, 0.5)
        self.intro_embers = []
        for _ in range(30):
            n = self.intro_ember_layer.attachNewNode(ember.generate())
            s = random.uniform(0.006, 0.014)
            n.setScale(s, 1, s)
            n.setColor(1.0, random.uniform(0.35, 0.7), 0.1, 1)
            self.intro_embers.append([n, random.uniform(-1.8, 1.8), random.uniform(-1.0, 1.0),
                                      random.uniform(0.03, 0.12), random.uniform(0, 6.28)])

        self.intro_story = OnscreenText(text="", pos=(0, -0.64), scale=0.056, fg=(1, 1, 1, 1),
                                        shadow=(0, 0, 0, 1), parent=self.intro_text_layer, mayChange=True)
        self.intro_hint = OnscreenText(text="SPACE  next        ESC  skip", pos=(-0.08, 0.04), scale=0.034,
                                       fg=(1, 1, 1, 0.6), align=TextNode.ARight, parent=self.a2dBottomRight,
                                       mayChange=False)
        self.intro_hint.setBin("fixed", 112)
        self.intro_hint.setDepthTest(False)
        self.intro_hint.setDepthWrite(False)
        self.intro_hint.setTransparency(TransparencyAttrib.M_alpha)

    def intro_next(self):
        if self.mode != "intro":
            return
        if self.intro_local < self.intro_dur - INTRO_FADE:
            self.intro_local = self.intro_dur - INTRO_FADE

    def intro_finish(self):
        if self.mode != "intro":
            return
        self.mode = "menu"
        nodes = list(self.intro_slide_nodes)
        nodes += [self.intro_bg, self.intro_fade, self.intro_pic_layer, self.intro_ember_layer,
                  self.intro_band_layer, self.intro_text_layer, self.intro_hint]
        for n in nodes:
            try:
                if not n.isEmpty():
                    n.removeNode()
            except Exception:
                pass
        self.intro_slide_nodes = []
        self.intro_tex = {}
        self.intro_letters = []
        self.intro_title_items = []
        self.show_screen("main")

    def intro_picture(self, key):
        tex = self.intro_tex.get(key)
        if tex is None:
            tex = self.intro_tex[key] = self.paint_scene(key)
        card = CardMaker("intro_pic")
        card.setFrame(-1.7778, 1.7778, -1, 1)
        pic = self.intro_pic_layer.attachNewNode(card.generate())
        pic.setTexture(tex)
        self.intro_slide_nodes.append(pic)
        self.intro_pic = pic
        self.intro_pan = (random.uniform(-0.10, 0.10), random.uniform(-0.05, 0.05))

    def intro_enter(self, k):
        for n in self.intro_slide_nodes:
            n.removeNode()
        self.intro_slide_nodes = []
        self.intro_letters = []
        self.intro_title_items = []
        self.intro_index = k
        self.intro_local = 0.0
        self.intro_text_cache = ""
        self.intro_full = ""
        self.intro_story.setText("")
        self.intro_band.hide()
        last = len(INTRO_SLIDES) + 1
        if k == 0:
            self.intro_dur = INTRO_STUDIO_TIME
            self.intro_build_studio()
        elif k < last:
            key, text = INTRO_SLIDES[k - 1]
            self.intro_dur = INTRO_SLIDE_TIME
            self.intro_full = text
            self.intro_picture(key)
            self.intro_band.show()
            self.sfx.play("click", 0.5, 0.8)
        elif k == last:
            self.intro_dur = INTRO_TITLE_TIME
            self.intro_picture("title")
            self.intro_build_title()
            self.sfx.play("wave", 0.7, 1.0)
        else:
            self.intro_finish()

    def intro_build_studio(self):
        label = OnscreenText(text="A GAME BY", pos=(0, 0.2), scale=0.06, fg=(0.75, 0.82, 1, 1),
                             shadow=(0, 0, 0, 1), parent=self.intro_text_layer, mayChange=False)
        self.intro_slide_nodes.append(label)
        self.intro_label = label
        measure = TextNode("intro_measure")
        scale = 0.16
        widths = []
        for ch in INTRO_CREATOR:
            widths.append(measure.calcWidth("M") * 0.55 if ch == " " else measure.calcWidth(ch))
        total = sum(widths) * scale
        group = self.intro_text_layer.attachNewNode("intro_name")
        self.intro_slide_nodes.append(group)
        x = -total / 2
        index = 0
        for ch, w in zip(INTRO_CREATOR, widths):
            if ch != " ":
                t = TextNode("intro_letter")
                t.setText(ch)
                t.setTextColor(1.0, 0.86, 0.35, 1)
                t.setShadow(0.05, 0.05)
                t.setShadowColor(0, 0, 0, 1)
                np_ = group.attachNewNode(t)
                np_.setScale(scale)
                np_.setPos(x, 0, -0.06)
                np_.setColorScale(1, 1, 1, 0)
                self.intro_letters.append((np_, x, index))
                index += 1
            x += w * scale
        self.intro_name_group = group
        bar = CardMaker("intro_rule")
        bar.setFrame(-0.5, 0.5, -0.5, 0.5)
        self.intro_rule = self.intro_text_layer.attachNewNode(bar.generate())
        self.intro_rule.setPos(0, 0, -0.17)
        self.intro_rule.setScale(0.001, 1, 0.005)
        self.intro_rule.setColor(1.0, 0.78, 0.25, 1)
        self.intro_slide_nodes.append(self.intro_rule)
        self.intro_sweep = self.intro_text_layer.attachNewNode(bar.generate())
        self.intro_sweep.setPos(-2, 0, 0)
        self.intro_sweep.setScale(0.05, 1, 0.3)
        self.intro_sweep.setColor(1, 1, 1, 0.0)
        self.intro_slide_nodes.append(self.intro_sweep)
        self.intro_boomed = False

    def intro_build_title(self):
        specs = [("Wave Shooter", 0.15, 0.2, (1.0, 0.82, 0.3, 1), 0.3),
                 ("SURVIVE THE WAVES", -0.06, 0.07, (0.9, 0.92, 1.0, 1), 1.3),
                 ("Good luck, defender.", -0.24, 0.05, (0.75, 0.8, 0.9, 1), 2.2)]
        for text, z, scale, color, start in specs:
            holder = self.intro_text_layer.attachNewNode("intro_title")
            holder.setPos(0, 0, z)
            OnscreenText(text=text, pos=(0, 0), scale=scale, fg=color, shadow=(0, 0, 0, 1),
                         parent=holder, mayChange=False)
            self.intro_slide_nodes.append(holder)
            self.intro_title_items.append((holder, start))

    def intro_generate_next(self):
        for key in self.intro_keys:
            if key not in self.intro_tex:
                self.intro_tex[key] = self.paint_scene(key)
                return

    def intro_animate_studio(self, L):
        a = clamp((L - 0.4) / 0.6, 0.0, 1.0)
        self.intro_label.setColorScale(1, 1, 1, a)
        for np_, x, i in self.intro_letters:
            k = clamp((L - (1.0 + i * 0.075)) / 0.45, 0.0, 1.0)
            inv = (1.0 - k) ** 2
            np_.setColorScale(1, 1, 1, k)
            np_.setPos(x, 0, -0.06 + 0.12 * inv)
            np_.setScale(0.16 * (1.0 + 0.9 * inv))
        done = 1.0 + len(self.intro_letters) * 0.075 + 0.45
        if L >= done and not self.intro_boomed:
            self.intro_boomed = True
            self.sfx.play("boom", 0.5, 0.7)
        if self.intro_boomed:
            self.intro_name_group.setScale(1.0 + 0.012 * sin(L * 3.0))
        self.intro_rule.setScale(0.95 * smoothstep((L - done + 0.5) / 0.9) + 0.001, 1, 0.005)
        s = clamp((L - 2.9) / 0.7, 0.0, 1.0)
        self.intro_sweep.setPos(-1.4 + 2.8 * s, 0, -0.04)
        self.intro_sweep.setColor(1, 1, 1, 0.35 * sin(pi * s))

    def intro_animate_slide(self, L, D):
        p = L / D
        self.intro_pic.setScale(1.0 + 0.12 * p)
        self.intro_pic.setPos(self.intro_pan[0] * p, 0, self.intro_pan[1] * p)
        n = int(max(0.0, L - 0.8) * INTRO_TYPE_SPEED)
        txt = self.intro_full[:n]
        if txt != self.intro_text_cache:
            self.intro_text_cache = txt
            self.intro_story.setText(txt)
            if txt and txt[-1] not in " \n" and n % 3 == 0:
                self.sfx.play("hover", 0.12, random.uniform(1.4, 1.8))

    def intro_animate_title(self, L, D):
        p = L / D
        self.intro_pic.setScale(1.0 + 0.08 * p)
        for t, start in self.intro_title_items:
            k = clamp((L - start) / 0.7, 0.0, 1.0)
            t.setColorScale(1, 1, 1, k)
        if self.intro_title_items:
            self.intro_title_items[0][0].setScale(1.0 + 0.03 * sin(L * 2.5))

    def update_intro(self, dt):
        self.intro_generate_next()
        if self.intro_index < 0:
            self.intro_enter(0)
            if self.mode != "intro":
                return
        self.intro_local += dt
        L, D = self.intro_local, self.intro_dur
        if L >= D:
            self.intro_enter(self.intro_index + 1)
            if self.mode != "intro":
                return
            L, D = self.intro_local, self.intro_dur
        fade = clamp(min(L / INTRO_FADE, (D - L) / INTRO_FADE), 0.0, 1.0)
        self.intro_fade.setColor(0, 0, 0, 1.0 - fade)
        if self.intro_index == 0:
            self.intro_animate_studio(L)
        elif self.intro_index <= len(INTRO_SLIDES):
            self.intro_animate_slide(L, D)
        else:
            self.intro_animate_title(L, D)
        t = globalClock.getFrameTime()
        for e in self.intro_embers:
            e[2] += e[3] * dt
            if e[2] > 1.05:
                e[2] = -1.05
                e[1] = random.uniform(-1.8, 1.8)
            e[0].setPos(e[1] + sin(t * 0.8 + e[4]) * 0.05, 0, e[2])
            e[0].setColorScale(1, 1, 1, 0.35 + 0.65 * abs(sin(t * 2.0 + e[4])))

    def update_shop_preview(self, dt):
        self.shop_spin += dt
        a = self.getAspectRatio()
        dist = 2.2
        half = dist * tan(radians(29.0))
        x = (SHOP_W / 2.0) / a * half
        region_w = max(0.2, (2 * a - SHOP_W) / (2 * a) * 2 * half)
        sc = clamp(0.95 * region_w / 1.7, 0.25, 1.0)
        self.gun.setScale(sc)
        self.gun.setPos(x - 0.2 * sc, dist, -0.05 * sc)
        self.gun.setHpr(-90 + sin(self.shop_spin * 0.9) * 28, 8 + sin(self.shop_spin * 0.6) * 4, 0)

    def on_shop_key(self):
        if self.mode == "play":
            self.pause_game()
            self.open_shop("pause")
        elif self.mode == "paused" and self.screen == "pause":
            self.open_shop("pause")

    def update_best_text(self):
        self.set_text(self.best_text, "BEST SCORE  %d        BEST WAVE  %d\nMONEY  $%d" %
                      (self.cfg["high_score"], self.profile["best_wave"], self.profile["money"]))

    @property
    def W(self):
        return WEAPONS[self.cur]

    @property
    def mag(self):
        return self.ammo[self.cur][0]

    @mag.setter
    def mag(self, v):
        self.ammo[self.cur][0] = v

    @property
    def reserve(self):
        return self.ammo[self.cur][1]

    @reserve.setter
    def reserve(self, v):
        self.ammo[self.cur][1] = v

    def save(self):
        save_data(self.cfg, self.profile)

    def diff(self):
        return DIFFICULTY.get(self.cfg["difficulty"], DIFFICULTY["Normal"])

    def add_score(self, n):
        self.score += n
        if self.score > self.cfg["high_score"]:
            self.cfg["high_score"] = self.score

    def add_money(self, n):
        n = int(n)
        if n <= 0:
            return
        self.profile["money"] += n
        self.run_money += n
        self.money_gain += n
        self.money_gain_t = 1.4

    def give_ammo(self, frac):
        for wid, a in self.ammo.items():
            W = WEAPONS[wid]
            a[1] = min(W["reserve"] * 2, a[1] + int(ceil(W["mag"] * frac)))

    def sync_loadout(self, fresh=False):
        owned = [w for w in WEAPON_ORDER if w in self.profile["owned"]]
        self.loadout = owned
        if fresh:
            self.ammo = {}
            self.cur = self.profile["equipped"] if self.profile["equipped"] in owned else owned[0]
            self.last_weapon = None
        for w in owned:
            if w not in self.ammo:
                self.ammo[w] = [WEAPONS[w]["mag"], WEAPONS[w]["reserve"]]
        self.build_viewmodel(self.cur, self.profile["skin_of"].get(self.cur, "default"))

    def select_weapon(self, wid):
        if self.switching or wid == self.cur or wid not in self.ammo:
            return
        self.last_weapon = self.cur
        self.pending = wid
        self.switching = True
        self.swapped = False
        self.switch_t = 0.0
        self.reloading = False
        self.sfx.play("click", 0.7, 1.5)

    def on_wheel(self, direction):
        if self.mode != "play" or self.switching or len(self.loadout) < 2:
            return
        i = self.loadout.index(self.cur) if self.cur in self.loadout else 0
        self.select_weapon(self.loadout[(i + direction) % len(self.loadout)])

    def intro_waves(self):
        return INTRO_WAVES.get(self.cfg["difficulty"], INTRO_WAVES["Normal"])

    def new_types_for(self, w):
        return [k for k, v in self.intro_waves().items() if v == w and k != "grunt"]

    def is_boss_wave(self, w):
        return w > 0 and w % BOSS_EVERY == 0

    def next_wave_hint(self, w):
        parts = []
        new = self.new_types_for(w)
        if new:
            parts.append("NEW ENEMY: " + ", ".join(ENEMY_TYPES[k]["name"].upper() for k in new))
        if self.is_boss_wave(w):
            parts.append("BOSS WAVE")
        return "   ".join(parts)

    def cast_ray(self, o, d, max_t=90.0):
        best_t, hit, target, part, mult = max_t, None, None, None, 1.0
        for x0, x1, y0, y1, h in self.boxes:
            t = ray_box(o, d, (x0, y0, 0), (x1, y1, h))
            if t is not None and t < best_t:
                best_t, hit = t, "wall"
        if d.z < -1e-6:
            t = -o.z / d.z
            if 0 < t < best_t:
                best_t, hit = t, "wall"
        for e in self.enemies:
            if e.state == "spawn" or e.dying:
                continue
            for c, r, m, pt in e.hit_spheres():
                t = ray_sphere(o, d, c, r)
                if t is not None and t < best_t:
                    best_t, hit, target, part, mult = t, "enemy", e, pt, m
        return best_t, hit, target, part, mult

    def damage_enemy(self, e, amount, part="body"):
        died = e.damage_by(amount, part)
        if died:
            self.on_enemy_killed(e, part == "head")
        return died

    def explosion(self, pos, radius=4.5, source=None):
        c = Vec3(pos.x, pos.y, 1.0)
        self.particles.burst(c, 40, (1.0, 0.55, 0.1, 1), speed=9, size=0.16, life=0.7, gravity=6)
        self.particles.burst(c, 22, (0.35, 0.35, 0.35, 1), speed=4, size=0.3, life=1.0, gravity=-1.5)
        self.sfx.play("boom", 1.0, random.uniform(0.9, 1.1))
        pdmg = source.damage if source is not None else 40.0
        dp = sqrt((self.player_pos.x - pos.x) ** 2 + (self.player_pos.y - pos.y) ** 2)
        self.shake = max(self.shake, clamp(1.3 - dp / 18.0, 0.1, 1.3))
        if self.player_alive and dp < radius and self.player_pos.z < 2.5:
            self.hurt_player(pdmg * (1.0 - 0.8 * dp / radius))
        for e in list(self.enemies):
            if e is source or e.dying or e.state == "spawn":
                continue
            ep = e.root.getPos()
            de = sqrt((ep.x - pos.x) ** 2 + (ep.y - pos.y) ** 2)
            if de < radius:
                self.damage_enemy(e, 90.0 * (1.0 - 0.7 * de / radius), "body")

    def detonate(self, e):
        if e.exploded:
            return
        e.exploded = True
        if e in self.enemies:
            self.enemies.remove(e)
        self.explosion(e.root.getPos(), source=e)
        e.root.removeNode()

    def spit(self, e, pos, dist):
        o = Vec3(pos.x, pos.y, pos.z + 1.9 * e.scale)
        pp = self.player_pos
        speed = 15.0
        t = dist / speed
        v = Vec3(pp.x + self.vel.x * t * 0.6 - o.x, pp.y + self.vel.y * t * 0.6 - o.y, pp.z + 1.1 - o.z)
        if v.length() < 0.1:
            return
        v.normalize()
        v *= speed
        self.projectiles.spawn(o, v, e.damage)
        self.sfx.play("spit", 0.7, random.uniform(0.9, 1.1))

    def update_menu(self, dt):
        self.menu_angle += dt * 7
        a = radians(self.menu_angle)
        r = self.map["half"] * 0.78
        self.camera.setPos(cos(a) * r, sin(a) * r, 7.5 + self.map["half"] * 0.12)
        self.camera.lookAt(0, 0, 2.0)
        self.camLens.setFov(75)
        self.sky.setPos(self.camera.getPos(self.render))
        self.particles.update(dt)

    def update_play(self, dt):
        mdx, mdy = self.read_mouse(dt)
        self.update_player(dt)
        self.update_weapon(dt, mdx, mdy)
        self.update_world(dt)
        self.update_waves(dt)
        self.update_camera(dt)
        self.update_hud(dt)
        self.gun_dr.setActive(not self.scoped)

    def update_dead(self, dt):
        self.update_world(dt)
        self.death_roll += (38 - self.death_roll) * min(1, 3 * dt)
        self.eye_z += (0.35 - self.eye_z) * min(1, 4 * dt)
        self.shake = max(0.0, self.shake - dt * 3)
        self.hurt_flash = max(self.hurt_flash, 0.5)
        self.update_camera(dt)
        self.update_hud(dt)
        self.dead_timer -= dt
        if self.dead_timer <= 0 and self.screen != "dead":
            self.set_text(self.dead_stats,
                          "Score %d     Wave %d     Kills %d\nBest %d     Earned $%d     Money $%d" %
                          (self.score, self.wave, self.kills, self.cfg["high_score"],
                           self.run_money, self.profile["money"]))
            self.set_hud_visible(False)
            self.show_screen("dead")

    def update_world(self, dt):
        for e in list(self.enemies):
            if not e.dying and e in self.enemies:
                e.update(dt)
        for e in list(self.corpses):
            if not e.update(dt):
                e.root.removeNode()
                self.corpses.remove(e)
        self.update_pickups(dt)
        self.projectiles.update(dt)
        self.particles.update(dt)
        self.tracers.update(dt)
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0
        if self.money_gain_t > 0:
            self.money_gain_t -= dt
            if self.money_gain_t <= 0:
                self.money_gain = 0
        if self.flash_t > 0:
            self.flash_t -= dt
            k = max(0.0, self.flash_t / 0.055)
            self.muzzle_light.setColor(Vec4(3.0 * k, 2.1 * k, 1.0 * k, 1))
            if self.flash_t <= 0:
                self.muzzle_flash.hide()
        elif self.muzzle_light.getColor()[0] != 0:
            self.muzzle_light.setColor(Vec4(0, 0, 0, 1))

    def read_mouse(self, dt):
        if self.mouse_skip > 0:
            self.mouse_skip -= 1
            self.center_mouse()
            self.mdx = self.mdy = 0.0
            return 0.0, 0.0
        cx, cy = self.win.getXSize() // 2, self.win.getYSize() // 2
        md = self.win.getPointer(0)
        dx, dy = md.getX() - cx, md.getY() - cy
        if not self.win.movePointer(0, cx, cy):
            dx = dy = 0
        s = self.cfg["smoothing"]
        a = 1.0 - (s ** (dt * 60)) if s > 0 else 1.0
        self.mdx += (dx - self.mdx) * a
        self.mdy += (dy - self.mdy) * a
        sens = 0.07 * self.cfg["sensitivity"]
        sens *= 1 + (self.cfg["ads_sens"] - 1) * self.ads_t
        sens *= 1 - (1 - self.W["zoom"]) * self.ads_t * 0.7
        self.heading -= self.mdx * sens
        inv = -1 if self.cfg["invert_y"] else 1
        self.pitch = clamp(self.pitch - self.mdy * sens * inv, -88, 88)
        return self.mdx, self.mdy

    def update_player(self, dt):
        W = self.W
        mw = self.mouseWatcherNode

        def edge(name, is_down):
            was = self.prev_keys.get(name, False)
            self.prev_keys[name] = is_down
            return is_down and not was

        if edge("space", mw.isButtonDown(KeyboardButton.space())):
            self.jump_buf = 0.13
        if edge("r", self.down("r")):
            self.start_reload()
        for i, wid in enumerate(self.loadout):
            if i < 9 and edge("n%d" % (i + 1), self.down(str(i + 1))):
                self.select_weapon(wid)
        if edge("q", self.down("q")) and self.last_weapon in self.ammo:
            self.select_weapon(self.last_weapon)

        hr = radians(self.heading)
        fwd = Vec2(-sin(hr), cos(hr))
        rgt = Vec2(cos(hr), sin(hr))
        wish = Vec2(0, 0)
        if self.down("w"):
            wish += fwd
        if self.down("s"):
            wish -= fwd
        if self.down("d"):
            wish += rgt
        if self.down("a"):
            wish -= rgt
        moving = wish.lengthSquared() > 0
        if moving:
            wish.normalize()
        shift = mw.isButtonDown(KeyboardButton.lshift()) or mw.isButtonDown(KeyboardButton.rshift())
        ads = (self.ads_held or self.ads_toggled) and not self.switching
        sprinting = shift and self.down("w") and not ads and moving
        speed = SPRINT_SPEED if sprinting else WALK_SPEED
        speed *= W["move"]
        if ads:
            speed *= 0.6
        target = wish * speed

        steps = max(1, ceil(dt / (1 / 90)))
        h = dt / steps
        landed = 0.0
        for _ in range(steps):
            landed = max(landed, self.step_player(h, target, moving))
        self.hspeed = self.vel.length()

        self.ads_t += ((1.0 if ads else 0.0) - self.ads_t) * min(1, 12 * dt)
        self.sprint_t += ((1.0 if sprinting else 0.0) - self.sprint_t) * min(1, 8 * dt)
        self.scoped = bool(W["scope"] and self.ads_t > 0.92 and not self.switching)
        side = self.vel.dot(rgt) / SPRINT_SPEED
        self.lean += (-side * 2.0 - self.lean) * min(1, 8 * dt)

        if landed > 4:
            self.land_dip = min(0.22, landed * 0.016)
            self.shake = max(self.shake, min(0.5, landed * 0.04))
            self.sfx.play("land", min(1, 0.4 + landed * 0.05))
        self.land_dip = max(0.0, self.land_dip - dt * 1.4)

        grounded_move = self.on_ground and self.hspeed > 0.8
        self.bob_amp += ((1.0 if grounded_move else 0.0) - self.bob_amp) * min(1, 8 * dt)
        if grounded_move:
            self.bob_phase += self.hspeed * dt * 1.5
            self.step_accum += self.hspeed * dt
            stride = 2.8 if sprinting else 2.1
            if self.step_accum >= stride:
                self.step_accum = 0.0
                self.sfx.play("step", 0.35 if not sprinting else 0.5, random.uniform(0.85, 1.15))

        if self.switching:
            self.switch_t += dt / 0.42
            if self.switch_t >= 0.5 and not self.swapped:
                self.swapped = True
                self.cur = self.pending
                self.build_viewmodel(self.cur, self.profile["skin_of"].get(self.cur, "default"))
                self.bloom_spread = 0.0
                self.ramp_t = 0.0
            if self.switch_t >= 1.0:
                self.switching = False

        W = self.W
        self.fire_cd -= dt
        self.bloom_spread = max(0.0, self.bloom_spread - dt * 5)
        if self.reloading:
            self.reload_t -= dt
            if self.reload_t <= 0:
                self.reloading = False
                take = min(W["mag"] - self.mag, self.reserve)
                self.mag += take
                self.reserve -= take

        firing = mw.isButtonDown(MouseButton.one())
        if not firing:
            self.fire_lock = False
        if firing and not self.prev_fire:
            self.fire_buf = 0.18
        self.prev_fire = firing
        self.fire_buf = max(0.0, self.fire_buf - dt)
        if W["ramp"]:
            hold = (firing and not self.fire_lock and not self.reloading and not sprinting
                    and not self.switching and self.mag > 0)
            self.ramp_t = clamp(self.ramp_t + (dt / W["ramp"] if hold else -dt * 1.5), 0.0, 1.0)
            self.eff_delay = W["delay"] * (1 + 2.0 * (1 - self.ramp_t))
        else:
            self.eff_delay = W["delay"]
        want = (firing and not self.fire_lock) if W["auto"] else (self.fire_buf > 0 and not self.fire_lock)
        if want and self.fire_cd <= 0 and not self.reloading and not sprinting and not self.switching:
            self.fire_buf = 0.0
            if self.mag > 0:
                self.fire()
            else:
                self.fire_cd = 0.25
                self.sfx.play("empty", 0.6)
                self.start_reload()

    def step_player(self, h, target, moving):
        on = self.on_ground
        dv = target - self.vel
        l = dv.length()
        if moving:
            a = (GROUND_ACCEL if on else AIR_ACCEL) * h
        else:
            a = (GROUND_FRICTION if on else AIR_ACCEL * 0.3) * h
        if l <= a:
            self.vel = Vec2(target)
        else:
            self.vel += dv * (a / l)

        pos = self.player_pos
        bx, by = pos.x, pos.y
        pos.x += self.vel.x * h
        pos.y += self.vel.y * h
        resolve_circle_boxes(pos, PLAYER_RADIUS, self.boxes, pos.z)
        mx, my = pos.x - bx - self.vel.x * h, pos.y - by - self.vel.y * h
        ml = sqrt(mx * mx + my * my)
        if ml > 1e-6:
            nx, ny = mx / ml, my / ml
            vn = self.vel.x * nx + self.vel.y * ny
            if vn < 0:
                self.vel.x -= nx * vn
                self.vel.y -= ny * vn

        self.coyote = max(0.0, self.coyote - h)
        self.jump_buf = max(0.0, self.jump_buf - h)
        if self.jump_buf > 0 and (on or self.coyote > 0):
            self.vz = JUMP_SPEED
            self.on_ground = False
            self.coyote = 0.0
            self.jump_buf = 0.0
            on = False

        g = GRAVITY * (1.45 if self.vz < 0 else 1.0)
        self.vz -= g * h
        pos.z += self.vz * h
        ground = self.ground_height(pos.x, pos.y, pos.z - self.vz * h)
        impact = 0.0
        if pos.z <= ground and self.vz <= 0:
            if not on:
                impact = -self.vz
            pos.z = ground
            self.vz = 0.0
            self.on_ground = True
            self.coyote = 0.1
        else:
            self.on_ground = False
        return impact

    def update_weapon(self, dt, mdx, mdy):
        W = self.W
        spec = self.vm
        self.gun_kick = max(0.0, self.gun_kick - dt * 9)
        self.recoil_pitch -= self.recoil_pitch * min(1, 9 * dt)
        self.recoil_yaw -= self.recoil_yaw * min(1, 9 * dt)

        tx = clamp(-mdx * 0.0016, -0.05, 0.05)
        tz = clamp(mdy * 0.0016, -0.05, 0.05)
        k = min(1, 10 * dt)
        self.sway.x += (tx - self.sway.x) * k
        self.sway.y += (tz - self.sway.y) * k

        hip = Vec3(*spec["hip"])
        ads = Vec3(0.0, spec["ads"][0], -spec["ads"][1])
        base = hip + (ads - hip) * self.ads_t
        bob = self.bob_amp * (1 - 0.7 * self.ads_t) * (1 if self.cfg["head_bob"] else 0.3)
        pos = Vec3(base)
        sw = 1 - 0.8 * self.ads_t
        pos.x += self.sway.x * sw + sin(self.bob_phase) * 0.012 * bob
        pos.z += self.sway.y * sw + abs(sin(self.bob_phase)) * 0.012 * bob
        pos.y -= self.gun_kick * 0.05 * (0.5 + 0.5 * W["recoil"])
        pos.z += self.gun_kick * 0.006
        pitch = self.gun_kick * (2.0 + 1.5 * W["recoil"])
        roll = 0.0
        heading = 0.0
        if self.reloading:
            prog = 1 - self.reload_t / W["reload"]
            dip = sin(clamp(prog, 0, 1) * pi)
            pos.z -= 0.16 * dip
            pos.x -= 0.04 * dip
            roll = 28 * dip
            pitch -= 12 * dip
        if self.switching:
            dip = sin(clamp(self.switch_t, 0, 1) * pi)
            pos.z -= 0.28 * dip
            pitch -= 28 * dip
            roll += 10 * dip
        if self.sprint_t > 0.01:
            s = self.sprint_t
            pos.x += 0.06 * s
            pos.z -= 0.07 * s
            heading += 22 * s
            pitch -= 12 * s
            pos.z += abs(sin(self.bob_phase * 1.1)) * 0.02 * s
        self.gun.setPos(pos)
        self.gun.setHpr(heading, pitch, roll)

    def update_camera(self, dt):
        W = self.W
        t = globalClock.getFrameTime()
        pos = self.player_pos
        target = pos.z + EYE_HEIGHT
        if self.player_alive and self.on_ground:
            self.eye_z += (target - self.eye_z) * min(1, 20 * dt)
        elif self.player_alive:
            self.eye_z = target
        bobz = sin(self.bob_phase * 2) * 0.03 * self.bob_amp * (1 if self.cfg["head_bob"] else 0)
        self.camera.setPos(pos.x, pos.y, self.eye_z + bobz - self.land_dip)

        amp = self.shake * self.cfg["screen_shake"]
        self.shake = max(0.0, self.shake - dt * 3.2)
        jh = random.uniform(-1, 1) * amp * 1.3
        jp = random.uniform(-1, 1) * amp * 1.3
        jr = random.uniform(-1, 1) * amp * 1.8
        if W["scope"]:
            jh += sin(t * 1.3) * 0.08 * self.ads_t
            jp += sin(t * 0.9 + 1.0) * 0.07 * self.ads_t
        roll = self.lean + sin(self.bob_phase) * 0.35 * self.bob_amp + jr + self.death_roll
        self.camera.setHpr(self.heading + self.recoil_yaw + jh, self.pitch + self.recoil_pitch + jp, roll)

        fov = self.cfg["fov"]
        fov = fov * (1 - (1 - W["zoom"]) * self.ads_t) + 7 * self.sprint_t
        self.camLens.setFov(fov)
        self.sky.setPos(self.camera.getPos(self.render))

    def update_hud(self, dt):
        W = self.W
        hp = self.health
        low = hp <= 30
        self.hp_bar.set(hp / 100.0, (1.0, 0.25, 0.2, 1) if low else (0.2, 0.85, 0.35, 1))
        self.set_text(self.hp_text, "HP  %d" % hp)
        self.set_text(self.weapon_text, W["short"])
        self.set_text(self.ammo_text, "RELOADING" if self.reloading else str(self.mag))
        self.set_text(self.reserve_text, "/ %d" % self.reserve)
        parts = []
        for i, w in enumerate(self.loadout):
            tag = "%d %s" % (i + 1, WEAPONS[w]["short"])
            parts.append("[%s]" % tag if w == self.cur else tag)
        self.set_text(self.loadout_text, "   ".join(parts))
        self.set_text(self.score_text, "SCORE  %d" % self.score)
        money = "$ %d" % self.profile["money"]
        if self.money_gain_t > 0 and self.money_gain > 0:
            money += "   +%d" % self.money_gain
        self.set_text(self.money_text, money)
        mult = min(1 + 0.25 * (self.combo - 1), 3.0)
        self.set_text(self.combo_text, "COMBO x%.2f" % mult if self.combo > 1 else "")
        self.set_text(self.wave_text, "WAVE  %d" % self.wave)
        if self.wave_state == "active":
            self.set_text(self.enemy_text, "Enemies: %d" % (len(self.enemies) + len(self.spawn_queue)))
        else:
            txt = "Next wave in %d" % max(0, ceil(self.wave_timer))
            if self.next_hint:
                txt += "\n" + self.next_hint
            self.set_text(self.enemy_text, txt)

        if self.reloading:
            self.reload_bar.root.show()
            self.reload_bar.set(1 - self.reload_t / W["reload"])
        else:
            self.reload_bar.root.hide()

        if self.banner_t > 0:
            self.banner_t -= dt
            a = clamp(min(self.banner_t, self.banner_dur - self.banner_t) * 3, 0, 1)
            self.set_text(self.banner, self.banner_text)
            self.set_text(self.sub_banner, self.banner_sub)
            self.banner.setFg((1, 0.9, 0.3, a))
            self.sub_banner.setFg((0.9, 0.9, 0.95, a))
        else:
            self.set_text(self.banner, "")
            self.set_text(self.sub_banner, "")

        spread = self.current_spread() if self.player_alive else 0
        gap = 0.012 + spread * 0.011
        self.place_crosshair(gap, (1 - self.ads_t) if self.player_alive else 0)
        ra = self.ads_t if (self.player_alive and not W["scope"]) else 0.0
        if ra > 0.03:
            self.ads_reticle.show()
            self.ads_reticle.setColorScale(1, 1, 1, ra)
        else:
            self.ads_reticle.hide()
        if self.scoped and self.player_alive:
            self.scope_node.show()
        else:
            self.scope_node.hide()
        if self.hit_t > 0:
            self.hit_t -= dt
            self.hitmarker.show()
        else:
            self.hitmarker.hide()

        self.hurt_flash = max(0.0, self.hurt_flash - dt * 1.3)
        pulse = 0.0
        if low and self.player_alive:
            pulse = (0.30 + 0.12 * sin(globalClock.getFrameTime() * 6)) * (30 - hp) / 30 + 0.12
        self.hurt_overlay.setColorScale(1, 1, 1, clamp(max(self.hurt_flash, pulse), 0, 1))

def asin_safe(x):
    from math import asin
    return asin(clamp(x, -1.0, 1.0))


if __name__ == "__main__":
    FPSGame().run()


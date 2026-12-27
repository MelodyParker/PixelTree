import board
import neopixel
import asyncio
from bisect import bisect_left, bisect_right
import math
import requests
import random
import time
from effects_engine.Effect import Effect
from effects_engine.Effects_Engine import Effects_Engine
import json

from quart import Quart, Response, jsonify, request
from quart_cors import cors

app = Quart(__name__)
app.url_map.strict_slashes = False
app = cors(
    app,
    allow_origin="*",
    allow_headers=["Content-Type", "Accept"],
    allow_methods=["GET", "POST", "OPTIONS"],
)

# Configure the system variables
PIXEL_PIN = board.D13       # GPIO pin used
NUM_PIXELS = 250             # Number of NeoPixels in your strip
BRIGHTNESS = 0.2             # Set brightness level (0.0 to 1.0)

MIN_X = 0.1
MAX_X = 0.9

MIN_Y = 0.06
MAX_Y = 0.91

MIN_Z = 0.1
MAX_Z = 1.77




# Initialize the NeoPixel strip
pixels = neopixel.NeoPixel(
    PIXEL_PIN, 
    NUM_PIXELS, 
    brightness=BRIGHTNESS, 
    auto_write=False,
    pixel_order=neopixel.RGB
)
pixel_data = {}
with open("pixels.json", "r") as f:
    pixel_data = json.load(f)

pixel_data = {i: data for i, data in enumerate(pixel_data)}

# Define custom color tuples (Green, Red, Blue)
RED = (0, 255, 0)
GREEN = (255, 0, 0)
BLUE = (0, 0, 255)
PINK = (0, 255, 127)
CLEAR = (0, 0, 0)

def hsv_to_grb(h, s, v):
    # Chroma, and matching variables based on HSV math
    c = v * s
    x = c * (1 - abs((h / 60.0) % 2 - 1))
    m = v - c

    # Determine sector on the hue hexagon
    if 0 <= h < 60:
        r, g, b = c, x, 0
    elif 60 <= h < 120:
        r, g, b = x, c, 0
    elif 120 <= h < 180:
        r, g, b = 0, c, x
    elif 180 <= h < 240:
        r, g, b = 0, x, c
    elif 240 <= h < 300:
        r, g, b = x, 0, c
    else: # 300 <= h < 360
        r, g, b = c, 0, x

    # Add match value m and scale to 8-bit [0, 255]
    return (
        int((g + m) * 255),
        int((r + m) * 255),
        int((b + m) * 255)
    )

_INV_255 = 1.0 / 255.0

def gamma_correct(color):
    # A standard gamma value for NeoPixels (gamma = 3)
    r, g, b = color
    rf = r * _INV_255
    gf = g * _INV_255
    bf = b * _INV_255
    return (
        int(rf * rf * rf * 255.0),
        int(gf * gf * gf * 255.0),
        int(bf * bf * bf * 255.0),
    )


def lerp(low, high, prop):
    return low + (high - low) * prop 


print("Starting stuff")

engine = Effects_Engine(pixels)

@engine.register_effect_factory("off", name="All Off", description="Turns off all LEDs", params=[])
class OffEffect(Effect):
    @staticmethod
    async def run(pixels, *args, **kwargs):
        pixels.fill((0, 0, 0))
        pixels.show()

@engine.register_effect_factory("glitch", name="Glitch", description="Noisy glitches", params=[
    {"type": "list color", "name": "Colors", "varname":"colors"},
    {"type": "number", "default": "1", "name": "Speed", "varname": "speed"}
])
class Glitch(Effect):
    @staticmethod
    async def run(pixels, colors, speed, *args, **kwargs):
        while True:
            for i in range(NUM_PIXELS):
                pixels[i] = gamma_correct(random.choice(colors))
            pixels.show()
            await asyncio.sleep(1 / speed)

@engine.register_effect_factory("fill-red", name="Fill Red", description="Colors all LEDs red", params=[])
class FillRedEffect(Effect):
    @staticmethod
    async def run(pixels, *args, **kwargs):
        pixels.fill((255, 0, 0))
        pixels.show()

@engine.register_effect_factory("fill-rgb", name="Fill RGB", 
                                description="Colors all LEDs with the specified RGB color",
                                params=[{"type": "color", "name": "Color", "varname": "rgb"}])
class FillRGBEffect(Effect):
    @staticmethod
    async def run(pixels, rgb, *args, **kwargs):
        # r, g, b = rgb
        pixels.fill(gamma_correct(rgb))
        pixels.show()

@engine.register_effect_factory("flash-colors", name="Flash Colors",
                                description="Flashes all pixels with the given colors",
                                params=[{"type": "list_N color", "name": "Colors", "varname": "colors"}, 
                                        {"type": "list_N number", "name": "Durations", "varname": "durations"}])
class FlashColorsEffect(Effect):
    @staticmethod
    async def run(pixels, colors, durations, *args, **kwargs):
        steps = [(tuple(c), d) for c, d in zip(colors, durations)]
        if not steps:
            return
        if len(steps) == 1:
            pixels.fill(steps[0][0])
            pixels.show()
            return

        monotonic = time.monotonic
        next_switch = monotonic()
        while True:
            for color, duration in steps:
                pixels.fill(color)
                pixels.show()
                next_switch += duration
                sleep_for = next_switch - monotonic()
                if sleep_for > 0:
                    await asyncio.sleep(sleep_for)
                else:
                    next_switch = monotonic()
                    await asyncio.sleep(0)

@engine.register_effect_factory("move-up", name="Move Up",
                                description="Travels up pixels spatially",
                                params=[{"type": "number", "name": "Duration", "varname": "duration"}])
class MoveUp(Effect):
    @staticmethod
    async def run(pixels, duration, *args, **kwargs):
        sorted_pixels = sorted(
            ((loc["z"], pixel_num) for pixel_num, loc in pixel_data.items()),
            key=lambda item: item[0],
        )
        num_pixels = len(sorted_pixels)
        if num_pixels == 0:
            return
        if duration <= 0:
            pixels.fill((255, 255, 255))
            pixels.show()
            return

        start_z_level = MIN_Z
        z_span = MAX_Z - MIN_Z
        white = (255, 255, 255)
        black = (0, 0, 0)
        monotonic = time.monotonic

        pixels.fill(black)
        pixels.show()
        cycle_start = monotonic()
        next_idx = 0

        while True:
            elapsed = monotonic() - cycle_start
            if elapsed >= duration:
                cycle_start = monotonic()
                pixels.fill(black)
                pixels.show()
                next_idx = 0
                await asyncio.sleep(0)
                continue

            z_level = start_z_level + (elapsed / duration) * z_span
            changed = False
            while next_idx < num_pixels and sorted_pixels[next_idx][0] <= z_level:
                pixels[sorted_pixels[next_idx][1]] = white
                next_idx += 1
                changed = True

            if changed:
                pixels.show()
                await asyncio.sleep(0)
            else:
                if next_idx < num_pixels:
                    wake_offset = ((sorted_pixels[next_idx][0] - start_z_level) / z_span) * duration
                    if wake_offset > duration:
                        wake_offset = duration
                else:
                    wake_offset = duration
                sleep_for = (cycle_start + wake_offset) - monotonic()
                await asyncio.sleep(sleep_for if sleep_for > 0 else 0)


@engine.register_effect_factory("vertical-gradient", name="Vertical Gradient", description="Vertical gradient between given colors", params=[
    {"type": "list color", "name": "Colors", "varname":"colors"},
    {"type": "bool", "name": "Move", "varname": "move"},
    {"type": "number", "default": "1", "name": "Direction (positive = forward)", "varname": "direction"},
    {"type": "number", "default": "1", "name": "Duration", "varname": "duration"}
])
class VerticalGradient(Effect):
    @staticmethod
    async def run(pixels, colors, move=False, direction=1, duration=1):
        palette = list(reversed(colors))
        num_colors = len(palette)
        if num_colors == 0:
            return
        if num_colors == 1:
            pixels.fill(gamma_correct(palette[0]))
            pixels.show()
            return

        vertical_distance = MAX_Z - MIN_Z
        inv_vertical = 1.0 / vertical_distance
        num_pixels = len(pixels)

        if not move or direction == 0 or duration == 0:
            max_idx = num_colors - 1
            frame = [(0, 0, 0)] * num_pixels
            for pixel_num, location in pixel_data.items():
                num = ((location["z"] - MIN_Z) * inv_vertical) * max_idx
                color_1 = int(num)
                if color_1 < 0:
                    color_1 = 0
                elif color_1 > max_idx:
                    color_1 = max_idx
                color_2 = color_1 + 1 if color_1 < max_idx else max_idx
                frac = num - color_1
                if frac < 0.0:
                    frac = 0.0
                elif frac > 1.0:
                    frac = 1.0
                r1, g1, b1 = palette[color_1]
                r2, g2, b2 = palette[color_2]
                frame[pixel_num] = gamma_correct((lerp(r1, r2, frac), lerp(g1, g2, frac), lerp(b1, b2, frac)))
            pixels[:] = frame
            pixels.show()
            return

        palette.append(palette[0])
        num_segments = len(palette) - 1
        lut_size = 2048
        while lut_size < num_segments * 256 and lut_size < 8192:
            lut_size <<= 1
        lut_mask = lut_size - 1
        inv_lut = 1.0 / lut_size

        lut = [None] * lut_size
        for k in range(lut_size):
            num = (k * inv_lut) * num_segments
            color_1 = int(num)
            color_2 = color_1 + 1 if color_1 < num_segments else color_1
            frac = num - color_1
            r1, g1, b1 = palette[color_1]
            r2, g2, b2 = palette[color_2]
            lut[k] = gamma_correct((lerp(r1, r2, frac), lerp(g1, g2, frac), lerp(b1, b2, frac)))

        base_indices = [0] * num_pixels
        for pixel_num, location in pixel_data.items():
            base_indices[pixel_num] = int(((location["z"] - MIN_Z) * inv_vertical) * lut_size) & lut_mask

        monotonic = time.monotonic
        start_time = monotonic()
        speed = direction / duration
        last_shift = None

        while True:
            phase = ((monotonic() - start_time) * speed) % 1.0
            shift = int(phase * lut_size) & lut_mask
            if shift != last_shift:
                last_shift = shift
                pixels[:] = [lut[(b + shift) & lut_mask] for b in base_indices]
                pixels.show()
            await asyncio.sleep(0)

@engine.register_effect_factory("snow", name="Snow", description="Snow effect", params=[
    {"type": "color", "name": "Color", "varname":"color"},
    {"type": "number", "default": "0.23", "name": "Radius", "varname": "radius"},
    {"type": "number", "default": "0.5", "name": "Average Time", "varname": "avg_time"},
    {"type": "number", "default": "0.08", "name": "Std Dev Time", "varname": "std_dev_time"},
    {"type": "number", "default": "0.3", "name": "Speed", "varname": "fall_speed"}
])
class Snow(Effect):
    @staticmethod
    async def run(pixels, color, radius, avg_time, std_dev_time, fall_speed):
        if radius <= 0:
            pixels.fill((0, 0, 0))
            pixels.show()
            return

        radius_2 = radius * radius
        inv_radius = 1.0 / radius
        spawn_z = MAX_Z + radius
        despawn_z = MIN_Z - radius

        x_mean = (MAX_X + MIN_X) / 2
        x_std = (MAX_X - MIN_X) / 4
        y_mean = (MAX_Y + MIN_Y) / 2
        y_std = (MAX_Y - MIN_Y) / 4

        cr, cg, cb = color
        lut_size = 1024
        lut_scale = inv_radius * lut_size
        inv_lut = 1.0 / lut_size
        color_lut = [
            gamma_correct((lerp(cr, 0, i * inv_lut), lerp(cg, 0, i * inv_lut), lerp(cb, 0, i * inv_lut)))
            for i in range(lut_size + 1)
        ]

        sqrt = math.sqrt
        gauss = random.gauss
        monotonic = time.monotonic

        # Pre-extract pixel coordinates sorted by z for fast vertical slice lookup
        sorted_pixels = sorted(
            ((pixel_num, loc["x"], loc["y"], loc["z"]) for pixel_num, loc in pixel_data.items()),
            key=lambda p: p[3],
        )
        num_pixels = len(sorted_pixels)
        pixel_indices = [p[0] for p in sorted_pixels]
        pixel_coords = [(p[1], p[2], p[3]) for p in sorted_pixels]
        pixel_z = [p[3] for p in sorted_pixels]

        black = (0, 0, 0)
        pixels.fill(black)
        pixels.show()
        prev_lit = []

        now = monotonic()
        last_frame_time = now
        last_snow_fall = now
        next_snow_fall_duration = gauss(avg_time, std_dev_time)
        active_snowflakes = [(gauss(x_mean, x_std), gauss(y_mean, y_std), spawn_z)]

        while True:
            now = monotonic()
            dt = now - last_frame_time
            last_frame_time = now
            fall_step = fall_speed * dt

            if now - last_snow_fall >= next_snow_fall_duration:
                active_snowflakes.append((gauss(x_mean, x_std), gauss(y_mean, y_std), spawn_z))
                last_snow_fall = now
                next_snow_fall_duration = gauss(avg_time, std_dev_time)

            # Because color and radius are identical for all snowflakes and gamma_correct(lerp(...))
            # decreases monotonically with distance, max-per-channel equals the color of the closest flake.
            min_dist_2 = [radius_2] * num_pixels
            lit_indices = []
            next_snowflakes = []

            for sx, sy, sz in active_snowflakes:
                lo = bisect_left(pixel_z, sz - radius)
                hi = bisect_right(pixel_z, sz + radius)
                for idx in range(lo, hi):
                    px, py, pz = pixel_coords[idx]
                    best = min_dist_2[idx]
                    dx = sx - px
                    dx2 = dx * dx
                    if dx2 >= best:
                        continue
                    dy = sy - py
                    d2 = dx2 + dy * dy
                    if d2 >= best:
                        continue
                    dz = sz - pz
                    d2 += dz * dz
                    if d2 < best:
                        if best == radius_2:
                            lit_indices.append(idx)
                        min_dist_2[idx] = d2
                sz -= fall_step
                if sz >= despawn_z:
                    next_snowflakes.append((sx, sy, sz))

            active_snowflakes = next_snowflakes

            if prev_lit or lit_indices:
                for idx in prev_lit:
                    if min_dist_2[idx] == radius_2:
                        pixels[pixel_indices[idx]] = black
                for idx in lit_indices:
                    pixels[pixel_indices[idx]] = color_lut[int(sqrt(min_dist_2[idx]) * lut_scale)]
                prev_lit = lit_indices
                pixels.show()

            await asyncio.sleep(0)


@engine.register_effect_factory("move-left", name="Move Left",
                                description="Travels left through pixels spatially",
                                params=[])
class MoveLeft(Effect):
    @staticmethod
    async def run(pixels, *args, **kwargs):
        sorted_indices = [p for p, _ in sorted(pixel_data.items(), key=lambda item: item[1]["x"])]
        white = (255, 255, 255)
        pixels.fill((0, 0, 0))
        for pixel in sorted_indices:
            pixels[pixel] = white
            pixels.show()
            await asyncio.sleep(0)

@engine.register_effect_factory("move-backward", name="Move Backward",
                                description="Travels backward through pixels spatially",
                                params=[])
class MoveForward(Effect):
    @staticmethod
    async def run(pixels, *args, **kwargs):
        sorted_indices = [p for p, _ in sorted(pixel_data.items(), key=lambda item: item[1]["y"])]
        white = (255, 255, 255)
        pixels.fill((0, 0, 0))
        for pixel in sorted_indices:
            pixels[pixel] = white
            pixels.show()
            await asyncio.sleep(0)

@engine.register_effect_factory("alternating-colors", name="Alternate Colors",
                                description="Alternates pixels with the given colors",
                                params=[{"type": "list color", "name": "Colors"},
                                        {"type": "bool", "default": "false", "name": "Move?", "varname": "move"},
                                        {"type": "number", "default": "1", "name": "Direction (positive = forward)", "varname": "direction"},
                                        {"type": "number", "default": "1", "name": "Duration", "varname": "duration"}])
class AlternatingColorsEffect(Effect):
    @staticmethod
    # direction 1 means forwards, direction -1 means backwards
    async def run(pixels, colors, move=False, direction=1, duration=1, *args, **kwargs):
        num_colors = len(colors)
        if num_colors == 0:
            return
        num_pixels = len(pixels)
        palette = [gamma_correct(c) for c in colors]
        repeated_palette = palette * ((num_pixels // num_colors) + 2)

        if not move or num_colors == 1 or direction == 0:
            pixels[:] = repeated_palette[:num_pixels]
            pixels.show()
            return

        monotonic = time.monotonic
        next_switch = monotonic()
        offset = 0
        while True:
            start = int(offset) % num_colors
            pixels[:] = repeated_palette[start : start + num_pixels]
            pixels.show()
            offset -= direction
            next_switch += duration
            sleep_for = next_switch - monotonic()
            if sleep_for > 0:
                await asyncio.sleep(sleep_for)
            else:
                next_switch = monotonic()
                await asyncio.sleep(0)

@engine.register_effect_factory("gradient", name="Gradient", description="Gradient between given colors", params=[
    {"type": "list color", "name": "Colors", "varname":"colors"},
    {"type": "bool", "name": "Move", "varname": "move"},
    {"type": "number", "default": "1", "name": "Direction (positive = forward)", "varname": "direction"},
    {"type": "number", "default": "1", "name": "Duration", "varname": "duration"}
])
class GradientEffect(Effect):
    @staticmethod
    async def run(pixels, colors, move=False, direction=1, duration=1):
        num_colors = len(colors)
        if num_colors == 0:
            return
        num_pixels = len(pixels)
        if num_colors == 1:
            pixels.fill(gamma_correct(colors[0]))
            pixels.show()
            return

        max_idx = num_colors - 1
        inv_pixels = max_idx / num_pixels
        base_colors = [None] * num_pixels
        for i in range(num_pixels):
            num = i * inv_pixels
            color_1 = int(num)
            color_2 = color_1 + 1 if color_1 < max_idx else color_1
            frac = num - color_1
            r1, g1, b1 = colors[color_1]
            r2, g2, b2 = colors[color_2]
            base_colors[i] = gamma_correct((lerp(r1, r2, frac), lerp(g1, g2, frac), lerp(b1, b2, frac)))

        if not move or direction == 0 or duration == 0:
            pixels[:] = base_colors
            pixels.show()
            return

        doubled = base_colors + base_colors
        monotonic = time.monotonic
        start_time = monotonic()
        steps_per_sec = num_pixels / duration
        step_duration = duration / num_pixels
        last_shift = None

        while True:
            elapsed = monotonic() - start_time
            step = int(elapsed * steps_per_sec)
            shift = int(step * direction) % num_pixels
            if shift != last_shift:
                last_shift = shift
                pixels[:] = doubled[shift : shift + num_pixels]
                pixels.show()
                await asyncio.sleep(0)
            else:
                next_step_time = start_time + (step + 1) * step_duration
                sleep_for = next_step_time - monotonic()
                await asyncio.sleep(sleep_for if sleep_for > 0 else 0)



@app.route("/api/effects", methods=["GET"])
async def effects_api():
    return Response(engine.effects_to_json(), mimetype="application/json")

@app.route("/effect/run", methods=["POST"])
async def run_effect():
    # In Quart, request.get_json() must be awaited
    json_data = await request.get_json(silent=True)
    # print(json_data)
    if not json_data or "id" not in json_data:
        return jsonify({"status": "error", "error": "Missing effect 'id' in JSON payload"}), 400

    effect_id = json_data["id"]
    params = {key: val for key, val in json_data.items() if key != "id"}

    try:
        await engine.run_effect(effect_id, **params)
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400

    return jsonify({
        "status": "ok",
        "id": effect_id,
        "message": f"Effect '{effect_id}' started."
    }), 200


@app.route("/calibrate/<int:pixel>")
async def calibrate(pixel):
    pixels.fill((0,0,0))
    pixels[pixel] = (255, 255, 255)
    pixels.show()
    return f"{pixel}"



@app.before_serving
async def start_startup_effect():
    import os
    startup_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "startup-effect.json")
    try:
        with open(startup_path, "r") as f:
            json_data = json.load(f)
    except FileNotFoundError:
        print(f"No startup effect file found at {startup_path}")
        return
    except Exception as e:
        print(f"Failed to read {startup_path}: {e}")
        return

    if not isinstance(json_data, dict) or "id" not in json_data:
        print(f"Invalid {startup_path}: expected JSON object with an 'id' field")
        return

    effect_id = json_data["id"]
    params = {key: val for key, val in json_data.items() if key != "id"}
    try:
        await engine.run_effect(effect_id, **params)
        print(f"Started startup effect '{effect_id}'")
    except Exception as e:
        print(f"Failed to start startup effect '{effect_id}': {e}")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)
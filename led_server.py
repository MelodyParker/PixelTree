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
PIXEL_PIN = board.D18       # GPIO pin used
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

def gamma_correct(color):
    # A standard gamma value for NeoPixels
    gamma_val = 3
    
    # Unpack RGB tuple
    r, g, b = color
    
    # Apply the gamma curve to each channel
    # Normalizing by 255.0, raising to power of gamma, then multiplying by 255
    r_corr = int(pow(r / 255.0, gamma_val) * 255.0)
    g_corr = int(pow(g / 255.0, gamma_val) * 255.0)
    b_corr = int(pow(b / 255.0, gamma_val) * 255.0)
    
    return (r_corr, g_corr, b_corr)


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
        while True:
            for color, duration in zip(colors, durations):
                # r, g, b = color
                pixels.fill(color)
                pixels.show()
                await asyncio.sleep(duration)

@engine.register_effect_factory("move-up", name="Move Up",
                                description="Travels up pixels spatially",
                                params=[{"type": "number", "name": "Duration", "varname": "duration"}])
class MoveUp(Effect):
    @staticmethod
    async def run(pixels, duration, *args, **kwargs):

        sorted_pixels = dict(sorted(pixel_data.items(), key=lambda item: item[1]["z"]))
        # while True:
        start_z_level = MIN_Z
        reset_z_level = MAX_Z
        while True:
            pixels.fill((0, 0, 0))
            z_level = start_z_level
            num_iterations = duration * 30
            for i in range(num_iterations):
                z_level += (reset_z_level - start_z_level) / num_iterations
                for pixel, location in sorted_pixels.items():
                    if location["z"] <= z_level:
                        pixels[pixel] = (255, 255, 255)
                pixels.show()
                await asyncio.sleep(1/30)
        for pixel in sorted_pixels:
            pixels[pixel] = (255, 255, 255)
            pixels.show()
            # await asyncio.sleep(0.1)


@engine.register_effect_factory("vertical-gradient", name="Vertical Gradient", description="Vertical gradient between given colors", params=[
    {"type": "list color", "name": "Colors", "varname":"colors"},
    {"type": "bool", "name": "Move", "varname": "move"},
    {"type": "number", "default": "1", "name": "Direction (positive = forward)", "varname": "direction"},
    {"type": "number", "default": "1", "name": "Duration", "varname": "duration"}
])
class VerticalGradient(Effect):
    @staticmethod
    async def run(pixels, colors, move=False, direction=1, duration=1):
        num_colors = len(colors)
        colors.reverse()
        vertical_distance = MAX_Z - MIN_Z
        num_pixels = len(pixels)
        if not move:
            for pixel_num, location in pixel_data.items():
                num = ((location["z"] - MIN_Z) / vertical_distance) * (num_colors - 1)
                # print(num)
                color_1 = min(max(0, math.floor(num)), num_colors - 1)
                color_2 = max(min(math.ceil(num), num_colors - 1), 0)
                frac = num - color_1
                r1, g1, b1 = colors[color_1]
                r2, g2, b2 = colors[color_2]
                rg = lerp(r1, r2, frac)
                gg = lerp(g1, g2, frac)
                bg = lerp(b1, b2, frac)
                pixels[pixel_num] = gamma_correct((rg, gg, bg))
            pixels.show()
            return
        colors.append(colors[0])
        num_colors += 1
        offset = 0
        while True:
            for pixel_num, location in pixel_data.items():
                # pixel_num = (i - offset * direction) % num_pixels
                # num = (i / num_pixels) * (num_colors - 1)
                offset_location = location["z"] + offset
                while direction > 0 and offset_location > MAX_Z:
                    offset_location -= vertical_distance
                while direction < 0 and offset_location < MIN_Z:
                    offset_location += vertical_distance
                num = ((offset_location - MIN_Z) / vertical_distance) * (num_colors - 1)
                # print(num)
                color_1 = min(max(0, math.floor(num)), num_colors - 1)
                color_2 = max(min(math.ceil(num), num_colors - 1), 0)
                frac = num - color_1
                r1, g1, b1 = colors[color_1]
                r2, g2, b2 = colors[color_2]
                rg = lerp(r1, r2, frac)
                gg = lerp(g1, g2, frac)
                bg = lerp(b1, b2, frac)
                pixels[pixel_num] = gamma_correct((rg, gg, bg))
            pixels.show()
            offset += direction * vertical_distance / (duration * 30)
            await asyncio.sleep(1 / 30)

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
        frame_duration = 1.0 / 40.0
        fall_step = fall_speed * frame_duration
        spawn_z = MAX_Z + radius
        despawn_z = MIN_Z - radius

        x_mean = (MAX_X + MIN_X) / 2
        x_std = (MAX_X - MIN_X) / 4
        y_mean = (MAX_Y + MIN_Y) / 2
        y_std = (MAX_Y - MIN_Y) / 4

        cr, cg, cb = color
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

        pixels.fill((0, 0, 0))
        prev_lit = []

        now = monotonic()
        last_snow_fall = now
        next_snow_fall_duration = gauss(avg_time, std_dev_time)
        next_frame_time = now
        active_snowflakes = [(gauss(x_mean, x_std), gauss(y_mean, y_std), spawn_z)]

        while True:
            now = monotonic()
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
                    dx = sx - px
                    dy = sy - py
                    dz = sz - pz
                    dist_2 = dx * dx + dy * dy + dz * dz
                    if dist_2 < min_dist_2[idx]:
                        if min_dist_2[idx] == radius_2:
                            lit_indices.append(idx)
                        min_dist_2[idx] = dist_2
                sz -= fall_step
                if sz >= despawn_z:
                    next_snowflakes.append((sx, sy, sz))

            active_snowflakes = next_snowflakes

            for idx in prev_lit:
                if min_dist_2[idx] == radius_2:
                    pixels[pixel_indices[idx]] = (0, 0, 0)
            for idx in lit_indices:
                frac = sqrt(min_dist_2[idx]) * inv_radius
                pixels[pixel_indices[idx]] = gamma_correct((lerp(cr, 0, frac), lerp(cg, 0, frac), lerp(cb, 0, frac)))
            prev_lit = lit_indices

            pixels.show()

            next_frame_time += frame_duration
            sleep_for = next_frame_time - monotonic()
            if sleep_for > 0:
                await asyncio.sleep(sleep_for)
            else:
                next_frame_time = monotonic()
                await asyncio.sleep(0)


@engine.register_effect_factory("move-left", name="Move Left",
                                description="Travels left through pixels spatially",
                                params=[])
class MoveLeft(Effect):
    @staticmethod
    async def run(pixels, *args, **kwargs):

        sorted_pixels = dict(sorted(pixel_data.items(), key=lambda item: item[1]["x"]))
        # while True:
        pixels.fill((0, 0, 0))
        for pixel in sorted_pixels:
            pixels[pixel] = (255, 255, 255)
            pixels.show()
            # await asyncio.sleep(0.1)

@engine.register_effect_factory("move-backward", name="Move Backward",
                                description="Travels backward through pixels spatially",
                                params=[])
class MoveForward(Effect):
    @staticmethod
    async def run(pixels, *args, **kwargs):

        sorted_pixels = dict(sorted(pixel_data.items(), key=lambda item: item[1]["y"]))
        # while True:
        pixels.fill((0, 0, 0))
        for pixel in sorted_pixels:
            pixels[pixel] = (255, 255, 255)
            pixels.show()
            # await asyncio.sleep(0.1)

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
        # print(move)
        num_colors = len(colors)
        if not move:
            for i, pixel in enumerate(pixels):
                color = colors[i % num_colors]
                pixels[i] = gamma_correct(color)
            pixels.show()
            return
        offset = 0
        while True:
            for i, pixel in enumerate(pixels):
                color = colors[(i + offset) % num_colors]
                pixels[i] = gamma_correct(color)
            # print("here")
            pixels.show()
            offset -= direction
            await asyncio.sleep(duration)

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
        num_pixels = len(pixels)
        if not move:
            for i, pixel in enumerate(pixels):
                num = (i / num_pixels) * (num_colors - 1)
                color_1 = math.floor(num)
                color_2 = math.ceil(num)
                frac = num - color_1
                r1, g1, b1 = colors[color_1]
                r2, g2, b2 = colors[color_2]
                rg = lerp(r1, r2, frac)
                gg = lerp(g1, g2, frac)
                bg = lerp(b1, b2, frac)
                pixels[i] = gamma_correct((rg, gg, bg))
            pixels.show()
            return
        offset = 0
        while True:
            for i, pixel in enumerate(pixels):
                pixel_num = (i - offset * direction) % num_pixels
                num = (i / num_pixels) * (num_colors - 1)
                color_1 = math.floor(num)
                color_2 = math.ceil(num)
                frac = num - color_1
                r1, g1, b1 = colors[color_1]
                r2, g2, b2 = colors[color_2]
                rg = lerp(r1, r2, frac)
                gg = lerp(g1, g2, frac)
                bg = lerp(b1, b2, frac)
                pixels[pixel_num] = gamma_correct((rg, gg, bg))
            pixels.show()
            offset += 1
            await asyncio.sleep(duration / num_pixels)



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



if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)
    requests.post("pi-tree:5000/effect/run/", json={'id': 'alternating-colors', 
                                                    'colors': [[255, 0, 0], [0, 220, 60], [255, 190, 0], [0, 80, 255]], 
                                                    'move': False, 'direction': 1, 'duration': 1}, timeout=3)
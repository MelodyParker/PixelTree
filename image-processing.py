import cv2
import numpy as np
import json
import statistics

data = []

width = 335
height = 610

directions = ["plus-x", "minus-x", "plus-y", "minus-y"]
directory_base = "cropped-images"
min_brightness = 60

def translate_x_or_y(in_x_or_y, plus):
    if plus:
        return in_x_or_y / width
    return (width - in_x_or_y) / width

def translate_z(in_y):
    return (height - in_y) / width

# # starting with just z coords
for pixel in range(250):
    data.append({})
    for direction in directions:
        direction_data = {}
        filename = f"{directory_base}/{direction}/{pixel}.jpg"
        img = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)

        blurred = cv2.GaussianBlur(img, (9, 9), 0)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(blurred)
        direction_data["brightness"] = max_val
        if max_val > min_brightness:
            x_or_y = max_loc[0]
            direction_data["z"] = translate_z(max_loc[1])
            match direction:
                case "plus-x":
                    direction_data["x"] = translate_x_or_y(x_or_y, True)
                case "plus-y":
                    direction_data["y"] = translate_x_or_y(x_or_y, True)
                case "minus-x":
                    direction_data["x"] = translate_x_or_y(x_or_y, False)
                case "minus-y":
                    direction_data["y"] = translate_x_or_y(x_or_y, False)
                case _:
                    print("Invalid direction")
        data[pixel][direction] = direction_data
    loc_zs = [dir_data.get("z") for dir_data in data[pixel].values() if "z" in dir_data]
    loc_xs = [dir_data.get("x") for dir_data in data[pixel].values() if "x" in dir_data]
    loc_ys = [dir_data.get("y") for dir_data in data[pixel].values() if "y" in dir_data]
    print(data[pixel])
    print(f"Pixel {pixel}: ({round(statistics.mean(loc_xs), 2)}, {round(statistics.mean(loc_ys), 2)}, {round(statistics.mean(loc_zs), 2)}")
    print(loc_zs)
    print(loc_xs)
    print(loc_ys)
    data[pixel]["overall"] = {"x": statistics.mean(loc_xs), "y": statistics.mean(loc_ys), "z": statistics.mean(loc_zs)}

pixel_data = [thing["overall"] for thing in data]

csv_str = "x,y,z\n"

for row in pixel_data:
    csv_str += f"{row['x']},{row['y']},{row['z']}\n"

with open("pixels.json", "w") as f:
    json.dump(pixel_data, f, indent=2)

with open("pixels.csv", "w") as f:
    f.write(csv_str)
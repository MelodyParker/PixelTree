from PIL import Image

# Open the image
direction = "plus-y"

for i in range(250):
    with Image.open(f"calibration-images-3/{direction}/pixel_{i}.jpg") as img:
        # Define the crop box: (left, top, right, bottom)
        # Origin (0, 0) is the top-left corner
        box = (215, 440, 550, 1050)

        # Crop and save the result
        cropped_img = img.crop(box)
        cropped_img.save(f"cropped-images/{direction}/{i}.jpg")
    print(f"Pixel {i} cropped")
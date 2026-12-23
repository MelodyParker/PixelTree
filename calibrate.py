import time
import cv2
import requests


NUM_PIXELS = 250

calibration_mode = "plus-x"

# Open the default webcam (index 0) once before the loop
cap = cv2.VideoCapture(1)

if not cap.isOpened():
    raise RuntimeError("Could not open webcam.")

try:
    for i in range(NUM_PIXELS):
        # 1. Make the HTTP request
        endpoint = f"http://pi-tree:5000/calibrate/{i}"
        response = requests.get(endpoint, timeout=5)
        response.raise_for_status()
        print(f"[{i}] Request to {endpoint} succeeded (Status: {response.status_code})")

        # Optional: brief pause for physical movement/camera exposure to settle
        time.sleep(0.2)

        # Flush a couple of buffered frames so you get the freshest image
        for _ in range(3):
            cap.read()

        # 2. Take a picture
        ret, frame = cap.read()
        if ret:
            filename = f"calibration-images2/{calibration_mode}/pixel_{i}.jpg"
            cv2.imwrite(filename, frame)
            print(f"[{i}] Saved {filename}")

            # 3. Display the captured frame in a window
            cv2.imshow("Captured Frame", frame)
            # Wait 1000ms (1 second) so the window updates and stays visible.
            # Press 'q' while the window is focused to exit early.
            if cv2.waitKey(200) & 0xFF == ord("q"):
                print("Exited early by user.")
                break
        else:
            print(f"[{i}] Failed to grab frame")

    # Optional: keep the final frame on screen until any key is pressed
    print("Done. Press any key in the image window to close.")
    cv2.waitKey(0)

finally:
    # Always release the camera and close OpenCV GUI windows
    cap.release()
    cv2.destroyAllWindows()

import cv2

# Change this number (0, 1, 2, ...) to test different cameras
CAMERA_INDEX = 0

cap = cv2.VideoCapture(CAMERA_INDEX)

if not cap.isOpened():
    raise RuntimeError(f"Could not open camera at index {CAMERA_INDEX}.")

print(f"Showing camera {CAMERA_INDEX}. Press '0'-'9' to switch cameras, or 'q' to quit.")

try:
    while True:
        ret, frame = cap.read()
        if not ret:
            print(f"Failed to read frame from camera {CAMERA_INDEX}.")
            break

        # Overlay the current camera index on the video feed
        cv2.putText(
            frame,
            f"Camera Index: {CAMERA_INDEX}",
            (15, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0, 255, 0),
            2,
        )

        cv2.imshow("Camera Test", frame)

        key = cv2.waitKey(1) & 0xFF

        # Quit on 'q'
        if key == ord("q"):
            break

        # Switch camera index on number keys '0' through '9'
        if ord("0") <= key <= ord("9"):
            new_index = key - ord("0")
            test_cap = cv2.VideoCapture(new_index)
            if test_cap.isOpened():
                cap.release()
                cap = test_cap
                CAMERA_INDEX = new_index
                print(f"Switched to camera {CAMERA_INDEX}")
            else:
                test_cap.release()
                print(f"No camera found at index {new_index}")

finally:
    cap.release()
    cv2.destroyAllWindows()

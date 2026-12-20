import cv2
import sys
from pathlib import Path

video_path = "D:/Viral Reel Ai/storage/test_run/5min_sample.mp4"
print(f"Testing video: {video_path}")
print(f"Exists: {Path(video_path).exists()}")

cap = cv2.VideoCapture(video_path)
print(f"cap.isOpened(): {cap.isOpened()}")
if cap.isOpened():
    w = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    h = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    fps = cap.get(cv2.CAP_PROP_FPS)
    count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    print(f"w={w}, h={h}, fps={fps}, count={count}")
    cap.release()
print("cv2 test completed successfully.")

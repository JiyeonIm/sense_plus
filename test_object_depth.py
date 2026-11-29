import cv2
import json
import time
import numpy as np

from models.detector import ObjectDetector
from models.depth import DepthEstimator
from core.object_depth import estimate_object_depths


frame = cv2.imread("benchmark.jpg")

if frame is None:
    raise RuntimeError("이미지를 불러올 수 없습니다.")

frame = cv2.resize(frame, (640, 480))


# 모델 초기화
detector = ObjectDetector()
depth_estimator = DepthEstimator(depth_scale=1.0)


# YOLO 추론
detection = detector.detect(frame)
objects = detector.get_objects(detection)


# Depth Anything 추론
depth_map = depth_estimator.predict(frame)

print("Frame shape:", frame.shape)
print("Depth shape:", depth_map.shape)

assert depth_map.shape == frame.shape[:2]


# Object-level Depth 계산
times = []

for _ in range(5):
    estimate_object_depths(objects, depth_map)

for _ in range(100):

    start = time.perf_counter()

    results = estimate_object_depths(
        objects,
        depth_map
    )

    times.append(
        (time.perf_counter() - start) * 1000
    )

print(f"[Fusion] Mean: {np.mean(times):.3f}ms")
print(f"[Fusion] Median: {np.median(times):.3f}ms")
print(f"[Fusion] P95: {np.percentile(times, 95):.3f}ms")

print(json.dumps(
    results,
    ensure_ascii=False,
    indent=2
))

vis = frame.copy()

for obj in results:

    x1, y1, x2, y2 = map(int, obj["bbox"])

    distance = obj["estimated_depth_m"]

    distance_text = (
        f"{distance:.2f}m"
        if distance is not None
        else "unknown"
    )

    text = f"{obj['label']} | {distance_text}"

    # YOLO Bounding Box
    cv2.rectangle(
        vis,
        (x1, y1),
        (x2, y2),
        (0, 255, 0),
        2
    )

    # Depth 추정에 사용한 중앙 ROI
    roi_ratio = 0.5

    cx = (x1 + x2) / 2
    cy = (y1 + y2) / 2

    rw = (x2 - x1) * roi_ratio
    rh = (y2 - y1) * roi_ratio

    rx1 = int(cx - rw / 2)
    ry1 = int(cy - rh / 2)
    rx2 = int(cx + rw / 2)
    ry2 = int(cy + rh / 2)

    cv2.rectangle(
        vis,
        (rx1, ry1),
        (rx2, ry2),
        (0, 255, 255),
        2
    )

    cv2.putText(
        vis,
        text,
        (x1, max(15, y1 - 8)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 255, 0),
        2
    )

depth_vis = depth_estimator.visualize(depth_map)

combined = cv2.hconcat([vis, depth_vis])

cv2.imwrite("object_depth_result.jpg", combined)

cv2.imshow("Object Depth Estimation", combined)
cv2.waitKey(0)
cv2.destroyAllWindows()
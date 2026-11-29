import numpy as np


def estimate_object_depths(
    objects,
    depth_map,
    roi_ratio=0.5
):
    """
    YOLO 탐지 결과와 Depth Map을 이용하여
    물체별 깊이를 추정합니다.

    roi_ratio: Bounding Box 중앙 영역의 사용 비율
    """

    if depth_map.ndim != 2:
        raise ValueError("Depth Map must be 2D")

    if not 0 < roi_ratio <= 1:
        raise ValueError("roi_ratio must be in (0, 1]")

    height, width = depth_map.shape

    results = []

    for obj in objects:

        x1, y1, x2, y2 = obj["bbox"]

        # Bounding Box 좌표 범위 제한
        x1 = max(0, min(width, int(x1)))
        x2 = max(0, min(width, int(x2)))
        y1 = max(0, min(height, int(y1)))
        y2 = max(0, min(height, int(y2)))

        if x2 <= x1 or y2 <= y1:
            continue

        # Bounding Box 중심점
        cx = (x1 + x2) / 2
        cy = (y1 + y2) / 2

        # 중앙 ROI 크기
        roi_w = (x2 - x1) * roi_ratio
        roi_h = (y2 - y1) * roi_ratio

        rx1 = int(cx - roi_w / 2)
        rx2 = int(cx + roi_w / 2)
        ry1 = int(cy - roi_h / 2)
        ry2 = int(cy + roi_h / 2)

        # Depth Map에서 ROI 추출
        roi = depth_map[ry1:ry2, rx1:rx2]

        # 유효하지 않은 값 제거
        valid = roi[
            np.isfinite(roi) & (roi > 0)
        ]

        # 유효한 표본이 부족하면 거리 추정 보류
        if valid.size < 16:
            estimated_depth = None

        else:
            estimated_depth = round(
                float(np.median(valid)), 2
            )

        results.append({
            **obj,
            "estimated_depth_m": estimated_depth
        })

    return results
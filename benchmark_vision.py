import gc
import time
import cv2
import torch
import numpy as np

from concurrent.futures import ThreadPoolExecutor
from ultralytics import YOLO
from models.depth import DepthEstimator


WARMUP = 5
REPEAT = 20

DEVICE = 0

MODELS = [
    "yolo11n.pt",
    "yolo11s.pt",
    "yolo11x.pt",
]


def benchmark(name, func):

    # Warm-up
    for _ in range(WARMUP):
        func()

    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()

    times = []

    for _ in range(REPEAT):

        torch.cuda.synchronize()
        start = time.perf_counter()

        func()

        torch.cuda.synchronize()
        elapsed = time.perf_counter() - start

        times.append(elapsed * 1000)

    peak_memory = (
        torch.cuda.max_memory_allocated() / 1024 ** 2
    )

    print(
        f"{name:<30} | "
        f"Mean: {np.mean(times):7.2f} ms | "
        f"Median: {np.median(times):7.2f} ms | "
        f"P95: {np.percentile(times, 95):7.2f} ms | "
        f"VRAM: {peak_memory:7.1f} MiB"
    )


def main():

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available")

    frame = cv2.imread("benchmark.jpg")

    if frame is None:
        raise RuntimeError("이미지를 불러올 수 없습니다.")

    frame = cv2.resize(frame, (640, 480))

    print(f"GPU: {torch.cuda.get_device_name(0)}")
    print(f"Image shape: {frame.shape}")

    # Depth 모델 로드
    depth = DepthEstimator(depth_scale=1.0)

    def run_depth():
        return depth.predict(frame)

    print("\n========== Baseline ==========")

    benchmark("Depth only", run_depth)

    for model_name in MODELS:

        print(f"\n========== {model_name} ==========")

        detector = YOLO(model_name)

        def run_yolo():
            return detector.predict(
                frame,
                device=DEVICE,
                imgsz=640,
                conf=0.5,
                verbose=False
            )

        # 순차 처리
        def run_sequential():
            objects = run_yolo()
            depth_map = run_depth()

            return objects, depth_map

        benchmark("YOLO only", run_yolo)

        benchmark(
            "YOLO + Depth sequential",
            run_sequential
        )

        # 병렬 처리
        with ThreadPoolExecutor(max_workers=2) as executor:

            def run_parallel():

                yolo_future = executor.submit(run_yolo)
                depth_future = executor.submit(run_depth)

                objects = yolo_future.result()
                depth_map = depth_future.result()

                return objects, depth_map

            benchmark(
                "YOLO + Depth parallel",
                run_parallel
            )

        # 다음 모델 실험을 위한 메모리 정리
        del detector
        gc.collect()
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
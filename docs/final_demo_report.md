# SENSE+ Final Demo — Development & Validation Report

- Date: 2026-11-29
- Branch: `feature/final-demo`
- Scope: RGB 기반 AI Backend 및 Phone Web 개선. iPhone Native Depth는 별도 실기기 검증 대상.

## 1. 변경 사항

- YOLO11x와 Depth Anything V2 Metric Indoor Small을 동일 RGB 프레임에서 별도 worker로 실행.
- YOLO Bounding Box 중앙 ROI(가로·세로 각 50%)의 유효 깊이값 중앙값을 사용하여 물체별 추정 깊이 계산. 기존 좌·중앙·우 영역별 depth summary 유지.
- VLM에 원본 JPEG, 영역별 깊이, 탐지 클래스·수평 위치·confidence·물체별 추정 깊이를 전달. 기존 API 응답 규격 유지.
- YOLO 사용 여부와 모델을 환경 변수로 제어. 추론 실패 시 이용 가능한 보조 정보와 원본 이미지로 분석하도록 구현(실패 경로 회귀 테스트 필요).
- OpenAI TTS 음성 및 속도 설정, 서비스 이름 발음 수정. 자동 주변 안내 간결화를 위한 프롬프트 개선.
- 고정 상태 안내용 WAV 사전 생성 스크립트 및 기존 AnswerAudio 기반 재생 연동. 영상 안정 대기 진입 시 카메라 고정 요청 음성 재생을 iPhone에서 확인. 다른 상태 WAV의 실제 연동 여부는 별도 확인 필요.

## 2. 이전 Latency 최적화

| 항목 | 이전 | 이후 | 관측 감소율 |
|---|---:|---:|---:|
| HTTP 및 기타 overhead (요청 전체 - Backend 처리 시간) | 205.07 ms (n=3) | 16.88 ms (n=12) | 91.8% |
| 프레임 확보 평균 시간 | 909.4 ms (n=7) | 521.0 ms (n=10) | 42.7% |

프레임 확보 비교는 `MAX_CHANGED_FRACTION` 0.08 → 0.15 변경 시의 관측 결과이며, 다른 완화 설정은 동일하게 유지했다. 전체 안정성 설정 변경의 효과와 동일하지 않다. 자세한 조건 및 한계는 [latency_experiments.md](latency_experiments.md) 참고.

## 3. Vision benchmark

환경: RTX 2080 Ti, PyTorch 2.11.0+cu128, CUDA, 동일 실내 이미지(640×480). 각 조건 warm-up 5회, 측정 20회, CUDA synchronize 적용. 모델 로딩 및 가중치 다운로드 시간 제외.

| Model | YOLO only mean (ms) | Sequential mean (ms) | Parallel mean (ms) | Parallel P95 (ms) | Parallel peak allocated VRAM (MiB) |
|---|---:|---:|---:|---:|---:|
| YOLO11n | 15.92 | 53.30 | 41.03 | 43.54 | 335.6 |
| YOLO11s | 15.75 | 52.33 | 48.10 | 56.10 | 364.5 |
| YOLO11x | 28.87 | 67.35 | 60.87 | 66.31 | 586.3 |

Depth only: mean 35.98 ms, median 35.87 ms, P95 37.63 ms.

YOLO11x 병렬 처리 시 Depth 단독 대비 평균 24.89 ms 증가가 관측되었다. 기존 모델을 발표용 후보로 유지하되 속도·메모리에 따라 n/s 모델로 전환 가능하다. 탐지 성능 비교는 수행하지 않았다. 스레드 처리 시간이 중첩되었으나 GPU kernel의 동시 실행 자체를 입증한 것은 아니다. VRAM 수치는 PyTorch peak allocated이며 전체 GPU 메모리 사용량이 아니다. YOLO 단독 측정에서도 Depth 모델은 로드된 상태였다.

## 4. Object-level Depth Fusion

동일 이미지의 YOLO 결과와 Depth Map을 결합하여 물체 5개(의자 2개, 모니터 3개)의 추정 깊이를 계산하고 ROI 및 Depth Map을 시각적으로 확인했다. 사진에서 의자보다 모니터가 뒤에 위치하는 상대적 깊이 관계와 일치했다. 책상은 YOLO가 탐지하지 못했다.

| 지표 | 값 |
|---|---:|
| Mean | 0.335 ms |
| Median | 0.299 ms |
| P95 | 0.483 ms |

동일한 추론 결과 재사용, warm-up 5회, Fusion만 100회 반복 측정. 추론 및 이미지 시각화 시간 제외. YOLO11x 병렬 추론 평균과 합산한 예상 Vision 시간은 약 61.21 ms이며 실제 통합 서비스의 측정값은 아니다.

## 5. 스마트폰 통합 테스트

실시간 장면 안내 모드에서 수집된 Backend 로그 5회. 첫 요청은 초기 실행 비용 가능성이 있어 별도 표기한다.

| Request | Vision stage (ms) | VLM (ms) | TTS (ms) | Backend total (ms) |
|---|---:|---:|---:|---:|
| 1 (first) | 875.42 | 3085 | 2511 | 6472 |
| 2 | 211.13 | 1415 | 1850 | 3476 |
| 3 | 196.79 | 1839 | 1785 | 3821 |
| 4 | 305.37 | 1384 | 1924 | 3614 |
| 5 | 198.18 | 1647 | 1698 | 3544 |
| Mean (2–5) | 227.87 | 1571.25 | 1814.25 | 3613.75 |

- Vision 처리 비중 약 6.3%, VLM 및 TTS 합계 약 93.7%. 현재 주요 Backend 병목은 VLM/TTS이다.
- YOLO 탐지 결과가 0개인 요청에서도 원본 이미지와 영역별 깊이를 이용하는 VLM 경로가 실행되어 `hazard=possible`을 반환했다. 실제 위험 여부 및 깊이 정보의 인과적 기여는 검증하지 않았다.
- 음성 생성 이후의 실제 재생 시간, 프레임 확보 및 네트워크 등은 Backend total에 포함되지 않는다. 해당 로그는 이후 TTS 속도/상태 WAV 개선 전 측정값이다.
- YOLO ON/OFF의 동일 조건 A/B 실험은 하지 않았으며, 안내 품질의 정량적 개선은 확인하지 못했다.

## 6. Accessibility & audio

- OpenAI TTS 음성 및 속도 환경 변수로 설정 가능. 발화 속도가 빨라지는 것을 청취로 확인. `marin`은 선호 음성 후보로 선택했으며 최종 적용 및 모든 WAV 재생성 여부는 실행 환경에서 확인한다.
- 기존 브라우저 TTS가 로컬 한국어 음성을 찾지 못하는 iPhone 상황을 확인했다.
- 고정 문구를 WAV로 사전 생성하고 웹앱에서 재생하여 추가 TTS 호출과 해당 로컬 한국어 음성 의존성을 제거했다(카메라 안정 대기 안내에 한함).
- 고정 음성 생성: `python generate_status_audio.py`. 음성 설정 변경 시 WAV를 재생성하고 브라우저 캐시를 갱신한다.
- 자동 안내 간결화는 프롬프트 변경을 시도했으나 개선 여부 미확정. 문장 길이/재생 시간과 위험 정보 누락 여부를 추가 확인한다.

## 7. Limitations & next steps

- Depth 값은 미보정 모델 추정값이며, 사용자에게 검증되지 않은 미터 단위 거리를 단정적으로 안내하지 않는다.
- 사용자 발 위치부터 의자 바퀴까지 약 1.55 m로 측정한 사진은 카메라 광축 기준 깊이 및 물체 중앙 ROI와 측정 기준이 일치하지 않아 정량적 보정 데이터로 사용하지 않았다.
- 정면 평면 표적의 렌즈 기준 실측 거리(예: 0.5/1/2/3 m), 반복 촬영, 별도 검증 데이터로 MAE/RMSE 및 보정 전후 오차 평가 필요.
- 제한된 표본과 단일 GPU/이미지 benchmark. 학원 GPU에서 재측정하고 실제 장면별 탐지 품질, 프레임 안정성, 초기 요청 및 장시간 동작 검증 필요.
- 위험 안내와 헤이 센스 질의응답, 상태 음성 종료 후 마이크 복구, YOLO 비활성화 경로를 발표 전 회귀 테스트한다.
- iPhone Native Depth (`feature/iphone-depth`)는 별도 앱이다. Xcode 서명/빌드 및 LiDAR 탑재 실기기에서 거리 안내·근접 비프음/진동·오차 확인 후 독립 시연한다.
- 본 프로젝트는 보행 안전을 보장하지 않는 시각 보조 프로토타입이다. 시연은 정지 또는 통제된 환경에서 보조자와 함께 수행한다.

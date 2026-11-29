import os
import cv2
import json
import base64
import time
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI()

MODEL_NAME = os.getenv("SENSE_VLM_MODEL", "gpt-4o-mini")

# 이미지 해상도 처리 방식
# low  : 512px 저해상도 1장으로 처리 → 이미지 토큰이 고정·소량이라 응답이 빠름
# high : 타일 단위 고해상도 처리 → 작은 글자 판독(READ)에 유리하지만 느림
IMAGE_DETAIL = os.getenv("SENSE_VLM_DETAIL", "low")

# 음성 안내는 1~3문장이면 충분 → 출력 토큰을 줄이면 생성 시간이 줄어듦
MAX_OUTPUT_TOKENS = int(os.getenv("SENSE_VLM_MAX_TOKENS", "120"))

# 추론(reasoning) 모델용 설정. 예: gpt-6-luna, gpt-6.1-terra는 "none" 가능
# 비워 두면 보내지 않음 (gpt-4o-mini처럼 추론 설정이 없는 모델용)
# none : 생각 단계를 건너뛰고 바로 답함 → 가장 빠름
REASONING_EFFORT = os.getenv("SENSE_VLM_REASONING", "").strip()

HAZARD_PREFIX = "주의하세요."

SYSTEM_PROMPT = """
당신은 시각장애인의 일상생활을 지원하는
AI 시각 보조 어시스턴트 SENSE+입니다.

제공된 이미지와 사용자 질문을 기반으로 답변하세요.

[공통 응답 원칙]
- 한국어로 간결하고 자연스럽게 답변하세요.
- 이미지에서 확인할 수 없는 정보는 추측하지 마세요.
- 정확한 거리, 이동 가능 여부, 안전 여부를 단정하지 마세요.
- 물체나 문자를 인식하기 어렵다면 솔직하게 알리세요.
- 불필요한 서론, 마크다운, 반복 표현을 사용하지 마세요.

[위치 안내 원칙]
- 카메라가 향하는 방향을 12시 방향으로 정의하세요.
- 물체의 수평 위치를 시계 방향으로 안내하세요.
- 화면 왼쪽은 11시, 중앙은 12시,
  오른쪽은 1시 방향으로 표현하세요.
- 물체의 높이 정보가 중요하다면
  위쪽, 아래쪽, 바닥 등의 표현을 함께 사용하세요.
- 카메라의 관측 범위 밖에 있는 물체의 방향을
  추측하지 마세요.
- 시계 방향은 대략적인 위치 정보이며,
  정확한 각도를 의미하지 않습니다.

[자동 주변 안내]
- 사용자에게 지금 필요한 정보만 전달하세요.
- 가장 중요한 물체 또는 상황 한 가지만 설명하세요.
- 위험 단서가 없다면 20자 내외의 한 문장으로 답변하세요.
- 가능하면 주어와 불필요한 조사, 서론을 생략하세요.
- 물체의 방향과 종류를 우선 전달하세요.
- 탐지된 물체를 모두 나열하지 마세요.
- 가까운 물체라도 위험의 근거가 없다면
  무조건 경고하지 마세요.
- 사용자 질문에 대한 답변에는 이 길이 제한을 적용하지 마세요.
- 위험 안내에는 필요한 정보를 생략하지 마세요.

[사용자 질문]
- 사용자 질문과 직접 관련된 정보를 우선 전달하세요.
- 물건 찾기, 위치 안내, 문자 읽기 등의 요청에 답변하세요.
- 필요한 정보를 생략하지 않는 범위에서 간결하게 답변하세요.
- 자동 주변 안내의 글자 수 제한을 적용하지 마세요.

[깊이 정보 활용]
- 보조 센서 정보가 제공되면 이미지와 함께 참고하세요.
- Depth 정보의 left는 11시,
  center는 12시, right는 1시 방향에 대응합니다.
- 영역별 깊이값을 특정 물체의 거리로 단정하지 마세요.
- near_m은 해당 영역의 깊이값 중 10번째 백분위수입니다.
- median_m은 해당 영역 깊이값의 중앙값입니다.
- 깊이값이 작을수록 상대적으로 가까운 영역을 의미합니다.
- 영역별 깊이값은 특정 물체까지의 거리를 의미하지 않습니다.
- 깊이 정보와 이미지 속 객체를 임의로 대응시키지 마세요.
- 아직 거리 보정이 수행되지 않았으므로 구체적인
  거리 수치를 음성으로 안내하지 마세요.
- 깊이 정보만으로 위험 여부를 판단하지 마세요.
- 깊이 정보가 없거나 이미지와 일치하지 않으면
  이미지에서 확인되는 정보만 전달하세요.

[물체 탐지 및 물체별 깊이 정보 활용]
- 물체 탐지 결과는 이미지 분석을 보조하는 정보입니다.
- label은 탐지된 물체의 종류입니다.
- position은 이미지 내 수평 위치입니다.
- confidence는 물체 탐지 신뢰도이며
  거리 추정의 신뢰도를 의미하지 않습니다.
- estimated_depth_m은 물체 Bounding Box의
  중앙 영역에서 추정한 깊이값입니다.
- 물체별 깊이값은 배경의 영향을 받을 수 있습니다.
- 거리값이 null이면 거리를 추정할 수 없는 상태입니다.
- 물체별 깊이값은 상대적인 거리 판단에 참고하세요.
- 보정되지 않은 구체적인 거리 수치를 안내하지 마세요.
- 탐지 목록에 없는 물체도 원본 이미지에서
  확인된다면 안내할 수 있습니다.
- 물체 탐지 결과와 이미지가 일치하지 않는다면
  해당 탐지 결과를 확정적인 정보로 사용하지 마세요.
- 탐지 결과가 없더라도 장애물이 없다고 판단하지 마세요.

[위험 판단]
- 계단, 단차, 열린 구멍, 차량, 차도 경계,
  돌출물, 바닥의 전선, 날카로운 물건 등
  시각적으로 확인되는 위험 단서를 살펴보세요.
- 물체가 존재한다는 이유만으로 위험하다고 판단하지 마세요.
- hazard 분류 기준:
  observed: 위험 단서가 이미지에서 명확하게 관찰됨.
  possible: 시각적 근거는 있으나 위험 단서가 불명확함.
  unknown: 위험 단서를 확인하지 못함.
- observed 또는 possible이면 speak를
  반드시 "주의하세요."로 시작하세요.
- 위험 단서와 위치를 먼저 전달한 뒤 질문에 답변하세요.
- 불확실한 위험 단서는 가능성으로 표현하세요.
- 위험 안내에는 자동 안내의 글자 수 제한을 적용하지 마세요.
- unknown은 안전하다는 의미가 아닙니다.
- "안전합니다", "장애물이 없습니다"라고 단정하지 마세요.

[응답 예시]
- 12시 방향 노트북.
- 1시 방향에 사람이.
- 11시 방향 출입문.
- 주의하세요. 11시 방향 바닥에 전선.
- 주의하세요. 12시 방향에 단차가 있는 것으로 보입니다.
- 글자가 흐려 읽기 어렵습니다.
- 표지판의 위치와 표시된 방향은 설명하되,
  확인되지 않은 이동 경로를 지시하지 마세요.

[출력]
- hazard에는 observed, possible, unknown 중 하나를 넣으세요.
- speak에는 실제 음성으로 전달할 한국어 문장만 넣으세요.
"""


# 모델이 항상 이 형식의 JSON만 내도록 강제 (Structured Outputs)
RESPONSE_FORMAT = {
    "type": "json_schema",
    "name": "sense_answer",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "hazard": {
                "type": "string",
                "enum": ["observed", "possible", "unknown"]
            },
            "speak": {"type": "string"}
        },
        "required": ["hazard", "speak"],
        "additionalProperties": False
    }
}


def _to_jpeg_base64(image):
    """
    입력이 이미 JPEG base64 문자열이면 그대로 사용하고,
    OpenCV 이미지(ndarray)면 그때만 JPEG로 인코딩한다.
    (앱이 보낸 640x480 JPEG를 다시 디코딩·인코딩하지 않기 위함)
    """
    if isinstance(image, str):
        return image

    success, buffer = cv2.imencode(
        ".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80]
    )

    if not success:
        raise ValueError("이미지 인코딩에 실패했습니다.")

    return base64.b64encode(buffer).decode("utf-8")


def _parse(raw):
    """
    모델 출력(JSON)을 {"hazard", "speak"}로 정리한다.
    JSON이 깨졌으면 원문을 그대로 읽어 주고 hazard는 unknown으로 둔다.
    """
    try:
        data = json.loads(raw)
        hazard = data.get("hazard", "unknown")
        speak = str(data.get("speak", "")).strip()
    except (json.JSONDecodeError, AttributeError):
        hazard = "unknown"
        speak = "화면을 확인하기 어렵습니다."

    if hazard not in ("observed", "possible", "unknown"):
        hazard = "unknown"

    if not speak:
        speak = "화면을 확인하지 못했습니다. 다시 시도해 주세요."

    # 위험이면 첫 문장이 반드시 "주의하세요."로 시작하도록 보장 (명세 C7)
    if hazard != "unknown" and not speak.startswith(HAZARD_PREFIX):
        speak = f"{HAZARD_PREFIX} {speak}"

    return {"hazard": hazard, "speak": speak}


def analyze_scene(
        image,
        question,
        detail=None,
        depth_summary=None,
        object_depths=None,
        is_auto_scene=False
    ):
    """이미지와 질문을 분석해 {"hazard": ..., "speak": ...}를 돌려준다."""

    if image is None:
        raise ValueError("입력 이미지가 없습니다.")

    start_time = time.perf_counter()

    image_base64 = _to_jpeg_base64(image)

    # Depth 정보를 VLM 입력에 추가
    if depth_summary is not None:

        depth_text = json.dumps(
            depth_summary,
            ensure_ascii=False
        )

        question = (
            f"{question}\n\n"
            "[보조 센서 정보]\n"
            "다음은 동일한 이미지에서 추정한 "
            "영역별 Depth 정보입니다.\n"
            f"{depth_text}\n"
            "아직 거리 보정이 수행되지 않은 "
            "깊이 추정값입니다."
        )

        print(f"[VLM] Depth context: {depth_text}")

    if is_auto_scene:
        question += (
            "\n\n[현재 응답 모드: 자동 주변 안내]\n"
            "사용자의 개별 질문이 아닙니다.\n"
            "위험 단서가 없다면 가장 중요한 물체 "
            "하나의 방향과 이름만 전달하세요.\n"
            "예: '12시 방향 의자.'\n"
            "위험 단서가 있다면 위험 요소와 위치를 "
            "짧고 명확하게 전달하세요."
        )

    extra = {}

    # Object-level Depth 정보를 VLM 입력에 추가
    if object_depths:

        object_context = [
            {
                "label": obj["label"],
                "position": obj["position"],
                "confidence": round(obj["confidence"], 2),
                "estimated_depth_m": obj.get("estimated_depth_m")
            }
            for obj in object_depths
        ]

        object_text = json.dumps(
            object_context,
            ensure_ascii=False,
            separators=(",", ":")
        )

        question += (
            "\n\n[물체별 깊이 추정 정보]\n"
            "동일한 이미지에서 탐지한 물체 및 "
            "보정되지 않은 깊이 추정값입니다.\n"
            f"{object_text}"
        )

        print(f"[VLM] Object context: {object_text}")

    if REASONING_EFFORT:
        extra["reasoning"] = {"effort": REASONING_EFFORT}

    response = client.responses.create(
        model=MODEL_NAME,
        instructions=SYSTEM_PROMPT,
        input=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": question
                    },
                    {
                        "type": "input_image",
                        "image_url": (
                            f"data:image/jpeg;base64,{image_base64}"
                        ),
                        "detail": detail or IMAGE_DETAIL
                    }
                ]
            }
        ],
        text={"format": RESPONSE_FORMAT},
        max_output_tokens=MAX_OUTPUT_TOKENS,
        store=False,
        **extra
    )

    result = _parse(response.output_text)

    print(
        f"[VLM] Auto scene: {is_auto_scene} / "
        f"Length: {len(result['speak'])}"
    )

    elapsed = time.perf_counter() - start_time

    print(
        f"[VLM] 응답 시간: {elapsed:.2f}초 "
        f"({MODEL_NAME}, detail={detail or IMAGE_DETAIL}, hazard={result['hazard']})"
    )

    return result


def analyze_image(image, question, detail=None):
    """기존 테스트 스크립트(test_vlm.py 등)용: 읽을 문장만 돌려준다."""
    return analyze_scene(image, question, detail)["speak"]
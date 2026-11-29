import base64
from pathlib import Path

from models.tts import generate_speech


output_dir = Path(
    "apps/sense-plus/frontend/audio"
)

output_dir.mkdir(parents=True, exist_ok=True)

messages = {
    "camera_unstable": "카메라를 잠시 고정해 주세요.",
    "startup": "센스 플러스가 시작되었습니다.",
    "disconnected": "연결이 끊겼습니다.",
    "processing": "주변을 확인하고 있습니다."
}

for name, text in messages.items():

    audio_base64 = generate_speech(text)

    audio_bytes = base64.b64decode(audio_base64)

    output_path = output_dir / f"{name}.wav"

    output_path.write_bytes(audio_bytes)

    print(f"[Audio] Saved: {output_path}")
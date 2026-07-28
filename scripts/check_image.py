from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from app.detection import detect_color


def main() -> None:
    parser = argparse.ArgumentParser(
        description="선택 영역 이미지의 카드/노란색/흰색 판정 결과를 확인합니다."
    )
    parser.add_argument("image", type=Path)
    args = parser.parse_args()

    result = detect_color(args.image.read_bytes())
    payload = asdict(result)
    payload["color_state"] = result.color_state.value
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

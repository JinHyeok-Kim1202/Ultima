from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.alert_logic import ColorState
from app.config import Settings, settings


@dataclass(frozen=True)
class DetectionResult:
    color_state: ColorState
    card_found: bool
    yellow_ratio: float
    white_ratio: float
    yellow_pixels: int
    white_pixels: int
    largest_yellow_component_ratio: float
    inspected_width: int
    inspected_height: int


def _largest_component_area(mask: np.ndarray) -> int:
    if mask.size == 0:
        return 0

    component_count, _, stats, _ = cv2.connectedComponentsWithStats(
        mask,
        connectivity=8,
    )
    if component_count <= 1:
        return 0

    # Row 0 is the background.
    return int(stats[1:, cv2.CC_STAT_AREA].max())


def _find_card_box(
    hsv: np.ndarray,
    cfg: Settings,
) -> tuple[tuple[int, int, int, int], bool]:
    height, width = hsv.shape[:2]

    cyan_mask = cv2.inRange(
        hsv,
        np.array(
            [cfg.cyan_h_min, cfg.cyan_s_min, cfg.cyan_v_min],
            dtype=np.uint8,
        ),
        np.array(
            [cfg.cyan_h_max, cfg.cyan_s_max, cfg.cyan_v_max],
            dtype=np.uint8,
        ),
    )

    contours, _ = cv2.findContours(
        cyan_mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    if not contours:
        return (0, 0, width, height), False

    largest = max(contours, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(largest)
    card_area_ratio = (w * h) / max(1, width * height)

    if w < 4 or h < 4 or card_area_ratio < cfg.min_card_area_ratio:
        return (0, 0, width, height), False

    return (x, y, w, h), True


def _number_band(
    hsv: np.ndarray,
    card_box: tuple[int, int, int, int],
    cfg: Settings,
) -> np.ndarray:
    x, y, width, height = card_box

    left = x + round(width * cfg.number_band_left_ratio)
    right = x + round(width * cfg.number_band_right_ratio)
    top = y + round(height * cfg.number_band_top_ratio)
    bottom = y + round(height * cfg.number_band_bottom_ratio)

    image_height, image_width = hsv.shape[:2]
    left = max(0, min(left, image_width - 1))
    right = max(left + 1, min(right, image_width))
    top = max(0, min(top, image_height - 1))
    bottom = max(top + 1, min(bottom, image_height))

    return hsv[top:bottom, left:right]


def detect_color(
    image_bytes: bytes,
    cfg: Settings = settings,
) -> DetectionResult:
    encoded = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)

    if image is None:
        raise ValueError("이미지 파일을 디코딩할 수 없습니다.")

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    card_box, card_found = _find_card_box(hsv, cfg)
    band = _number_band(hsv, card_box, cfg)

    band_area = max(1, band.shape[0] * band.shape[1])

    yellow_mask = cv2.inRange(
        band,
        np.array(
            [cfg.yellow_h_min, cfg.yellow_s_min, cfg.yellow_v_min],
            dtype=np.uint8,
        ),
        np.array(
            [cfg.yellow_h_max, cfg.yellow_s_max, cfg.yellow_v_max],
            dtype=np.uint8,
        ),
    )

    # White is detected only in the number band. The upper bag icon is outside
    # this band, so its permanent white pixels cannot re-arm the alert.
    white_mask = cv2.inRange(
        band,
        np.array([0, 0, cfg.white_v_min], dtype=np.uint8),
        np.array([179, cfg.white_s_max, 255], dtype=np.uint8),
    )

    yellow_pixels = int(cv2.countNonZero(yellow_mask))
    white_pixels = int(cv2.countNonZero(white_mask))
    largest_yellow_component = _largest_component_area(yellow_mask)

    yellow_ratio = yellow_pixels / band_area
    white_ratio = white_pixels / band_area
    largest_yellow_component_ratio = largest_yellow_component / band_area

    yellow_detected = (
        yellow_ratio >= cfg.yellow_min_ratio
        and largest_yellow_component_ratio >= cfg.yellow_min_component_ratio
    )
    white_detected = white_ratio >= cfg.white_min_ratio

    if yellow_detected:
        color_state = ColorState.YELLOW
    elif white_detected:
        color_state = ColorState.WHITE
    else:
        color_state = ColorState.UNKNOWN

    return DetectionResult(
        color_state=color_state,
        card_found=card_found,
        yellow_ratio=yellow_ratio,
        white_ratio=white_ratio,
        yellow_pixels=yellow_pixels,
        white_pixels=white_pixels,
        largest_yellow_component_ratio=largest_yellow_component_ratio,
        inspected_width=int(band.shape[1]),
        inspected_height=int(band.shape[0]),
    )

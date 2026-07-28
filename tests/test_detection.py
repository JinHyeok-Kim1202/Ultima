from pathlib import Path
import cv2
import numpy as np
from app.alert_logic import ColorState
from app.detection import detect_color

ASSETS = Path(__file__).parent / "assets"
WHITE = ASSETS / "reference-white.png"
YELLOW = ASSETS / "reference-yellow.png"


def encode_png(image: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    return encoded.tobytes()


def test_reference_image_is_white() -> None:
    result = detect_color(WHITE.read_bytes())
    assert result.card_found is True
    assert result.color_state == ColorState.WHITE


def test_actual_reference_yellow_image_is_detected() -> None:
    result = detect_color(YELLOW.read_bytes())
    assert result.card_found is True
    assert result.color_state == ColorState.YELLOW
    assert result.yellow_pixels >= 8


def test_white_bag_alone_does_not_count_as_white_reset() -> None:
    image = cv2.imread(str(WHITE), cv2.IMREAD_COLOR)
    assert image is not None
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    white_mask = cv2.inRange(hsv, np.array([0, 0, 190], np.uint8), np.array([179, 80, 255], np.uint8))
    row_mask = np.zeros_like(white_mask)
    row_mask[31:41, :] = 255
    number_mask = cv2.bitwise_and(white_mask, row_mask)
    image[number_mask > 0] = (213, 175, 51)
    result = detect_color(encode_png(image))
    assert result.card_found is True
    assert result.color_state == ColorState.UNKNOWN

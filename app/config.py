from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _get_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value is not None else default


def _get_float(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value is not None else default

def get_env_value(*names: str) -> str:
    for name in names:
        value = os.getenv(name)

        if value and value.strip():
            return value.strip()

    return ""

@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Screen Color Discord Alert")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = _get_int("PORT", 8000)
    upstash_redis_rest_url: str = get_env_value("UPSTASH_REDIS_REST_URL", "KV_REST_API_URL")
    upstash_redis_rest_token: str = get_env_value("UPSTASH_REDIS_REST_TOKEN", "KV_REST_API_TOKEN")
    session_ttl_seconds: int = _get_int("SESSION_TTL_SECONDS", 7 * 24 * 60 * 60)
    redis_lock_ttl_seconds: int = _get_int("REDIS_LOCK_TTL_SECONDS", 15)

    discord_bot_token: str = os.getenv("DISCORD_BOT_TOKEN", "")
    discord_api_base: str = os.getenv(
        "DISCORD_API_BASE", "https://discord.com/api/v10"
    )
    discord_dry_run: bool = _get_bool("DISCORD_DRY_RUN", False)

    capture_interval_seconds: int = _get_int("CAPTURE_INTERVAL_SECONDS", 5)
    burst_frame_count: int = _get_int("BURST_FRAME_COUNT", 5)
    burst_frame_gap_ms: int = _get_int("BURST_FRAME_GAP_MS", 200)
    burst_white_required_frames: int = _get_int("BURST_WHITE_REQUIRED_FRAMES", 4)
    required_white_checks: int = _get_int("REQUIRED_WHITE_CHECKS", 3)
    cooldown_seconds: int = _get_int("COOLDOWN_SECONDS", 600)
    max_upload_bytes: int = _get_int("MAX_UPLOAD_BYTES", 5 * 1024 * 1024)
    timezone: str = os.getenv("TIMEZONE", "Asia/Seoul")

    # The selected region should include the complete cyan card. The detector finds
    # the cyan card, then inspects only the middle-lower number band. This excludes
    # the always-white bag icon and the bottom secondary number.
    number_band_top_ratio: float = _get_float("NUMBER_BAND_TOP_RATIO", 0.52)
    number_band_bottom_ratio: float = _get_float("NUMBER_BAND_BOTTOM_RATIO", 0.77)
    number_band_left_ratio: float = _get_float("NUMBER_BAND_LEFT_RATIO", 0.05)
    number_band_right_ratio: float = _get_float("NUMBER_BAND_RIGHT_RATIO", 0.95)

    cyan_h_min: int = _get_int("CYAN_H_MIN", 75)
    cyan_s_min: int = _get_int("CYAN_S_MIN", 45)
    cyan_v_min: int = _get_int("CYAN_V_MIN", 45)
    cyan_h_max: int = _get_int("CYAN_H_MAX", 110)
    cyan_s_max: int = _get_int("CYAN_S_MAX", 255)
    cyan_v_max: int = _get_int("CYAN_V_MAX", 255)

    yellow_h_min: int = _get_int("YELLOW_H_MIN", 20)
    yellow_s_min: int = _get_int("YELLOW_S_MIN", 110)
    yellow_v_min: int = _get_int("YELLOW_V_MIN", 190)
    yellow_h_max: int = _get_int("YELLOW_H_MAX", 30)
    yellow_s_max: int = _get_int("YELLOW_S_MAX", 255)
    yellow_v_max: int = _get_int("YELLOW_V_MAX", 255)
    yellow_min_ratio: float = _get_float("YELLOW_MIN_RATIO", 0.012)
    yellow_min_component_ratio: float = _get_float(
        "YELLOW_MIN_COMPONENT_RATIO", 0.003
    )

    white_s_max: int = _get_int("WHITE_S_MAX", 80)
    white_v_min: int = _get_int("WHITE_V_MIN", 190)
    white_min_ratio: float = _get_float("WHITE_MIN_RATIO", 0.035)

    min_card_area_ratio: float = _get_float("MIN_CARD_AREA_RATIO", 0.12)


settings = Settings()

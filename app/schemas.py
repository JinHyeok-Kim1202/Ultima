from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DiscordVerifyRequest(BaseModel):
    discord_user_id: str = Field(
        min_length=17,
        max_length=20,
        pattern=r"^\d{17,20}$",
    )


class DiscordVerifyResponse(BaseModel):
    session_id: str
    discord_user_id: str
    dry_run: bool
    message: str


class FrameResponse(BaseModel):
    color_state: Literal["YELLOW", "WHITE", "UNKNOWN"]
    notification_sent: bool
    reason: Literal[
        "sent",
        "initial-white",
        "white-reset",
        "white-confirming",
        "cooldown",
        "waiting-for-white",
        "unknown",
    ]
    cooldown_remaining_seconds: int
    white_seen_after_alert: bool
    white_consecutive_count: int
    required_white_checks: int
    burst_frame_states: list[Literal["YELLOW", "WHITE", "UNKNOWN"]]
    last_alert_at: str | None
    card_found: bool
    yellow_ratio: float
    white_ratio: float
    yellow_pixels: int
    white_pixels: int
    inspected_width: int
    inspected_height: int


class SessionStatusResponse(BaseModel):
    session_id: str
    discord_user_id: str
    last_alert_at: str | None
    white_seen_after_alert: bool
    white_consecutive_count: int
    cooldown_remaining_seconds: int

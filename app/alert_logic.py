from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ColorState(StrEnum):
    YELLOW = "YELLOW"
    WHITE = "WHITE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class AlertState:
    last_alert_at: float | None
    white_seen_after_alert: bool
    white_consecutive_count: int = 0


@dataclass(frozen=True)
class AlertDecision:
    new_state: AlertState
    should_send: bool
    reason: str
    cooldown_remaining_seconds: int


def evaluate_alert(
    state: AlertState,
    detected_color: ColorState,
    now: float,
    cooldown_seconds: int,
    required_white_checks: int = 3,
) -> AlertDecision:
    """Cooldown + confirmed white reset state machine.

    Each call represents one 5-frame burst. A white reset is accepted only after
    ``required_white_checks`` consecutive bursts classified as WHITE. YELLOW and
    UNKNOWN both break the consecutive-white sequence, preventing a blinking
    yellow number from re-arming the alert.
    """

    if detected_color == ColorState.WHITE:
        next_count = min(required_white_checks, state.white_consecutive_count + 1)
        confirmed = state.white_seen_after_alert or next_count >= required_white_checks
        remaining = 0
        if state.last_alert_at is not None:
            remaining = max(0, int(state.last_alert_at + cooldown_seconds - now))

        reason = "white-reset" if confirmed and not state.white_seen_after_alert else "white-confirming"
        if state.last_alert_at is None:
            reason = "initial-white"

        return AlertDecision(
            new_state=AlertState(state.last_alert_at, confirmed, next_count),
            should_send=False,
            reason=reason,
            cooldown_remaining_seconds=remaining,
        )

    if detected_color == ColorState.UNKNOWN:
        remaining = 0
        if state.last_alert_at is not None:
            remaining = max(0, int(state.last_alert_at + cooldown_seconds - now))
        return AlertDecision(
            new_state=AlertState(
                state.last_alert_at,
                state.white_seen_after_alert,
                0,
            ),
            should_send=False,
            reason="unknown",
            cooldown_remaining_seconds=remaining,
        )

    # YELLOW: immediately break any in-progress white confirmation.
    yellow_state = AlertState(
        state.last_alert_at,
        state.white_seen_after_alert,
        0,
    )

    if state.last_alert_at is None:
        return AlertDecision(
            new_state=AlertState(now, False, 0),
            should_send=True,
            reason="sent",
            cooldown_remaining_seconds=cooldown_seconds,
        )

    cooldown_end = state.last_alert_at + cooldown_seconds
    if now < cooldown_end:
        return AlertDecision(
            new_state=yellow_state,
            should_send=False,
            reason="cooldown",
            cooldown_remaining_seconds=max(1, int(cooldown_end - now)),
        )

    if not state.white_seen_after_alert:
        return AlertDecision(
            new_state=yellow_state,
            should_send=False,
            reason="waiting-for-white",
            cooldown_remaining_seconds=0,
        )

    return AlertDecision(
        new_state=AlertState(now, False, 0),
        should_send=True,
        reason="sent",
        cooldown_remaining_seconds=cooldown_seconds,
    )

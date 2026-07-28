from __future__ import annotations

import asyncio
import logging
import math
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.alert_logic import AlertState, ColorState, evaluate_alert
from app.config import BASE_DIR, settings
from app.detection import detect_color
from app.discord_client import DiscordApiError, DiscordClient
from app.schemas import (
    DiscordVerifyRequest,
    DiscordVerifyResponse,
    FrameResponse,
    SessionStatusResponse,
)
from app.store import SessionStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

store = SessionStore(
    settings.upstash_redis_rest_url,
    settings.upstash_redis_rest_token,
    session_ttl_seconds=settings.session_ttl_seconds,
    lock_ttl_seconds=settings.redis_lock_ttl_seconds,
)
discord = DiscordClient(settings)


def to_iso(timestamp: float | None) -> str | None:
    if timestamp is None:
        return None
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def format_local_time(timestamp: float) -> str:
    try:
        zone = ZoneInfo(settings.timezone)
    except Exception:
        zone = timezone.utc
    return datetime.fromtimestamp(timestamp, tz=zone).strftime("%Y-%m-%d %H:%M:%S %Z")


@asynccontextmanager
async def lifespan(_: FastAPI):
    await store.initialize()
    logger.info("Upstash Redis connection ready")
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

static_dir = BASE_DIR / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/api/health")
async def health() -> dict[str, object]:
    return {
        "ok": True,
        "capture_interval_seconds": settings.capture_interval_seconds,
        "cooldown_seconds": settings.cooldown_seconds,
        "burst_frame_count": settings.burst_frame_count,
        "burst_frame_gap_ms": settings.burst_frame_gap_ms,
        "required_white_checks": settings.required_white_checks,
        "discord_dry_run": settings.discord_dry_run,
    }


@app.post("/api/discord/verify", response_model=DiscordVerifyResponse)
async def verify_discord(
    request: DiscordVerifyRequest,
) -> DiscordVerifyResponse:
    try:
        dm_channel_id = await discord.verify_user(request.discord_user_id)
    except DiscordApiError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    session = await store.create_session(
        discord_user_id=request.discord_user_id,
        dm_channel_id=dm_channel_id,
    )

    return DiscordVerifyResponse(
        session_id=session.session_id,
        discord_user_id=session.discord_user_id,
        dry_run=settings.discord_dry_run,
        message="테스트 DM을 전송했습니다.",
    )


@app.post("/api/monitor/frame", response_model=FrameResponse)
async def inspect_frame(
    session_id: str = Form(...),
    images: list[UploadFile] = File(...),
) -> FrameResponse:
    if not images:
        raise HTTPException(status_code=400, detail="검사할 이미지가 없습니다.")
    if len(images) > settings.burst_frame_count:
        raise HTTPException(status_code=400, detail="버스트 이미지 수가 설정값보다 많습니다.")

    detections = []
    total_bytes = 0
    supported_types = {"image/png", "image/webp", "image/jpeg", "image/jpg"}
    for image in images:
        if image.content_type not in supported_types:
            raise HTTPException(status_code=415, detail="PNG, WebP 또는 JPEG만 지원합니다.")
        image_bytes = await image.read(settings.max_upload_bytes + 1)
        total_bytes += len(image_bytes)
        if total_bytes > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="버스트 이미지 전체 크기가 너무 큽니다.")
        if not image_bytes:
            raise HTTPException(status_code=400, detail="빈 이미지가 포함되어 있습니다.")
        try:
            detections.append(await asyncio.to_thread(detect_color, image_bytes))
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    frame_states = [item.color_state for item in detections]
    yellow_count = sum(state == ColorState.YELLOW for state in frame_states)
    white_count = sum(state == ColorState.WHITE for state in frame_states)

    # 점멸 대응: 버스트 중 한 장이라도 노란색이면 즉시 YELLOW.
    # 노란색이 전혀 없고 충분한 수의 프레임이 흰색일 때만 WHITE.
    if yellow_count > 0:
        burst_state = ColorState.YELLOW
    elif white_count >= min(settings.burst_white_required_frames, len(detections)):
        burst_state = ColorState.WHITE
    else:
        burst_state = ColorState.UNKNOWN

    representative = max(
        detections,
        key=lambda item: item.yellow_ratio if burst_state == ColorState.YELLOW else item.white_ratio,
    )

    async with store.session_lock(session_id):
        session = await store.get_session(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="감시 세션을 찾을 수 없습니다.")

        previous_state = AlertState(
            last_alert_at=session.last_alert_at,
            white_seen_after_alert=session.white_seen_after_alert,
            white_consecutive_count=session.white_consecutive_count,
        )
        now = time.time()
        decision = evaluate_alert(
            state=previous_state,
            detected_color=burst_state,
            now=now,
            cooldown_seconds=settings.cooldown_seconds,
            required_white_checks=settings.required_white_checks,
        )

        if decision.new_state != previous_state:
            await store.update_alert_state(
                session_id=session_id,
                last_alert_at=decision.new_state.last_alert_at,
                white_seen_after_alert=decision.new_state.white_seen_after_alert,
                white_consecutive_count=decision.new_state.white_consecutive_count,
            )

        notification_sent = False
        if decision.should_send:
            message = "\n".join(
                [
                    "⚠️ 선택한 화면 영역에서 노란색 숫자 상태가 감지되었습니다.",
                    f"감지 시각: {format_local_time(now)}",
                    "재알림 조건: 10분 경과 + 흰색 상태 3회 연속 확인 후 다시 노란색 감지.",
                ]
            )
            try:
                await discord.send_message(session.dm_channel_id, message)
                notification_sent = True
            except DiscordApiError as error:
                await store.update_alert_state(
                    session_id=session_id,
                    last_alert_at=previous_state.last_alert_at,
                    white_seen_after_alert=previous_state.white_seen_after_alert,
                    white_consecutive_count=previous_state.white_consecutive_count,
                )
                raise HTTPException(status_code=502, detail=str(error)) from error

        return FrameResponse(
            color_state=burst_state.value,
            notification_sent=notification_sent,
            reason=decision.reason,
            cooldown_remaining_seconds=max(0, math.ceil(decision.cooldown_remaining_seconds)),
            white_seen_after_alert=decision.new_state.white_seen_after_alert,
            white_consecutive_count=decision.new_state.white_consecutive_count,
            required_white_checks=settings.required_white_checks,
            burst_frame_states=[state.value for state in frame_states],
            last_alert_at=to_iso(decision.new_state.last_alert_at),
            card_found=all(item.card_found for item in detections),
            yellow_ratio=round(max(item.yellow_ratio for item in detections), 6),
            white_ratio=round(max(item.white_ratio for item in detections), 6),
            yellow_pixels=max(item.yellow_pixels for item in detections),
            white_pixels=max(item.white_pixels for item in detections),
            inspected_width=representative.inspected_width,
            inspected_height=representative.inspected_height,
        )


@app.get(
    "/api/monitor/session/{session_id}",
    response_model=SessionStatusResponse,
)
async def get_session_status(session_id: str) -> SessionStatusResponse:
    session = await store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="감시 세션을 찾을 수 없습니다.")

    remaining = 0
    if session.last_alert_at is not None:
        remaining = max(
            0,
            math.ceil(
                session.last_alert_at + settings.cooldown_seconds - time.time()
            ),
        )

    return SessionStatusResponse(
        session_id=session.session_id,
        discord_user_id=session.discord_user_id,
        last_alert_at=to_iso(session.last_alert_at),
        white_seen_after_alert=session.white_seen_after_alert,
        white_consecutive_count=session.white_consecutive_count,
        cooldown_remaining_seconds=remaining,
    )


@app.delete("/api/monitor/session/{session_id}")
async def delete_session(session_id: str) -> dict[str, bool]:
    deleted = await store.delete_session(session_id)
    return {"deleted": deleted}

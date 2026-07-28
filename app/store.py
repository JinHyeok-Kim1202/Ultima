from __future__ import annotations

import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from typing import Any, AsyncIterator

import httpx


@dataclass(frozen=True)
class MonitorSession:
    session_id: str
    discord_user_id: str
    dm_channel_id: str
    last_alert_at: float | None
    white_seen_after_alert: bool
    white_consecutive_count: int
    created_at: float
    updated_at: float


class StoreError(RuntimeError):
    pass


class SessionStore:
    """Upstash Redis REST 기반 세션 저장소.

    Vercel Function은 로컬 파일과 프로세스 메모리를 영구 상태로 사용할 수 없으므로
    감시 세션, 쿨다운, 흰색 원복 상태와 분산 잠금을 Redis에 저장한다.
    """

    def __init__(
        self,
        rest_url: str,
        rest_token: str,
        *,
        session_ttl_seconds: int = 7 * 24 * 60 * 60,
        lock_ttl_seconds: int = 15,
    ) -> None:
        self.rest_url = rest_url.rstrip("/")
        self.rest_token = rest_token
        self.session_ttl_seconds = session_ttl_seconds
        self.lock_ttl_seconds = lock_ttl_seconds

    @property
    def configured(self) -> bool:
        return bool(self.rest_url and self.rest_token)

    def _session_key(self, session_id: str) -> str:
        return f"screen-alert:session:{session_id}"

    def _lock_key(self, session_id: str) -> str:
        return f"screen-alert:lock:{session_id}"

    async def _command(self, *parts: Any) -> Any:
        if not self.configured:
            raise StoreError(
                "UPSTASH_REDIS_REST_URL과 UPSTASH_REDIS_REST_TOKEN이 설정되지 않았습니다."
            )

        headers = {
            "Authorization": f"Bearer {self.rest_token}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    self.rest_url,
                    headers=headers,
                    content=json.dumps(list(parts)),
                )
        except httpx.HTTPError as exc:
            raise StoreError(f"Redis 연결 실패: {exc}") from exc

        if response.status_code >= 400:
            raise StoreError(
                f"Redis 요청 실패({response.status_code}): {response.text[:300]}"
            )

        payload = response.json()
        if payload.get("error"):
            raise StoreError(f"Redis 명령 실패: {payload['error']}")
        return payload.get("result")

    async def initialize(self) -> None:
        if not self.configured:
            raise StoreError(
                "Redis REST 환경변수를 찾을 수 없습니다. "
                "UPSTASH_REDIS_REST_URL/UPSTASH_REDIS_REST_TOKEN 또는 "
                "KV_REST_API_URL/KV_REST_API_TOKEN을 등록하세요."
            )

        pong = await self._command("PING")
        if pong != "PONG":
            raise StoreError(f"Redis PING 응답이 올바르지 않습니다: {pong!r}")

    async def create_session(
        self, discord_user_id: str, dm_channel_id: str
    ) -> MonitorSession:
        now = time.time()
        session = MonitorSession(
            session_id=uuid.uuid4().hex,
            discord_user_id=discord_user_id,
            dm_channel_id=dm_channel_id,
            last_alert_at=None,
            white_seen_after_alert=True,
            white_consecutive_count=0,
            created_at=now,
            updated_at=now,
        )
        key = self._session_key(session.session_id)
        await self._command("SET", key, json.dumps(asdict(session)), "EX", self.session_ttl_seconds)
        return session

    async def get_session(self, session_id: str) -> MonitorSession | None:
        raw = await self._command("GET", self._session_key(session_id))
        if raw is None:
            return None
        try:
            data = json.loads(raw)
            return MonitorSession(
                session_id=str(data["session_id"]),
                discord_user_id=str(data["discord_user_id"]),
                dm_channel_id=str(data["dm_channel_id"]),
                last_alert_at=(
                    None if data.get("last_alert_at") is None else float(data["last_alert_at"])
                ),
                white_seen_after_alert=bool(data.get("white_seen_after_alert", True)),
                white_consecutive_count=int(data.get("white_consecutive_count", 0)),
                created_at=float(data["created_at"]),
                updated_at=float(data["updated_at"]),
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise StoreError("Redis에 저장된 감시 세션 형식이 올바르지 않습니다.") from exc

    async def update_alert_state(
        self,
        session_id: str,
        last_alert_at: float | None,
        white_seen_after_alert: bool,
        white_consecutive_count: int,
    ) -> None:
        session = await self.get_session(session_id)
        if session is None:
            raise StoreError("업데이트할 감시 세션을 찾을 수 없습니다.")

        updated = MonitorSession(
            session_id=session.session_id,
            discord_user_id=session.discord_user_id,
            dm_channel_id=session.dm_channel_id,
            last_alert_at=last_alert_at,
            white_seen_after_alert=white_seen_after_alert,
            white_consecutive_count=white_consecutive_count,
            created_at=session.created_at,
            updated_at=time.time(),
        )
        await self._command(
            "SET",
            self._session_key(session_id),
            json.dumps(asdict(updated)),
            "EX",
            self.session_ttl_seconds,
        )

    async def delete_session(self, session_id: str) -> bool:
        deleted = await self._command("DEL", self._session_key(session_id))
        return int(deleted or 0) > 0

    @asynccontextmanager
    async def session_lock(
        self,
        session_id: str,
        *,
        wait_seconds: float = 5.0,
    ) -> AsyncIterator[None]:
        """세션별 분산 잠금.

        동시에 들어온 두 프레임 요청이 같은 알림을 중복 전송하지 않도록 Redis의
        SET NX EX를 사용한다. 잠금 해제는 토큰이 같은 경우에만 Lua로 수행한다.
        """

        key = self._lock_key(session_id)
        token = uuid.uuid4().hex
        deadline = time.monotonic() + wait_seconds

        while True:
            result = await self._command(
                "SET", key, token, "NX", "EX", self.lock_ttl_seconds
            )
            if result == "OK":
                break
            if time.monotonic() >= deadline:
                raise StoreError("감시 세션 처리 잠금을 획득하지 못했습니다. 잠시 후 다시 시도하세요.")
            await asyncio.sleep(0.1)

        try:
            yield
        finally:
            release_script = (
                "if redis.call('get', KEYS[1]) == ARGV[1] then "
                "return redis.call('del', KEYS[1]) else return 0 end"
            )
            try:
                await self._command("EVAL", release_script, 1, key, token)
            except StoreError:
                # 잠금은 TTL로 자동 해제된다. 응답 실패가 원래 예외를 덮지 않게 한다.
                pass

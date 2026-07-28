from __future__ import annotations

import logging

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class DiscordApiError(RuntimeError):
    pass


class DiscordClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bot {self.settings.discord_bot_token}",
            "Content-Type": "application/json",
            "User-Agent": "ScreenColorDiscordAlert/1.0",
        }

    def _validate_configuration(self) -> None:
        if self.settings.discord_dry_run:
            return
        if not self.settings.discord_bot_token:
            raise DiscordApiError(
                "DISCORD_BOT_TOKEN이 설정되지 않았습니다. .env 파일을 확인하세요."
            )

    async def create_dm(self, discord_user_id: str) -> str:
        self._validate_configuration()

        if self.settings.discord_dry_run:
            return f"dry-run:{discord_user_id}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{self.settings.discord_api_base}/users/@me/channels",
                headers=self._headers(),
                json={"recipient_id": discord_user_id},
            )

        if response.status_code not in {200, 201}:
            raise DiscordApiError(self._format_error("DM 채널 생성", response))

        channel_id = response.json().get("id")
        if not channel_id:
            raise DiscordApiError("Discord 응답에 DM 채널 ID가 없습니다.")

        return str(channel_id)

    async def send_message(self, dm_channel_id: str, content: str) -> None:
        self._validate_configuration()

        if self.settings.discord_dry_run:
            logger.warning("[DISCORD_DRY_RUN] channel=%s\n%s", dm_channel_id, content)
            return

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{self.settings.discord_api_base}/channels/{dm_channel_id}/messages",
                headers=self._headers(),
                json={
                    "content": content,
                    "allowed_mentions": {"parse": []},
                },
            )

        if response.status_code not in {200, 201}:
            raise DiscordApiError(self._format_error("Discord 메시지 전송", response))

    async def verify_user(self, discord_user_id: str) -> str:
        dm_channel_id = await self.create_dm(discord_user_id)
        await self.send_message(
            dm_channel_id,
            "✅ 화면 색상 감지 서비스의 Discord 알림 연결이 완료되었습니다.",
        )
        return dm_channel_id

    @staticmethod
    def _format_error(action: str, response: httpx.Response) -> str:
        try:
            detail = response.json()
        except ValueError:
            detail = response.text[:500]

        return f"{action} 실패: HTTP {response.status_code}, 응답={detail}"

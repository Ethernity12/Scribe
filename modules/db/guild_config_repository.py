from datetime import datetime, timezone

from sqlalchemy import select

from modules.models.postgre.guild_config import GuildConfig
from modules.db.engine import new_session


class GuildConfigRepository:
    async def find(self, guild_id: int) -> GuildConfig | None:
        async with new_session() as session:
            return await session.scalar(
                select(GuildConfig).where(GuildConfig.guild_id == guild_id)
            )

    async def save_archive_channel(self, guild_id: int, channel_id: int) -> GuildConfig:
        async with new_session() as session:
            config = await session.merge(
                GuildConfig(guild_id=guild_id, archive_channel_id=channel_id)
            )
            await session.commit()
            return config

    async def save_verified_role(self, guild_id: int, role_id: int) -> GuildConfig:
        async with new_session() as session:
            config = await session.merge(
                GuildConfig(guild_id=guild_id, verified_role_id=role_id)
            )
            await session.commit()
            return config

    async def save_verification_channel(self, guild_id: int, channel_id: int | None) -> GuildConfig:
        """Switch the deadline check on and restart its 24 hours, or switch it off with `None`."""
        started_at = datetime.now(timezone.utc) if channel_id else None
        async with new_session() as session:
            config = await session.merge(
                GuildConfig(
                    guild_id=guild_id,
                    verification_channel_id=channel_id,
                    verification_started_at=started_at,
                )
            )
            await session.commit()
            return config
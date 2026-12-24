
from sqlalchemy import select

from modules.models.general.ticket_types import TicketType
from modules.models.postgre.ticket_config import TicketConfig
from modules.db.engine import new_session


class TicketConfigRepository:
    async def find(self, guild_id: int, ticket_type: TicketType) -> TicketConfig | None:
        async with new_session() as session:
            return await session.scalar(
                select(TicketConfig).where(TicketConfig.guild_id == guild_id, TicketConfig.ticket_type == ticket_type)
            )

    async def save(
        self, guild_id: int, ticket_type: TicketType, category_id: int, ping_role_ids: list[int],
    ) -> TicketConfig:
        async with new_session() as session:
            config = await session.merge(TicketConfig(
                guild_id=guild_id,
                ticket_type=ticket_type,
                category_id=category_id,
                ping_role_ids=ping_role_ids,
            ))
            await session.commit()
            return config

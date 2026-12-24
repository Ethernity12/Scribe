from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from modules.models.general.ticket_types import TicketType
from modules.models.postgre.ticket import Ticket
from modules.db.engine import new_session

class TicketAlreadyOpenError(Exception):
    """The author already has an open ticket of this type."""


class TicketRepository():
    async def find_ticket_open(self, guild_id: int, author_id: int, ticket_type: TicketType) -> Ticket | None:
        async with new_session() as session:
            return await session.scalar(
                select(Ticket).where(Ticket.guild_id == guild_id, Ticket.author_id == author_id, Ticket.ticket_type == ticket_type, Ticket.closed_at.is_(None))
            )

    async def find_ticket_by_channel(self, channel_id: int) -> Ticket | None:
        async with new_session() as session:
            return await session.scalar(
                select(Ticket).where(Ticket.channel_id == channel_id)
            )

    async def create_ticket(self, guild_id: int, channel_id: int, author_id: int, ticket_type: TicketType) -> Ticket:
        async with new_session() as session:
            ticket = Ticket(guild_id=guild_id, channel_id=channel_id, author_id=author_id, ticket_type=ticket_type)
            session.add(ticket)
            try:
                await session.commit()
            except IntegrityError as e:
                raise TicketAlreadyOpenError from e
            return ticket

    async def close_ticket(self, channel_id: int, closed_by: int | None, closed_at: datetime | None = None) -> Ticket | None:
        async with new_session() as session:
            ticket = await session.scalar(
                select(Ticket).where(Ticket.channel_id == channel_id, Ticket.closed_at.is_(None))
            )
            if ticket is None:
                return None
            ticket.closed_by = closed_by
            ticket.closed_at = closed_at or datetime.now(timezone.utc)
            await session.commit()
            return ticket

            

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from modules.models.general.ticket_types import TicketType
from modules.models.postgre.base import Base


class Ticket(Base):
    __tablename__ = 'ticket'

    id: Mapped[int] = mapped_column(primary_key=True)
    guild_id: Mapped[int] = mapped_column(BigInteger)
    channel_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    author_id: Mapped[int] = mapped_column(BigInteger)
    closed_by: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ticket_type: Mapped[TicketType] = mapped_column(
        Enum(TicketType, native_enum=False, length=32, values_callable=lambda e: [m.value for m in e])
    )

    __table_args__ = (
        Index('uq_ticket_open', guild_id, author_id, ticket_type, unique=True,  postgresql_where=closed_at.is_(None)),
    )
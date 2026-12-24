from sqlalchemy import ARRAY, BigInteger, Enum
from sqlalchemy.orm import Mapped, mapped_column

from modules.models.general.ticket_types import TicketType
from modules.models.postgre.base import Base


class TicketConfig(Base):
    __tablename__ = 'ticket_config'

    guild_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ticket_type: Mapped[TicketType] = mapped_column(
        Enum(TicketType, native_enum=False, length=32, values_callable=lambda x: [y.value for y in x]),
        primary_key=True,
    )
    category_id: Mapped[int] = mapped_column(BigInteger)
    ping_role_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))

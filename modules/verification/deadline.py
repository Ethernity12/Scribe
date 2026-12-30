from datetime import datetime, timedelta
from disnake import Role, Member

def must_sign(member: Member, role: Role) -> bool:
    return member.joined_at is not None and not member.bot and role not in member.roles


def kick_time(member: Member, started_at: datetime) -> datetime:
    return max(member.joined_at, started_at) + timedelta(hours=24)


def is_overdue(member: Member, role: Role, started_at: datetime, now: datetime) -> bool:
    return must_sign(member, role) and now > kick_time(member, started_at)


def can_kick(member: Member) -> bool:
    """Discord refuses to kick the owner and those whose role is not below the bot's."""
    guild = member.guild
    return (
        guild.me.guild_permissions.kick_members
        and member.id != guild.owner_id
        and member.top_role < guild.me.top_role
    )

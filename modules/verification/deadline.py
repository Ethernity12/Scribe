from datetime import datetime, timedelta
from disnake import Role, Member

def must_sign(member: Member, role: Role) -> bool:
    return member.joined_at is not None and not member.bot and role not in member.roles


def kick_time(member: Member, started_at: datetime) -> datetime:
    return max(member.joined_at, started_at) + timedelta(hours=24)


def is_overdue(member: Member, role: Role, started_at: datetime, now: datetime) -> bool:
    return must_sign(member, role) and now > kick_time(member, started_at)

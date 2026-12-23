from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class InstanceConfiguration(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='.env',
        env_ignore_empty=True,
        hide_input_in_errors=True,
        extra='ignore'
    )

    token: str
    db_user: str
    db_password: str
    db_name: str
    db_host: str
    db_port: int
    # For the panel and ticket messages, which everyone sees. Not LANGUAGE: Linux uses that name itself.
    bot_language: Literal['en-US', 'ru', 'uk'] = 'en-US'

    guild_id: int
    report_category_id: int
    report_ping_role_ids: tuple[int, ...] = ()
    application_category_id: int
    application_ping_role_ids: tuple[int, ...] = ()

    @property
    def db_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

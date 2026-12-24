import random
from typing import override

from disnake import CustomActivity
from disnake.ext.commands import Cog, InteractionBot
from disnake.ext.tasks import loop

from modules.configs.instance import InstanceConfiguration
from modules.localization.l10n import translate

STATUSES = (
    'STATUS_BLUSHING',
    'STATUS_SAW_YOURS',
    'STATUS_SAFEWORD',
    'STATUS_LONG_POST',
    'STATUS_SAW_NOTHING',
    'STATUS_MODERATION',
    'STATUS_BITES',
    'STATUS_VERSION',
)

VERSION = '0.2a'


class StatusRotator(Cog):
    def __init__(self, bot: InteractionBot):
        self.language = InstanceConfiguration().bot_language
        self.bot = bot
        self.deck = []
        self.rotate.start()

    @loop(minutes=10)
    async def rotate(self):
        if not self.deck:
            self.deck = random.sample(STATUSES, len(STATUSES))
        await self.bot.change_presence(
            activity=CustomActivity(name=translate(self.bot, self.deck.pop(), self.language, version=VERSION))
        )

    @rotate.before_loop
    async def before_loop(self):
        await self.bot.wait_until_ready()

    @override
    def cog_unload(self):
        self.rotate.cancel()


def setup(bot: InteractionBot) -> None:
    bot.add_cog(StatusRotator(bot))

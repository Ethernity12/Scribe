from disnake import Embed, Locale
from disnake.ext.commands import Cog, InteractionBot

from modules.configs.instance import InstanceConfiguration
from modules.configs.palette import Palette
from modules.localization.l10n import translate


configuration = InstanceConfiguration()


class BaseCog(Cog):
    """What every cog needs: the bot, its language and short localized replies."""

    def __init__(self, bot: InteractionBot):
        self.bot = bot
        self.language = configuration.bot_language

    def translate(self, key: str, locale: Locale | None = None, **values) -> str:
        """Text from `locale/`. Pass `inter.locale` for a personal reply; without it the text is in BOT_LANGUAGE."""
        return translate(self.bot, key, locale or self.language, **values)

    @staticmethod
    def notice(text: str, color: Palette = Palette.FACADE) -> Embed:
        """A short bot reply. The color comes from the palette."""
        return Embed(description=text, color=color)

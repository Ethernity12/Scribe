from disnake import Locale
from disnake.ext.commands import InteractionBot


def translate(bot: InteractionBot, key: str, locale: Locale | str, **values) -> str:
    """Text from `locale/` in the given language, in English if there is no translation."""
    texts = bot.i18n.get(key)
    return texts.get(str(locale), texts['en-US']).format(**values)

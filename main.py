import platform
import disnake
import logging
from pathlib import Path
from logging.handlers import RotatingFileHandler
from colorama import Fore, Style, just_fix_windows_console
from disnake.ext.commands import InteractionBot
from modules.configs.instance import InstanceConfiguration

Path("logs").mkdir(exist_ok=True)
errors_file = RotatingFileHandler("logs/errors.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
errors_file.setLevel(logging.WARNING)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler("logs/bot.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8"),
        errors_file,
    ],
)

logging.getLogger("disnake").setLevel(logging.WARNING)

log = logging.getLogger(__name__)

just_fix_windows_console()

configuration = InstanceConfiguration()

class Client(InteractionBot):
    def __init__(self):
        intents = disnake.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(intents=intents, test_guilds=[configuration.guild_id])
        self.i18n.load("locale/")
        self.load_extensions("modules/cogs")
        self._is_ready_once = False

    async def on_ready(self):
        if self._is_ready_once:
            log.info("Reconnected to Discord")
            return
        self._is_ready_once = True


        line = Fore.MAGENTA + "─" * 44 + Style.RESET_ALL
        info = {
            "User": self.user,
            "ID": self.user.id,
            "Guilds": len(self.guilds),
            "Cogs": ", ".join(self.cogs) or "none",
            "Latency": f"{self.latency * 1000:.0f} ms",
            "disnake": disnake.__version__,
            "Python": platform.python_version(),
        }
        print(line, f"  {Fore.GREEN}{Style.BRIGHT}Bot is online!{Style.RESET_ALL}", line, sep="\n")
        for label, value in info.items():
            print(f"  {Fore.CYAN}{label:<12}{Style.RESET_ALL}{Style.BRIGHT}{value}{Style.RESET_ALL}")
        print(line)
        log.info('Bot is online!')


if __name__ == "__main__":
    log.info('Starting the bot...')
    bot = Client()
    bot.run(token=configuration.token)

import logging
from collections.abc import Callable
from functools import partial

import disnake
from disnake import ChannelType, Embed, Guild, Localized, MessageInteraction, ui
from disnake.ext.commands import Cog, InteractionBot, default_member_permissions, slash_command

from modules.configs.palette import Palette
from modules.db.guild_config_repository import GuildConfigRepository
from modules.db.ticket_config_repository import TicketConfigRepository
from modules.localization.l10n import translate
from modules.models.general.ticket_types import TicketType
from modules.models.postgre.guild_config import GuildConfig
from modules.models.postgre.ticket_config import TicketConfig


log = logging.getLogger(__name__)


class ConfigPage:
    """One page of the configurator. A new group of settings is a new subclass."""

    async def load(self):
        """Read the current settings. Called every time before the page is drawn."""

    def embed(self) -> Embed:
        raise NotImplementedError

    def components(self, panel: 'ConfigPanel') -> list[ui.Item]:
        """Menus of the page, rows 0-3. Row 4 belongs to the page buttons."""
        return []


class TicketConfigPage(ConfigPage):
    """Category and ping roles of one ticket type."""

    def __init__(self, text: Callable[..., str], guild: Guild, ticket_type: TicketType):
        self.text = text
        self.guild = guild
        self.ticket_type = ticket_type
        self.configs = TicketConfigRepository()
        self.config: TicketConfig | None = None

    async def load(self):
        self.config = await self.configs.find(self.guild.id, self.ticket_type)

    def embed(self) -> Embed:
        category = self.text('CONFIG_CATEGORY_NOT_SET')
        roles = self.text('CONFIG_ROLES_NOT_SET')
        if self.config:
            channel = self.guild.get_channel(self.config.category_id)
            category = channel.mention if channel else self.text('CONFIG_CATEGORY_DELETED')
            if self.config.ping_role_ids:
                roles = ' '.join(f'<@&{role_id}>' for role_id in self.config.ping_role_ids)

        embed = Embed(
            title=self.text(f'CONFIG_{self.ticket_type.name}_TITLE'),
            description=self.text('CONFIG_TICKETS_TEXT'),
            color=Palette.FACADE,
        )
        embed.add_field(name=self.text('CONFIG_CATEGORY'), value=category, inline=False)
        embed.add_field(name=self.text('CONFIG_ROLES'), value=roles, inline=False)
        return embed

    def components(self, panel: 'ConfigPanel') -> list[ui.Item]:
        # Only what still exists on the server can be preselected in a menu.
        channel = self.guild.get_channel(self.config.category_id) if self.config else None
        role_ids = self.config.ping_role_ids if self.config else []
        roles = [role for role_id in role_ids if (role := self.guild.get_role(role_id))]

        category_menu = ui.ChannelSelect(
            placeholder=self.text('CONFIG_CATEGORY_PLACEHOLDER'),
            channel_types=[ChannelType.category],
            default_values=[channel] if channel else None,
            row=0,
        )
        roles_menu = ui.RoleSelect(
            placeholder=self.text('CONFIG_ROLES_PLACEHOLDER'),
            min_values=0,
            max_values=10,
            default_values=roles or None,
            disabled=self.config is None,  # a row in the database needs a category first
            row=1,
        )

        # Both callbacks read the settings again: another admin could have changed them meanwhile.
        async def on_category(inter: MessageInteraction):
            await self.load()
            current_roles = self.config.ping_role_ids if self.config else []
            await self.save(inter, category_menu.values[0].id, current_roles)
            await panel.show(inter)

        async def on_roles(inter: MessageInteraction):
            await self.load()
            roles = roles_menu.values or []  # disnake gives None when every role is removed
            await self.save(inter, self.config.category_id, [role.id for role in roles])
            await panel.show(inter)

        category_menu.callback = on_category
        roles_menu.callback = on_roles
        return [category_menu, roles_menu]

    async def save(self, inter: MessageInteraction, category_id: int, ping_role_ids: list[int]):
        await self.configs.save(self.guild.id, self.ticket_type, category_id, ping_role_ids)
        log.info(
            'Ticket settings changed (%s) on server %s [%s]: category %s, ping roles %s, by user %s [%s]',
            self.ticket_type, self.guild.id, self.guild.name, category_id, ping_role_ids,
            inter.author.id, inter.author,
        )


class ArchivePage(ConfigPage):
    """The channel where closed tickets are saved."""

    def __init__(self, text: Callable[..., str], guild: Guild):
        self.text = text
        self.guild = guild
        self.configs = GuildConfigRepository()
        self.config: GuildConfig | None = None

    async def load(self):
        self.config = await self.configs.find(self.guild.id)

    @property
    def channel_id(self) -> int | None:
        return self.config.archive_channel_id if self.config else None

    def embed(self) -> Embed:
        value = self.text('CONFIG_ARCHIVE_NOT_SET')
        if self.channel_id:
            channel = self.guild.get_channel(self.channel_id)
            value = channel.mention if channel else self.text('CONFIG_ARCHIVE_DELETED')

        embed = Embed(
            title=self.text('CONFIG_ARCHIVE_TITLE'),
            description=self.text('CONFIG_ARCHIVE_TEXT'),
            color=Palette.FACADE,
        )
        embed.add_field(name=self.text('CONFIG_ARCHIVE_CHANNEL'), value=value, inline=False)
        return embed

    def components(self, panel: 'ConfigPanel') -> list[ui.Item]:
        channel = self.guild.get_channel(self.channel_id) if self.channel_id else None
        menu = ui.ChannelSelect(
            placeholder=self.text('CONFIG_ARCHIVE_PLACEHOLDER'),
            channel_types=[ChannelType.text],
            default_values=[channel] if channel else None,
            row=0,
        )

        async def on_channel(inter: MessageInteraction):
            channel_id = menu.values[0].id
            await self.configs.save_archive_channel(self.guild.id, channel_id)
            log.info(
                'Archive channel changed on server %s [%s]: channel %s, by user %s [%s]',
                self.guild.id, self.guild.name, channel_id, inter.author.id, inter.author,
            )
            await panel.show(inter)

        menu.callback = on_channel
        return [menu]


class VerificationPage(ConfigPage):
    """The role for signing the contract and the channel of the deadline check."""

    def __init__(self, text: Callable[..., str], guild: Guild):
        self.text = text
        self.guild = guild
        self.configs = GuildConfigRepository()
        self.config: GuildConfig | None = None

    async def load(self):
        self.config = await self.configs.find(self.guild.id)

    @property
    def role_id(self) -> int | None:
        return self.config.verified_role_id if self.config else None

    @property
    def channel_id(self) -> int | None:
        return self.config.verification_channel_id if self.config else None

    def embed(self) -> Embed:
        value = self.text('CONFIG_VERIFY_NOT_SET')
        if self.role_id:
            role = self.guild.get_role(self.role_id)
            value = role.mention if role else self.text('CONFIG_VERIFY_DELETED')
            if role and not role.is_assignable():
                value += '\n' + self.text('CONFIG_VERIFY_UNASSIGNABLE')

        deadline = self.text('CONFIG_DEADLINE_OFF')
        if self.channel_id:
            channel = self.guild.get_channel(self.channel_id)
            deadline = (
                self.text('CONFIG_DEADLINE_ON', channel=channel.mention) if channel
                else self.text('CONFIG_DEADLINE_DELETED')
            )

        embed = Embed(
            title=self.text('CONFIG_VERIFY_TITLE'),
            description=self.text('CONFIG_VERIFY_TEXT'),
            color=Palette.FACADE,
        )
        embed.add_field(name=self.text('CONFIG_VERIFY_ROLE'), value=value, inline=False)
        embed.add_field(name=self.text('CONFIG_DEADLINE'), value=deadline, inline=False)
        return embed

    def components(self, panel: 'ConfigPanel') -> list[ui.Item]:
        role = self.guild.get_role(self.role_id) if self.role_id else None
        menu = ui.RoleSelect(
            placeholder=self.text('CONFIG_VERIFY_PLACEHOLDER'),
            default_values=[role] if role else None,
            row=0,
        )

        async def on_role(inter: MessageInteraction):
            role_id = menu.values[0].id
            await self.configs.save_verified_role(self.guild.id, role_id)
            log.info(
                'Verified role changed on server %s [%s]: role %s, by user %s [%s]',
                self.guild.id, self.guild.name, role_id, inter.author.id, inter.author,
            )
            await panel.show(inter)

        menu.callback = on_role
        if not self.channel_id:
            return [menu]

        switch_off = ui.Button(
            label=self.text('CONFIG_DEADLINE_SWITCH_OFF'),
            style=disnake.ButtonStyle.danger,
            row=1,
        )

        async def on_switch_off(inter: MessageInteraction):
            await self.configs.save_verification_channel(self.guild.id, None)
            log.info(
                'Deadline check switched off on server %s [%s] by user %s [%s]',
                self.guild.id, self.guild.name, inter.author.id, inter.author,
            )
            await panel.show(inter)

        switch_off.callback = on_switch_off
        return [menu, switch_off]


class ConfigPanel(ui.View):
    """Shows one page at a time and turns the pages."""

    def __init__(self, pages: list[ConfigPage], text: Callable[..., str], timeout: float = 600):
        super().__init__(timeout=timeout)
        self.pages = pages
        self.text = text
        self.index = 0

    async def open_page(self, index: int) -> Embed:
        """Load a page, put its menus into the view and return its embed."""
        page = self.pages[index]
        await page.load()
        self.index = index

        self.clear_items()
        for item in page.components(self):
            self.add_item(item)
        self.prev.disabled = index == 0
        self.next.disabled = index == len(self.pages) - 1
        self.add_item(self.prev)
        self.add_item(self.next)

        return page.embed().set_footer(text=self.text('CONFIG_PAGE', page=index + 1, total=len(self.pages)))

    async def show(self, inter: MessageInteraction, index: int | None = None):
        """Redraw the message: the given page, or the current one after a change."""
        embed = await self.open_page(self.index if index is None else index)
        await inter.response.edit_message(embed=embed, view=self)

    @ui.button(emoji="◀️", style=disnake.ButtonStyle.secondary, row=4)
    async def prev(self, button: ui.Button, inter: MessageInteraction):
        await self.show(inter, self.index - 1)

    @ui.button(emoji="▶️", style=disnake.ButtonStyle.secondary, row=4)
    async def next(self, button: ui.Button, inter: MessageInteraction):
        await self.show(inter, self.index + 1)

    async def on_error(self, error: Exception, item: ui.Item, inter: MessageInteraction):
        log.error('Configurator failed on server %s, user %s [%s]', inter.guild_id, inter.author.id, inter.author,
                  exc_info=error)
        await inter.send(embed=Embed(description=self.text('CONFIG_FAILED'), color=Palette.ERROR), ephemeral=True)


class ServerConfigurator(Cog):
    @slash_command(
        name="start_configuration",
        description=Localized("Open the server settings.", key="CONFIG_COMMAND"),
    )
    @default_member_permissions(administrator=True)
    async def start_configuration(self, inter: disnake.ApplicationCommandInteraction):
        # Only the admin who ran the command sees the panel, so all of it is in their language.
        text = partial(translate, inter.bot, locale=inter.locale)
        pages = [TicketConfigPage(text, inter.guild, ticket_type) for ticket_type in TicketType]
        pages.append(ArchivePage(text, inter.guild))
        pages.append(VerificationPage(text, inter.guild))
        panel = ConfigPanel(pages, text)
        try:
            embed = await panel.open_page(0)
        except Exception:
            log.exception('Could not open the configurator on server %s [%s]', inter.guild.id, inter.guild.name)
            await inter.send(embed=Embed(description=text('CONFIG_FAILED'), color=Palette.ERROR), ephemeral=True)
            return
        await inter.send(embed=embed, view=panel, ephemeral=True)


def setup(bot: InteractionBot):
    bot.add_cog(ServerConfigurator())

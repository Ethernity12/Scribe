import io
import logging

import disnake
from disnake import (
    AuditLogAction, AuditLogEntry, CategoryChannel, Embed, Event, Guild, Localized, Member,
    MessageInteraction, TextChannel, ui,
)
from disnake.ext.commands import Cog, InteractionBot, default_member_permissions, slash_command

from modules.archive.transcript import build_transcript
from modules.configs.palette import Palette
from modules.db.guild_config_repository import GuildConfigRepository
from modules.db.ticket_config_repository import TicketConfigRepository
from modules.db.ticket_repository import TicketAlreadyOpenError, TicketRepository
from modules.general.base_cog import BaseCog
from modules.models.general.ticket_types import TicketType
from modules.models.postgre.ticket import Ticket


CREATE_ID_PREFIX = 'ticket:create:'
CLOSE_ID = 'ticket:close'
DISCUSS_ID = 'ticket:discuss'

BUTTON_LOOKS = {
    TicketType.REPORT: ("🚨", disnake.ButtonStyle.danger),
    TicketType.APPLICATION: ("📝", disnake.ButtonStyle.primary),
}

log = logging.getLogger(__name__)


class TicketConfigError(Exception):
    """Ticket settings do not match what exists on the server."""


class ArchiveError(Exception):
    """The ticket could not be saved to the archive, so it must stay open."""


class TicketCreator(BaseCog):
    def __init__(self, bot: InteractionBot):
        super().__init__(bot)
        self.tickets = TicketRepository()
        self.tickets_config = TicketConfigRepository()
        self.guild_config = GuildConfigRepository()
        self.closing = set()

    def panel_embed(self, ticket_type: TicketType) -> Embed:
        embed = Embed(
            title=self.translate('PANEL_TITLE'),
            description=self.translate('PANEL_DESCRIPTION'),
            color=Palette.FACADE,
        )
        for section in (ticket_type.name, 'RULES'):
            embed.add_field(
                name=self.translate(f'PANEL_{section}_NAME'),
                value=self.translate(f'PANEL_{section}_TEXT'),
                inline=False,
            )
        return embed

    def panel_buttons(self, ticket_type: TicketType) -> list[ui.Button]:
        emoji, style = BUTTON_LOOKS[ticket_type]
        return [
            ui.Button(
                label=self.translate(f'BUTTON_{ticket_type.name}'),
                emoji=emoji,
                style=style,
                custom_id=CREATE_ID_PREFIX + ticket_type,
            ),
        ]

    def ticket_embed(self, author: Member) -> Embed:
        return Embed(
            title=self.translate('TICKET_TITLE'),
            description=self.translate('TICKET_TEXT', author=author.mention),
            color=Palette.FACADE,
        )

    def discussion_embed(self) -> Embed:
        return Embed(
            title=self.translate('DISCUSSION_TITLE'),
            description=self.translate('DISCUSSION_TEXT'),
            color=Palette.SUCCESS,
        )

    def discuss_button(self) -> ui.Button:
        return ui.Button(
            label=self.translate('BUTTON_DISCUSS'),
            emoji="💬",
            style=disnake.ButtonStyle.success,
            custom_id=DISCUSS_ID,
        )

    def close_button(self) -> ui.Button:
        return ui.Button(
            label=self.translate('BUTTON_CLOSE'),
            emoji="🔒",
            style=disnake.ButtonStyle.secondary,
            custom_id=CLOSE_ID,
        )

    async def reply(self, inter: MessageInteraction, text: str, color: Palette, **kwargs):
        """Answer a button press that has already been deferred or answered."""
        await inter.followup.send(embed=self.notice(text, color), **kwargs)

    @staticmethod
    async def create_ticket_channel(category: CategoryChannel, author: Member) -> TextChannel:
        channel = await category.create_text_channel(f'ticket-{author.name}')
        try:
            await channel.set_permissions(
                author,
                view_channel=True,
                send_messages=True,
                attach_files=True,
                read_message_history=True,
            )
        except disnake.HTTPException:
            await channel.delete(reason='Could not give the author access to the ticket')
            raise
        return channel

    async def send_ticket_message(self, channel: TextChannel, author: Member):
        await channel.send(
            content=author.mention,
            embed=self.ticket_embed(author),
            components=[self.discuss_button(), self.close_button()],
        )

    async def call_staff(self, channel: TextChannel, author: Member, ping_role_ids: list[int]):
        # The embed is always there: without roles to ping the content is empty, and Discord refuses empty messages.
        await channel.send(
            content=' '.join(f'<@&{role_id}>' for role_id in ping_role_ids),
            embed=self.notice(self.translate('DISCUSSION_CALL', author=author.mention)),
        )

    @staticmethod
    async def find_channel_deletion(guild: Guild, channel_id: int) -> AuditLogEntry | None:
        try:
            async for entry in guild.audit_logs(action=AuditLogAction.channel_delete):
                if entry.target.id == channel_id:
                    return entry
        except disnake.HTTPException:
            log.warning('Could not read the audit log of server %s [%s]', guild.id, guild.name, exc_info=True)
        return None

    async def close_if_channel_deleted(self, guild: Guild, ticket: Ticket) -> bool:
        """Close the record of a ticket whose channel was deleted unnoticed. Returns False if the channel exists."""
        try:
            await guild.fetch_channel(ticket.channel_id)
            return False
        except disnake.NotFound:
            entry = await self.find_channel_deletion(guild, ticket.channel_id)

        deleted_by = entry.user.id if entry and entry.user else None
        deleted_at = entry.created_at if entry else None
        await self.tickets.close_ticket(ticket.channel_id, deleted_by, deleted_at)
        log.info(
            'Ticket channel %s was deleted while the bot was not watching, record closed: deleted by %s',
            ticket.channel_id, deleted_by,
        )
        return True

    async def open_ticket(self, guild: Guild, author: Member, ticket_type: TicketType) -> TextChannel:
        settings = await self.tickets_config.find(guild.id, ticket_type)
        if settings is None:
            raise TicketConfigError(
                f'tickets are not configured on server {guild.id} [{guild.name}]'
            )

        category = guild.get_channel(settings.category_id)
        if not isinstance(category, CategoryChannel):
            raise TicketConfigError(
                f'category {settings.category_id} not found on server {guild.id} [{guild.name}]'
            )

        ticket = await self.tickets.find_ticket_open(guild.id, author.id, ticket_type)
        if ticket and not await self.close_if_channel_deleted(guild, ticket):
            raise TicketAlreadyOpenError

        channel = await self.create_ticket_channel(category, author)
        try:
            # Save first, mention second: a failed save must not notify anyone.
            await self.tickets.create_ticket(guild.id, channel.id, author.id, ticket_type)
            await self.send_ticket_message(channel, author)
        except Exception:
            await channel.delete(reason='Could not open the ticket')
            await self.tickets.close_ticket(channel.id, None)
            raise

        return channel

    async def archive_ticket(self, ticket: Ticket, channel: TextChannel, closed_by: Member) -> None:
        guild_config = await self.guild_config.find(channel.guild.id)

        if guild_config is None or guild_config.archive_channel_id is None:
            log.warning('Ticket %s [%s] closed without an archive: no archive channel chosen', channel.id, channel.name)
            return

        try:
            archive_channel = await self.bot.fetch_channel(guild_config.archive_channel_id)
        except disnake.NotFound:
            raise TicketConfigError(
                f'archive channel {guild_config.archive_channel_id} not found on server '
                f'{channel.guild.id} [{channel.guild.name}]'
            )

        text, batches = await build_transcript(channel, self.translate('ARCHIVE_SKIPPED'))
        text = text or self.translate('ARCHIVE_EMPTY')
        file = disnake.File(io.BytesIO(text.encode()), filename='ticket.txt')
        # Moderators read the archive together, so the caption is in BOT_LANGUAGE. Mentions here ping nobody.
        caption = self.translate(
            'ARCHIVE_CAPTION',
            type=self.translate(f'TICKET_TYPE_{ticket.ticket_type.name}'),
            author=f'<@{ticket.author_id}>',
            closed_by=closed_by.mention,
        )
        message = await archive_channel.send(content=caption, file=file, allowed_mentions=disnake.AllowedMentions.none())
        if batches:
            thread = await message.create_thread(name=self.translate('ARCHIVE_THREAD'))
            for batch in batches:
                files = [await attachment.to_file() for attachment in batch]
                await thread.send(files=files)
            await thread.edit(archived=True)

    async def close_ticket(self, ticket: Ticket, channel: TextChannel, closed_by: Member):
        try:
            await self.archive_ticket(ticket, channel, closed_by)
        except disnake.NotFound:
            raise  # the ticket channel itself is already gone
        except Exception as error:
            raise ArchiveError from error

        await self.tickets.close_ticket(channel.id, closed_by.id)
        await channel.delete(reason=f'Ticket closed by {closed_by} ({closed_by.id})')

    @slash_command(
        name="ticket_panel",
        description=Localized("Send the ticket panel.", key="PANEL_COMMAND"),
    )
    @default_member_permissions(administrator=True)
    async def ticket_panel(self, inter: disnake.ApplicationCommandInteraction, ticket_type: TicketType):
        ticket_type = TicketType(ticket_type)
        channel, author = inter.channel, inter.author

        await inter.response.defer(ephemeral=True)
        await channel.send(embed=self.panel_embed(ticket_type), components=self.panel_buttons(ticket_type))
        log.info(
            'Ticket panel %s sent to channel %s [%s] by user %s [%s]',
            ticket_type, channel.id, channel.name, author.id, author,
        )
        await inter.edit_original_response(
            embed=self.notice(self.translate('PANEL_SENT', inter.locale), Palette.SUCCESS),
            delete_after=10,
        )

    @Cog.listener(Event.button_click)
    async def on_create_button(self, inter: MessageInteraction):
        custom_id, author = inter.data.custom_id, inter.author
        if not custom_id.startswith(CREATE_ID_PREFIX):
            return

        await inter.response.defer(with_message=True, ephemeral=True)

        try:
            ticket_type = TicketType(custom_id.removeprefix(CREATE_ID_PREFIX))
        except ValueError:
            log.warning('Unknown ticket type in a button: %s (user %s [%s])', custom_id, author.id, author)
            await self.reply(inter, self.translate('UNKNOWN_TYPE', inter.locale), Palette.ERROR)
            return

        try:
            channel = await self.open_ticket(inter.guild, author, ticket_type)
        except TicketAlreadyOpenError:
            log.info('Ticket %s not created: %s [%s] already has an open one', ticket_type, author.id, author)
            await self.reply(
                inter,
                self.translate('ALREADY_OPEN', inter.locale),
                Palette.WARNING,
                delete_after=30,
            )
        except TicketConfigError as error:
            log.error('Ticket configuration error (%s): %s', ticket_type, error)
            await self.reply(inter, self.translate('CREATE_FAILED_CONFIG', inter.locale), Palette.ERROR)
        except disnake.Forbidden:
            log.exception('Missing permissions to create ticket %s for %s [%s]', ticket_type, author.id, author)
            await self.reply(inter, self.translate('CREATE_FAILED_FORBIDDEN', inter.locale), Palette.ERROR)
        except disnake.HTTPException:
            log.exception('Discord failed to create ticket %s for %s [%s]', ticket_type, author.id, author)
            await self.reply(inter, self.translate('CREATE_FAILED_DISCORD', inter.locale), Palette.ERROR)
        except Exception:
            log.exception('Could not create ticket %s for %s [%s]', ticket_type, author.id, author)
            await self.reply(inter, self.translate('CREATE_FAILED_INTERNAL', inter.locale), Palette.ERROR)
        else:
            log.info(
                'Ticket %s created: channel %s [%s], author %s [%s]',
                ticket_type, channel.id, channel.name, author.id, author,
            )
            await self.reply(
                inter,
                self.translate('TICKET_CREATED', inter.locale, channel=channel.mention),
                Palette.SUCCESS,
                delete_after=30,
            )

    @Cog.listener(Event.button_click)
    async def on_discuss_button(self, inter: MessageInteraction):
        if inter.data.custom_id != DISCUSS_ID:
            return

        channel, author = inter.channel, inter.author

        async def refuse(key: str, color: Palette):
            await inter.response.send_message(
                embed=self.notice(self.translate(key, inter.locale), color), ephemeral=True,
            )

        try:
            ticket = await self.tickets.find_ticket_by_channel(channel.id)
            settings = ticket and await self.tickets_config.find(channel.guild.id, ticket.ticket_type)
        except Exception:
            log.exception('Could not look up the ticket of channel %s [%s]', channel.id, channel.name)
            await refuse('DISCUSS_FAILED', Palette.ERROR)
            return

        if ticket is None:
            await refuse('WRONG_CHANNEL', Palette.WARNING)
            return
        if author.id != ticket.author_id:
            await refuse('DISCUSS_NOT_AUTHOR', Palette.WARNING)
            return
        if settings is None:
            log.error(
                'Ticket configuration error (%s): tickets are not configured on server %s [%s]',
                ticket.ticket_type, channel.guild.id, channel.guild.name,
            )
            await refuse('DISCUSS_FAILED', Palette.ERROR)
            return

        # Remove the button first, ping second: a second press must not call everyone again.
        await inter.response.edit_message(embed=self.discussion_embed(), components=[self.close_button()])
        try:
            await self.call_staff(channel, author, settings.ping_role_ids)
        except Exception:
            log.exception('Could not call the staff to ticket channel %s [%s]', channel.id, channel.name)
            await inter.edit_original_response(
                embed=self.ticket_embed(author),
                components=[self.discuss_button(), self.close_button()],
            )
            await self.reply(inter, self.translate('DISCUSS_FAILED', inter.locale), Palette.ERROR, ephemeral=True)
        else:
            log.info('Ticket discussion opened: channel %s [%s], author %s [%s]', channel.id, channel.name, author.id, author)

    @Cog.listener(Event.button_click)
    async def on_close_button(self, inter: MessageInteraction):
        if inter.data.custom_id != CLOSE_ID:
            return

        channel, author = inter.channel, inter.author
        try:
            ticket = await self.tickets.find_ticket_by_channel(channel.id)
        except Exception:
            log.exception('Could not look up the ticket of channel %s [%s]', channel.id, channel.name)
            await inter.response.send_message(
                embed=self.notice(self.translate('CLOSE_FAILED_INTERNAL', inter.locale), Palette.ERROR),
                ephemeral=True,
            )
            return

        if ticket is None:
            await inter.response.send_message(
                embed=self.notice(self.translate('WRONG_CHANNEL', inter.locale), Palette.WARNING),
                ephemeral=True,
                delete_after=30,
            )
            return

        # Everyone in the channel sees this reply and the errors below, so they are in BOT_LANGUAGE.
        await inter.response.send_message(embed=self.notice(self.translate('TICKET_CLOSING')))

        if channel.id in self.closing:
            return

        self.closing.add(channel.id)

        try:
            await self.close_ticket(ticket, channel, author)
        except disnake.NotFound:
            pass  # a double press: the first one has already deleted the channel
        except ArchiveError:
            log.exception('Could not archive the ticket, it stays open: channel %s [%s]', channel.id, channel.name)
            await self.reply(inter, self.translate('CLOSE_FAILED_ARCHIVE'), Palette.ERROR)
        except disnake.Forbidden:
            log.exception('Missing permissions to delete ticket channel %s [%s]', channel.id, channel.name)
            await self.reply(inter, self.translate('CLOSE_FAILED_FORBIDDEN'), Palette.ERROR)
        except Exception:
            log.exception('Could not close the ticket: channel %s [%s]', channel.id, channel.name)
            await self.reply(inter, self.translate('CLOSE_FAILED_INTERNAL'), Palette.ERROR)
        else:
            log.info('Ticket closed: channel %s [%s], closed by %s [%s]', channel.id, channel.name, author.id, author)
        finally:
            self.closing.discard(channel.id)

    @Cog.listener(Event.audit_log_entry_create)
    async def on_channel_delete(self, entry: AuditLogEntry):
        if entry.action is not AuditLogAction.channel_delete:
            return

        channel_id = entry.target.id
        deleted_by = entry.user.id if entry.user else None
        try:
            ticket = await self.tickets.close_ticket(channel_id, deleted_by)
        except Exception:
            log.exception('Could not close the ticket of deleted channel %s', channel_id)
            return

        # None: not a ticket, or the bot deleted the channel itself after the close button.
        if ticket:
            log.info(
                'Ticket channel deleted by hand: channel %s, deleted by %s [%s]', channel_id, deleted_by, entry.user,
            )


def setup(bot: InteractionBot):
    bot.add_cog(TicketCreator(bot))
